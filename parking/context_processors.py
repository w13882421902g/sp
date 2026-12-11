"""模板上下文：导航与全局状态。"""
from django.utils import timezone

from .models import Anomaly, ParkingLot, ParkingRecord, get_role

ROLE_LABELS = {"admin": "管理员", "operator": "收费员"}


def nav_context(request):
    if not request.user.is_authenticated:
        return {}
    role = get_role(request.user)
    lot = ParkingLot.objects.filter(is_active=True).order_by("id").first()
    return {
        "current_role": role,
        "current_role_label": ROLE_LABELS.get(role, "用户"),
        "nav_lot": lot,
        "nav_in_park": ParkingRecord.objects.filter(status="在场").count(),
        "nav_pending_anomaly": Anomaly.objects.filter(status="待处理").count(),
        "now": timezone.now(),
    }