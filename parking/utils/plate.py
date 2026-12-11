"""车牌识别封装（HyperLPR3 / ONNX，CPU 推理）。

设计要点：
1. 离线优先：优先使用项目 `weights/20230229/onnx/` 下的本地权重；若权重存在而
   `~/.hyperlpr3` 缺失，则自动复制过去，避免 HyperLPR3 在导入时联网下载。
2. 权重缺失时不导入 HyperLPR3（其导入过程会触发下载并长时间阻塞），直接返回
   识别失败，由前端转入“人工确认车牌”流程，保证系统可用。
3. 识别只做一次模型加载（进程级单例），返回车牌、置信度、车牌框、耗时。
"""
import logging
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

MODEL_VERSION = "20230229"
MODEL_FILES = [
    "y5fu_320x_sim.onnx",
    "y5fu_640x_sim.onnx",
    "rpv3_mdict_160_r3.onnx",
    "litemodel_cls_96x_r1.onnx",
]

_catcher = None
_catcher_error = None
_load_attempted = False


@dataclass
class PlateResult:
    """识别结果。"""

    success: bool = False
    plate: str = ""
    confidence: float = 0.0
    box: list = field(default_factory=list)
    elapsed_ms: int = 0
    message: str = ""
    engine: str = "hyperlpr3"

    def to_dict(self):
        return {
            "success": self.success,
            "plate": self.plate,
            "confidence": round(float(self.confidence or 0), 4),
            "box": self.box or [],
            "elapsed_ms": self.elapsed_ms,
            "message": self.message,
            "engine": self.engine,
        }


# ------------------------------------------------------------------ 权重
def weights_dir():
    return Path(settings.PARKING.get("WEIGHTS_DIR") or (Path(settings.BASE_DIR) / "weights"))


def local_weights_ready():
    """项目内本地权重是否齐全。"""
    base = weights_dir() / MODEL_VERSION / "onnx"
    return all((base / name).exists() for name in MODEL_FILES)


def _hyperlpr_home():
    home = os.environ.get("HOMEPATH") or os.path.expanduser("~")
    return Path(home) / ".hyperlpr3"


def _sync_weights():
    """把项目内权重同步到 HyperLPR3 的默认目录，避免联网下载。"""
    target = _hyperlpr_home() / MODEL_VERSION / "onnx"
    if all((target / name).exists() for name in MODEL_FILES):
        return True
    if not local_weights_ready():
        return False
    target.mkdir(parents=True, exist_ok=True)
    source = weights_dir() / MODEL_VERSION / "onnx"
    for name in MODEL_FILES:
        shutil.copyfile(source / name, target / name)
    return True


def _build_catcher():
    """加载 HyperLPR3 检测器（进程级单例）。"""
    global _catcher, _catcher_error, _load_attempted
    if _catcher is not None:
        return _catcher
    if _catcher_error is not None:
        return None
    if settings.PARKING.get("RECOGNIZER", "auto") == "off":
        _catcher_error = "识别功能已在配置中关闭"
        return None

    _load_attempted = True
    if not _sync_weights():
        _catcher_error = "未找到本地识别权重（weights/20230229/onnx）"
        logger.warning("车牌识别权重缺失：%s", _catcher_error)
        return None

    try:
        import hyperlpr3 as lpr3  # 权重就绪后导入不会触发联网下载

        _catcher = lpr3.LicensePlateCatcher(detect_level=lpr3.DETECT_LEVEL_LOW)
        logger.info("车牌识别模型加载成功")
    except Exception as exc:  # pragma: no cover - 依赖运行环境
        _catcher_error = f"识别模型加载失败：{exc}"
        logger.exception("车牌识别模型加载失败")
        return None
    return _catcher


def status():
    """识别引擎状态，供页面提示使用。"""
    available = _catcher is not None
    if not available and not _load_attempted:
        available = local_weights_ready() or all(
            (_hyperlpr_home() / MODEL_VERSION / "onnx" / name).exists() for name in MODEL_FILES
        )
    return {
        "available": bool(available),
        "message": ""
        if available
        else (_catcher_error or "未找到本地识别权重（weights/20230229/onnx），可按人工录入流程办理"),
        "weights_dir": str(weights_dir()),
    }


# ------------------------------------------------------------------ 推理
def recognize(image_bytes, filename=""):
    """识别图片中的车牌。

    :param image_bytes: 图片二进制
    :return: PlateResult
    """
    started = time.perf_counter()
    if not image_bytes:
        return PlateResult(success=False, message="未接收到图片数据")

    catcher = _build_catcher()
    if catcher is None:
        return PlateResult(
            success=False,
            elapsed_ms=int((time.perf_counter() - started) * 1000),
            message=_catcher_error or "识别模型未就绪，请人工录入车牌",
        )

    try:
        import cv2
        import numpy as np
    except Exception as exc:  # pragma: no cover
        logger.exception("缺少 opencv/numpy 依赖")
        return PlateResult(success=False, message=f"缺少图像处理依赖：{exc}")

    try:
        buffer = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    except Exception:
        image = None
    if image is None:
        return PlateResult(success=False, message="图片解析失败，请重新抓拍")

    try:
        results = catcher(image)
    except Exception as exc:  # pragma: no cover
        logger.exception("车牌推理失败")
        return PlateResult(success=False, message=f"识别失败：{exc}")

    elapsed = int((time.perf_counter() - started) * 1000)
    if not results:
        return PlateResult(success=False, elapsed_ms=elapsed, message="未检测到车牌，请人工录入")

    best = max(results, key=lambda item: item[1])
    plate = (best[0] or "").strip().upper().replace(" ", "")
    confidence = float(best[1] or 0)
    box = [int(v) for v in best[3]] if len(best) > 3 and best[3] is not None else []
    return PlateResult(
        success=bool(plate),
        plate=plate,
        confidence=confidence,
        box=box,
        elapsed_ms=elapsed,
        message="" if plate else "未识别出车牌字符",
    )


def reset():
    """测试用：重置单例。"""
    global _catcher, _catcher_error, _load_attempted
    _catcher = None
    _catcher_error = None
    _load_attempted = False