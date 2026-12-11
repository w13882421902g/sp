"""抓拍图与上传图片的落地工具。"""
import io
import logging
import os
import uuid
from datetime import datetime
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "image/bmp"}


class ImageError(Exception):
    pass


def save_snapshot(image_bytes, prefix="snap", compress=True):
    """保存抓拍图到 media/snapshots/YYYYMM/，返回相对 MEDIA_ROOT 的路径。"""
    if not image_bytes:
        raise ImageError("图片内容为空")
    max_size = settings.PARKING.get("MAX_UPLOAD_SIZE", 8 * 1024 * 1024)
    if len(image_bytes) > max_size:
        raise ImageError(f"图片过大（>{max_size // 1024 // 1024}MB）")

    month = datetime.now().strftime("%Y%m")
    folder = Path(settings.MEDIA_ROOT) / "snapshots" / month
    folder.mkdir(parents=True, exist_ok=True)

    data = image_bytes
    if compress:
        data = _compress(image_bytes)

    name = f"{prefix}_{datetime.now():%Y%m%d%H%M%S}_{uuid.uuid4().hex[:8]}.jpg"
    (folder / name).write_bytes(data)
    return f"snapshots/{month}/{name}"


def _compress(image_bytes, max_width=1280, quality=82):
    """压缩抓拍图，减少磁盘占用（失败时原样返回）。"""
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes))
        if image.mode in ("RGBA", "P"):
            image = image.convert("RGB")
        if image.width > max_width:
            ratio = max_width / image.width
            image = image.resize((max_width, int(image.height * ratio)))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue()
    except Exception:
        logger.warning("抓拍图压缩失败，使用原图", exc_info=True)
        return image_bytes


def normalize_snapshot_path(relative_path):
    """校验前端回传的图片路径必须位于 media/snapshots 下，防止路径穿越。"""
    if not relative_path:
        return ""
    clean = str(relative_path).replace("\\", "/").lstrip("/")
    if clean.startswith("media/"):
        clean = clean[len("media/"):]
    if not clean.startswith("snapshots/"):
        return ""
    media_root = Path(settings.MEDIA_ROOT).resolve()
    target = (media_root / clean).resolve()
    try:
        target.relative_to(media_root)
    except ValueError:
        return ""
    if not target.is_file():
        return ""
    return clean


def delete_media(relative_path):
    """删除 media 下的文件（仅在记录作废/清理时使用）。"""
    if not relative_path:
        return
    target = Path(settings.MEDIA_ROOT) / relative_path
    try:
        if target.is_file():
            os.remove(target)
    except OSError:
        logger.warning("删除文件失败: %s", target)