"""停车记录台账：查询、详情、导出、批量作废。"""
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from ..decorators import admin_required, operator_required
from ..models import Anomaly, ParkingRecord
from ..services import build_record_queryset, describe_filters, log_action, serialize_record
from ..utils import excel as excel_util
from ..utils.pagination import paginate
from ..utils.response import fail, ok


@operator_required
def list_view(request):
    queryset = build_record_queryset(request.GET)
    page, querystring = paginate(request, queryset, per_page=12)
    context = {
        "page": page,
        "querystring": querystring,
        "total": page.paginator.count,
        "params": {
            "plate": request.GET.get("plate", ""),
            "status": request.GET.get("status", ""),
            "start": request.GET.get("start", ""),
            "end": request.GET.get("end", ""),
        },
        "status_choices": ParkingRecord.STATUS_CHOICES,
        "is_admin": (getattr(getattr(request.user, "profile", None), "role", "") == "admin"
                     or request.user.is_superuser),
    }
    if request.GET.get("partial"):
        return render(request, "parking/includes/record_table.html", context)
    return render(request, "parking/record_list.html", context)


@operator_required
def detail_view(request, pk):
    record = get_object_or_404(
        ParkingRecord.objects.select_related("vehicle", "entry_operator", "exit_operator", "space"),
        pk=pk,
    )
    data = serialize_record(record)
    data["anomalies"] = [
        {
            "id": item.id,
            "type": item.anomaly_type,
            "message": item.message,
            "status": item.status,
            "created_at": item.created_at.strftime("%Y-%m-%d %H:%M"),
        }
        for item in Anomaly.objects.filter(record=record).order_by("-id")
    ]
    return ok(data)


@operator_required
def export_view(request):
    queryset = build_record_queryset(request.GET)
    records = list(queryset[:20000])
    if not records:
        return fail("当前筛选条件下没有可导出的记录")
    buffer = excel_util.records_workbook(
        records,
        conditions=describe_filters(request.GET),
        operator=request.user.get_username(),
    )
    log_action(request, "导出记录", f"{len(records)} 条", describe_filters(request.GET))
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="parking_records_{__import__("datetime").datetime.now():%Y%m%d%H%M%S}.xlsx"'
    )
    return response


@admin_required
@require_POST
def batch_void_view(request):
    ids = request.POST.getlist("ids") or request.POST.getlist("ids[]")
    if not ids:
        return fail("请选择要作废的记录")
    records = ParkingRecord.objects.filter(id__in=ids).exclude(status__in=["在场", "已作废"])
    count = records.count()
    if not count:
        return fail("所选记录不可作废（在场或已作废记录不允许作废）")
    for record in records:
        record.mark_void()
    log_action(request, "批量作废记录", f"{count} 条", "记录号：" + ",".join(str(i) for i in ids[:30]))
    return ok({"count": count}, message=f"已作废 {count} 条记录")