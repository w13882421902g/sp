"""业务服务层：入场、出场、计费结算、异常与日志。

视图层只负责取参、校验权限与返回 JSON，业务规则集中在这里。
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (
    Anomaly,
    BillingRule,
    MonthlyCard,
    OperationLog,
    ParkingLot,
    ParkingRecord,
    ParkingSpace,
    Vehicle,
    validate_plate,
)
from .utils import billing, plate as plate_util
from .utils.images import normalize_snapshot_path

logger = logging.getLogger(__name__)


def now():
    return timezone.now()


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_action(request, action, target="", detail=""):
    """记录操作日志（扩展功能：操作日志）。"""
    user = getattr(request, "user", None)
    OperationLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        target=str(target)[:64],
        detail=str(detail)[:500],
        ip=client_ip(request),
    )


def add_anomaly(anomaly_type, plate_no="", message="", record=None, dedupe_hours=6):
    """写入异常台账；同类型同车牌的待处理异常在窗口期内不重复写入。"""
    query = Anomaly.objects.filter(anomaly_type=anomaly_type, status="待处理")
    if plate_no:
        query = query.filter(plate_no=plate_no)
    if record is not None:
        query = query.filter(record=record)
    if dedupe_hours and query.filter(created_at__gte=now() - timedelta(hours=dedupe_hours)).exists():
        return query.first()
    return Anomaly.objects.create(
        anomaly_type=anomaly_type,
        plate_no=plate_no or "",
        message=message[:255],
        record=record,
    )


def get_or_create_vehicle(plate_no):
    vehicle = Vehicle.objects.filter(plate_no=plate_no).first()
    if vehicle:
        return vehicle
    return Vehicle.objects.create(
        plate_no=plate_no,
        owner_name="临时车辆",
        phone="",
        vehicle_type="小型车",
        remark="系统自动建档",
    )


def normalize_plate(value):
    """校验并规范化车牌；非法时抛出 ValueError。"""
    try:
        return validate_plate(value)
    except Exception as exc:
        messages = getattr(exc, "messages", None) or [str(exc)]
        raise ValueError(messages[0])


# ------------------------------------------------------------------ 出场计费
def settle_record(record, exit_time, *, image_path="", confidence=None,
                  operator=None, manual=False, billing_rule=None):
    """结算一条在场记录：计算金额、写回出场信息、释放车位。"""
    vehicle = record.vehicle or get_or_create_vehicle(record.plate_no)
    record.vehicle = vehicle

    exit_day = exit_time.date()
    card_valid = MonthlyCard.objects.filter(
        vehicle=vehicle, status="有效", start_date__lte=exit_day, end_date__gte=exit_day
    ).exists()

    rule = billing_rule or BillingRule.current()
    result = billing.calculate(record.entry_time, exit_time, rule, monthly_card_valid=card_valid)

    if result["monthly"]:
        status = "月卡"
    elif result["is_free"]:
        status = "免费"
    else:
        status = "已收费"

    record.exit_time = exit_time
    record.duration_minutes = result["duration_minutes"]
    record.amount = result["amount"]
    record.billing_detail = result["detail"]
    record.status = status
    if image_path:
        record.exit_image = image_path
    record.exit_confidence = confidence
    record.exit_operator = operator
    if manual:
        record.source = "manual"
    record.save()

    release_space(record)

    if confidence is not None and confidence < settings.PARKING["CONFIDENCE_THRESHOLD"]:
        add_anomaly(
            "识别低置信",
            record.plate_no,
            f"出场识别置信度 {confidence:.2f} 低于阈值 "
            f"{settings.PARKING['CONFIDENCE_THRESHOLD']:.2f}，已人工确认",
            record=record,
        )
    return record, result


def release_space(record):
    space = record.space
    if not space:
        space = ParkingSpace.objects.filter(plate_no=record.plate_no, status="占用").first()
    if space:
        space.status = "空闲"
        space.plate_no = ""
        space.save(update_fields=["status", "plate_no", "updated_at"])


def assign_space(lot, plate_no):
    space = ParkingSpace.objects.filter(lot=lot, status="空闲").order_by("zone", "code").first()
    if not space:
        return None
    space.status = "占用"
    space.plate_no = plate_no
    space.save(update_fields=["status", "plate_no", "updated_at"])
    return space


# ------------------------------------------------------------------ 入场
def register_entry(request, plate, *, confidence=None, image_path="", manual=False,
                   occurred_at=None):
    """车辆入场。

    返回 dict：
      ok / error / data(record) / duplicated(幂等) / need_manual(需要人工确认)
    """
    plate = (plate or "").strip().upper()
    if not plate:
        return {"ok": False, "error": "请提供车牌号或重新抓拍识别"}

    event_time = occurred_at or now()
    idempotent_seconds = settings.PARKING["IDEMPOTENT_SECONDS"]

    # 1) 幂等：同车牌在窗口期内重复请求，直接返回已有记录
    recent = (
        ParkingRecord.objects.filter(
            plate_no=plate, entry_time__gte=event_time - timedelta(seconds=idempotent_seconds)
        )
        .order_by("-id")
        .first()
    )
    if recent:
        return {
            "ok": True,
            "duplicated": True,
            "data": serialize_record(recent),
            "message": f"{idempotent_seconds}秒内重复请求，已返回原记录，未重复建单",
        }

    # 2) 已有未结束记录 -> 重复入场异常
    in_park = (
        ParkingRecord.objects.filter(plate_no=plate, status="在场").order_by("-entry_time").first()
    )
    if in_park:
        add_anomaly(
            "重复入场",
            plate,
            f"车辆已于 {in_park.entry_time:%Y-%m-%d %H:%M} 入场，仍有未结束记录",
            record=in_park,
        )
        return {
            "ok": False,
            "error": f"该车牌存在未结束的在场记录（入场时间 {in_park.entry_time:%Y-%m-%d %H:%M}），"
                     f"已记入“重复入场”异常",
            "data": serialize_record(in_park),
            "anomaly": "重复入场",
        }

    # 3) 车位已满
    lot = ParkingLot.default()
    occupied = ParkingRecord.objects.filter(status="在场").count()
    if occupied >= lot.total_spaces:
        add_anomaly("车位已满", plate, f"车场已满：{occupied}/{lot.total_spaces}，拒绝入场")
        return {
            "ok": False,
            "error": f"车位已满（{occupied}/{lot.total_spaces}），已拒绝入场并记入异常",
            "anomaly": "车位已满",
        }

    # 4) 建单
    with transaction.atomic():
        vehicle = get_or_create_vehicle(plate)
        space = assign_space(lot, plate)
        record = ParkingRecord.objects.create(
            plate_no=plate,
            vehicle=vehicle,
            entry_time=event_time,
            status="在场",
            entry_image=image_path,
            entry_confidence=confidence,
            entry_operator=request.user if request.user.is_authenticated else None,
            source="manual" if manual else "auto",
            space=space,
        )

    if confidence is not None and confidence < settings.PARKING["CONFIDENCE_THRESHOLD"]:
        add_anomaly(
            "识别低置信",
            plate,
            f"入场识别置信度 {confidence:.2f} 低于阈值 "
            f"{settings.PARKING['CONFIDENCE_THRESHOLD']:.2f}，已人工确认",
            record=record,
        )

    log_action(
        request, "车辆入场", plate,
        f"记录#{record.id} 车位{space.code if space else '未分配'} "
        f"来源{'人工' if manual else '自动'}",
    )
    return {
        "ok": True,
        "duplicated": False,
        "data": serialize_record(record),
        "message": f"车辆 {plate} 入场成功",
    }


# ------------------------------------------------------------------ 出场
def register_exit(request, plate, *, confidence=None, image_path="", manual=False,
                  entry_time=None):
    """车辆出场：配对入场记录并结算。"""
    plate = (plate or "").strip().upper()
    if not plate:
        return {"ok": False, "error": "请提供车牌号或重新抓拍识别"}

    record = (
        ParkingRecord.objects.filter(plate_no=plate, status="在场")
        .order_by("-entry_time")
        .first()
    )

    # 无入场记录
    if not record:
        if not entry_time:
            add_anomaly("无入场记录", plate, "车辆出场时未找到在场记录，等待人工补录入场时间")
            return {
                "ok": False,
                "need_entry_time": True,
                "error": "未找到该车辆的入场记录，已记入“无入场记录”异常；请补录入场时间后结算",
                "anomaly": "无入场记录",
            }
        if entry_time >= now():
            return {"ok": False, "need_entry_time": True, "error": "补录的入场时间必须早于当前时间"}
        with transaction.atomic():
            vehicle = get_or_create_vehicle(plate)
            record = ParkingRecord.objects.create(
                plate_no=plate,
                vehicle=vehicle,
                entry_time=entry_time,
                status="在场",
                source="manual",
                entry_operator=request.user if request.user.is_authenticated else None,
                remark="无入场记录，人工补录入场时间",
            )
        log_action(request, "补录入场", plate, f"记录#{record.id} 入场时间 {entry_time:%Y-%m-%d %H:%M}")
        add_anomaly(
            "无入场记录", plate,
            f"已补录入场时间 {entry_time:%Y-%m-%d %H:%M} 并完成结算，请复核",
            record=record,
        )

    exit_time = now()
    if exit_time < record.entry_time:
        return {"ok": False, "error": "出场时间早于入场时间，请检查系统时间"}

    record, result = settle_record(
        record,
        exit_time,
        image_path=image_path,
        confidence=confidence,
        operator=request.user if request.user.is_authenticated else None,
        manual=manual,
    )
    log_action(
        request, "车辆出场", plate,
        f"记录#{record.id} 金额{result['amount']}元 状态{record.status}",
    )
    return {
        "ok": True,
        "data": serialize_record(record),
        "billing": {
            "amount": float(result["amount"]),
            "amount_text": f"{result['amount']:.2f}",
            "duration_minutes": result["duration_minutes"],
            "detail": result["detail"],
        },
        "message": f"车辆 {plate} 出场结算完成，应收 {result['amount']:.2f} 元",
    }


# ------------------------------------------------------------------ 超时未出场
def scan_overdue(hours=None):
    """扫描在场超时车辆并写入异常台账（可由页面按钮或管理命令触发）。"""
    hours = hours or settings.PARKING["OVERDUE_HOURS"]
    deadline = now() - timedelta(hours=hours)
    records = ParkingRecord.objects.filter(status="在场", entry_time__lte=deadline)
    created = 0
    for record in records:
        existed = Anomaly.objects.filter(
            record=record, anomaly_type="超时未出场", status="待处理"
        ).exists()
        if existed:
            continue
        Anomaly.objects.create(
            record=record,
            plate_no=record.plate_no,
            anomaly_type="超时未出场",
            message=f"入场时间 {record.entry_time:%Y-%m-%d %H:%M}，已超过 {hours} 小时未出场",
        )
        created += 1
    return {"scanned": records.count(), "created": created, "hours": hours}


# ------------------------------------------------------------------ 序列化
def serialize_record(record):
    if record is None:
        return None
    return {
        "id": record.id,
        "plate_no": record.plate_no,
        "owner_name": record.vehicle.owner_name if record.vehicle else "",
        "vehicle_type": record.vehicle.vehicle_type if record.vehicle else "",
        "entry_time": record.entry_time.strftime("%Y-%m-%d %H:%M:%S") if record.entry_time else "",
        "exit_time": record.exit_time.strftime("%Y-%m-%d %H:%M:%S") if record.exit_time else "",
        "duration_minutes": record.duration_minutes,
        "duration_text": record.duration_text,
        "amount": float(record.amount) if record.amount is not None else None,
        "amount_text": f"{record.amount:.2f}" if record.amount is not None else "",
        "billing_detail": record.billing_detail,
        "status": record.status,
        "status_label": record.get_status_display(),
        "entry_image": record.entry_image_url,
        "exit_image": record.exit_image_url,
        "entry_confidence": record.entry_confidence,
        "exit_confidence": record.exit_confidence,
        "source": record.source,
        "source_label": record.get_source_display(),
        "space": record.space.code if record.space else "",
        "entry_operator": record.entry_operator.username if record.entry_operator else "",
        "exit_operator": record.exit_operator.username if record.exit_operator else "",
        "remark": record.remark,
    }


def build_record_queryset(params):
    """按筛选条件构建停车记录查询集（列表与导出共用）。"""
    qs = ParkingRecord.objects.select_related("vehicle", "entry_operator", "exit_operator", "space")
    plate = (params.get("plate") or "").strip().upper()
    status = (params.get("status") or "").strip()
    start = (params.get("start") or "").strip()
    end = (params.get("end") or "").strip()

    if plate:
        qs = qs.filter(Q(plate_no__icontains=plate) | Q(vehicle__owner_name__icontains=plate))
    if status:
        qs = qs.filter(status=status)
    if start:
        qs = qs.filter(entry_time__date__gte=start)
    if end:
        qs = qs.filter(entry_time__date__lte=end)
    return qs.order_by("-entry_time", "-id")


def describe_filters(params):
    parts = []
    if params.get("plate"):
        parts.append(f"车牌/车主包含“{params['plate']}”")
    if params.get("status"):
        parts.append(f"状态={params['status']}")
    if params.get("start"):
        parts.append(f"入场日期≥{params['start']}")
    if params.get("end"):
        parts.append(f"入场日期≤{params['end']}")
    return "；".join(parts) if parts else "全部记录"


def plate_status():
    return plate_util.status()