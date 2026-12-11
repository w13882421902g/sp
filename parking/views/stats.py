"""数据统计看板：真实数据库聚合。"""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncHour
from django.shortcuts import render
from django.utils import timezone

from ..decorators import operator_required
from ..models import Anomaly, ParkingLot, ParkingRecord, Vehicle
from ..utils.response import ok


def _day_range(days=7, today=None):
    today = today or timezone.now().date()
    return [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


@operator_required
def board(request):
    lot = ParkingLot.default()
    return render(request, "parking/stats.html", {"lot": lot})


@operator_required
def api_overview(request):
    today = timezone.now().date()
    lot = ParkingLot.default()

    today_entry = ParkingRecord.objects.filter(entry_time__date=today).count()
    today_exit = ParkingRecord.objects.filter(exit_time__date=today).count()
    in_park = ParkingRecord.objects.filter(status="在场").count()
    total_spaces = lot.total_spaces or 0
    occupancy = round(in_park / total_spaces * 100, 1) if total_spaces else 0.0

    revenue_qs = ParkingRecord.objects.filter(exit_time__date=today).exclude(status="已作废")
    today_revenue = revenue_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")

    pending_anomaly = Anomaly.objects.filter(status="待处理").count()

    # 近 7 日收入趋势
    days = _day_range(7, today)
    start = days[0]
    revenue_rows = (
        ParkingRecord.objects.filter(exit_time__date__gte=start, exit_time__date__lte=today)
        .exclude(status="已作废")
        .annotate(day=TruncDate("exit_time"))
        .values("day")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("day")
    )
    revenue_map = {
        row["day"].strftime("%Y-%m-%d"): {
            "amount": float(row["total"] or 0), "count": row["count"]
        }
        for row in revenue_rows
        if row["day"]
    }
    trend = {
        "dates": [d.strftime("%m-%d") for d in days],
        "full_dates": [d.strftime("%Y-%m-%d") for d in days],
        "amounts": [round(revenue_map.get(d.strftime("%Y-%m-%d"), {}).get("amount", 0), 2)
                    for d in days],
        "counts": [revenue_map.get(d.strftime("%Y-%m-%d"), {}).get("count", 0) for d in days],
    }

    # 车型分布
    type_rows = (
        Vehicle.objects.values("vehicle_type")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    types = [{"name": row["vehicle_type"] or "未分类", "value": row["count"]} for row in type_rows]

    # 24 小时进场分布（今日）
    hour_rows = (
        ParkingRecord.objects.filter(entry_time__date=today)
        .annotate(hour=TruncHour("entry_time"))
        .values("hour")
        .annotate(count=Count("id"))
    )
    hour_map = {row["hour"].hour: row["count"] for row in hour_rows if row["hour"]}
    hours = [{"hour": f"{h:02d}", "count": hour_map.get(h, 0)} for h in range(24)]

    return ok({
        "metrics": {
            "today_entry": today_entry,
            "today_exit": today_exit,
            "in_park": in_park,
            "total_spaces": total_spaces,
            "occupancy": occupancy,
            "today_revenue": float(today_revenue),
            "today_revenue_text": f"{today_revenue:.2f}",
            "pending_anomaly": pending_anomaly,
            "free_spaces": max(total_spaces - in_park, 0),
            "lot_name": lot.name,
            "date": today.strftime("%Y-%m-%d"),
        },
        "trend": trend,
        "types": types,
        "hours": hours,
    })


@operator_required
def api_day_detail(request):
    """图表联动：点击某日收入，返回该日流水明细。"""
    raw = (request.GET.get("date") or "").strip()
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        return ok({"date": raw, "records": [], "total": 0.0, "count": 0})

    records = (
        ParkingRecord.objects.filter(exit_time__date=day)
        .exclude(status="已作废")
        .select_related("vehicle")
        .order_by("-exit_time")[:200]
    )
    rows = [{
        "id": r.id,
        "plate_no": r.plate_no,
        "exit_time": r.exit_time.strftime("%H:%M:%S") if r.exit_time else "",
        "duration_text": r.duration_text,
        "amount": float(r.amount or 0),
        "status": r.get_status_display(),
    } for r in records]
    total = sum(r["amount"] for r in rows)
    return ok({
        "date": day.strftime("%Y-%m-%d"),
        "records": rows,
        "count": len(rows),
        "total": round(total, 2),
    })