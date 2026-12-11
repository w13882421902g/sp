"""收费岗：摄像头抓拍识别、车辆入场 / 出场。"""
import base64
import binascii
from datetime import datetime

from django.conf import settings
from django.shortcuts import render
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from ..decorators import operator_required
from ..models import BillingRule, ParkingLot, ParkingRecord
from ..services import normalize_plate, register_entry, register_exit
from ..utils import images as image_util
from ..utils import plate as plate_util
from ..utils.response import fail, ok


def _read_image(request):
    """从 multipart 或 base64 中取出图片字节。"""
    upload = request.FILES.get("image")
    if upload is not None:
        if upload.size > settings.PARKING["MAX_UPLOAD_SIZE"]:
            return None, "图片过大，请重新抓拍"
        return upload.read(), None

    raw = request.POST.get("image_base64") or ""
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    if raw:
        try:
            data = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError):
            return None, "图片数据格式错误"
        if len(data) > settings.PARKING["MAX_UPLOAD_SIZE"]:
            return None, "图片过大，请重新抓拍"
        return data, None
    return None, "未接收到抓拍图片"


def _parse_confidence(request):
    value = request.POST.get("confidence")
    if value in (None, "", "null"):
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def _gate_context(mode):
    threshold = settings.PARKING["CONFIDENCE_THRESHOLD"]
    rule = BillingRule.current()
    if mode == "in":
        recent = ParkingRecord.objects.select_related("vehicle").order_by("-id")[:6]
    else:
        recent = (ParkingRecord.objects.filter(status="在场")
                  .select_related("vehicle").order_by("-entry_time")[:6])
    return {
        "mode": mode,
        "threshold": threshold,
        "lot": ParkingLot.default(),
        "rule": rule.to_data() if hasattr(rule, "to_data") else rule,
        "in_park": ParkingRecord.objects.filter(status="在场").count(),
        "recognizer": plate_util.status(),
        "recent": recent,
    }


@operator_required
def gate_in(request):
    return render(request, "parking/gate.html", _gate_context("in"))


@operator_required
def gate_out(request):
    return render(request, "parking/gate.html", _gate_context("out"))


@require_POST
@operator_required
def api_recognize(request):
    """上传抓拍图 -> 车牌号、置信度、车牌框、耗时、抓拍图 URL。"""
    data, error = _read_image(request)
    if error:
        return fail(error)

    try:
        image_path = image_util.save_snapshot(data, prefix="gate")
    except image_util.ImageError as exc:
        return fail(str(exc))

    result = plate_util.recognize(data)
    threshold = settings.PARKING["CONFIDENCE_THRESHOLD"]
    payload = result.to_dict()
    payload.update({
        "image_path": image_path,
        "image_url": settings.MEDIA_URL + image_path,
        "threshold": threshold,
        "low_confidence": result.confidence < threshold,
        "need_manual": (not result.success) or result.confidence < threshold,
        "direction": request.POST.get("direction", ""),
    })

    if not result.success:
        return fail(result.message or "未识别到车牌，请人工录入", data=payload, need_manual=True)
    return ok(payload, message="识别成功" if not payload["low_confidence"] else "识别置信度偏低，请人工确认车牌")


@require_POST
@operator_required
def api_entry(request):
    raw_plate = request.POST.get("plate") or ""
    try:
        plate = normalize_plate(raw_plate)
    except ValueError as exc:
        return fail(str(exc), errors={"plate_no": [str(exc)]})

    image_path = image_util.normalize_snapshot_path(request.POST.get("image_path"))
    manual = request.POST.get("manual") in ("1", "true", "on", "yes")
    result = register_entry(
        request,
        plate,
        confidence=_parse_confidence(request),
        image_path=image_path,
        manual=manual,
    )
    if not result["ok"]:
        return fail(result.get("error", "入场失败"), data=result.get("data"), anomaly=result.get("anomaly"))
    return ok(result["data"], message=result["message"], duplicated=result.get("duplicated", False))


@require_POST
@operator_required
def api_exit(request):
    raw_plate = request.POST.get("plate") or ""
    try:
        plate = normalize_plate(raw_plate)
    except ValueError as exc:
        return fail(str(exc), errors={"plate_no": [str(exc)]})

    entry_time = None
    raw_time = (request.POST.get("entry_time") or "").strip()
    if raw_time:
        entry_time = parse_datetime(raw_time) or parse_datetime(raw_time.replace(" ", "T"))
        if entry_time is None:
            for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
                try:
                    entry_time = datetime.strptime(raw_time, fmt)
                    break
                except ValueError:
                    continue
        if entry_time is None:
            return fail("补录的入场时间格式不正确", errors={"entry_time": ["请使用 2026-12-10 08:30 格式"]})

    image_path = image_util.normalize_snapshot_path(request.POST.get("image_path"))
    manual = request.POST.get("manual") in ("1", "true", "on", "yes")
    result = register_exit(
        request,
        plate,
        confidence=_parse_confidence(request),
        image_path=image_path,
        manual=manual,
        entry_time=entry_time,
    )
    if not result["ok"]:
        return fail(
            result.get("error", "出场失败"),
            data=result.get("data"),
            anomaly=result.get("anomaly"),
            need_entry_time=result.get("need_entry_time", False),
        )
    return ok(result["data"], message=result["message"], billing=result.get("billing"))