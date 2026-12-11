"""准备 HyperLPR3 离线权重（weights/20230229/onnx）。

用法：
    python manage.py download_weights
        从官方地址下载 20230229.zip 并解压出 4 个 ONNX 模型。

    python manage.py download_weights --dir "D:\\hyperlpr3\\20230229"
        从已有机器的权重目录复制（离线环境推荐：任何装过 hyperlpr3 并成功
        跑过一次识别的机器，权重都会落在 用户目录/.hyperlpr3/20230229 下）。

    python manage.py download_weights --check
        只检查当前权重是否齐全。
"""
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

MODEL_VERSION = "20230229"
MODEL_FILES = [
    "y5fu_320x_sim.onnx",
    "y5fu_640x_sim.onnx",
    "rpv3_mdict_160_r3.onnx",
    "litemodel_cls_96x_r1.onnx",
]
DEFAULT_URL = "http://hyperlpr.tunm.top/raw/20230229.zip"


class Command(BaseCommand):
    help = "准备 HyperLPR3 离线权重（缺失时系统自动降级为人工录入车牌）"

    def add_arguments(self, parser):
        parser.add_argument("--dir", dest="source_dir", help="本地权重目录（包含 4 个 onnx）")
        parser.add_argument("--url", dest="url", default=DEFAULT_URL, help="权重压缩包地址")
        parser.add_argument("--check", action="store_true", help="只检查不下载")

    def target_dir(self):
        base = settings.PARKING.get("WEIGHTS_DIR") or (Path(settings.BASE_DIR) / "weights")
        return Path(base) / MODEL_VERSION / "onnx"

    def handle(self, *args, **options):
        target = self.target_dir()
        target.mkdir(parents=True, exist_ok=True)

        if options["check"]:
            return self.report(target)

        if options["source_dir"]:
            source = Path(options["source_dir"])
            if not source.exists():
                self.stderr.write(f"目录不存在：{source}")
                return
            found = 0
            for name in MODEL_FILES:
                matches = list(source.rglob(name)) if source.is_dir() else []
                if matches:
                    shutil.copyfile(matches[0], target / name)
                    found += 1
            self.stdout.write(f"从 {source} 复制 {found}/{len(MODEL_FILES)} 个模型文件")
            return self.report(target)

        try:
            self.stdout.write(f"正在下载 {options['url']} …")
            with tempfile.TemporaryDirectory() as tmp:
                archive = Path(tmp) / f"{MODEL_VERSION}.zip"
                with urllib.request.urlopen(options["url"], timeout=20) as response:
                    archive.write_bytes(response.read())
                with zipfile.ZipFile(archive) as zf:
                    for member in zf.namelist():
                        name = Path(member).name
                        if name in MODEL_FILES:
                            with zf.open(member) as src, open(target / name, "wb") as dst:
                                shutil.copyfileobj(src, dst)
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"下载失败：{exc}"))
            self.stdout.write(
                "离线环境可改用：\n"
                "  1) python manage.py download_weights --dir <已下载的 20230229 目录>\n"
                "  2) 手动把 4 个 onnx 放到：%s\n"
                "权重缺失时系统仍可正常运行，进场/出场改为人工录入车牌。" % target
            )
            return
        self.report(target)

    def report(self, target):
        missing = [name for name in MODEL_FILES if not (target / name).exists()]
        if missing:
            self.stderr.write(self.style.WARNING(
                f"权重不完整，缺少 {len(missing)} 个文件：{', '.join(missing)}\n目录：{target}"
            ))
            return
        total = sum((target / name).stat().st_size for name in MODEL_FILES) / 1024 / 1024
        self.stdout.write(self.style.SUCCESS(f"权重就绪：{target}（共 {total:.1f} MB）"))