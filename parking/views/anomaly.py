"""异常台账：查询、处理、超时扫描。"""
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..decorators import admin_required, operator_required
from ..models import Anomaly
from ..services import log_action, scan_overdue
from ..utils.pagination import paginate
from ..utils.response import fail, ok


@operator_required
def list_view(request):
    keyword = (request.GET.get("q") or "").strip()
    anomaly_type = (request.GET.get("type") or "").strip()
    status = (request.GET.get("status") or "").strip()

    queryset = Anomaly.objects.select_related("record", "handler")
    if keyword:
        queryset = queryset.filter(Q(plate_no__icontains=keyword) | Q(message__icontains=keyword))
    if anomaly_type:
        queryset = queryset.filter(anomaly_type=anomaly_type)
    if status:
        queryset = queryset.filter(status=status)

    page, querystring = paginate(request, queryset.order_by("-id"), per_page=12)
    context = {
        "page": page,
        "querystring": querystring,
        "total": page.paginator.count,
        "types": Anomaly.TYPE_CHOICES,
        "statuses": Anomaly.STATUS_CHOICES,
        "params": {"q": keyword, "type": anomaly_type, "status": status},
        "pending_count": Anomaly.objects.filter(status="待处理").count(),
    }
    if request.GET.get("partial"):
        return render(request, "parking/includes/anomaly_table.html", context)
    return render(request, "parking/anomaly_list.html", context)


@operator_required
@require_POST
def handle_view(request, pk):
    anomaly = get_object_or_404(Anomaly, pk=pk)
    if anomaly.status == "已处理":
        return fail("该异常已处理，请勿重复操作")
    note = (request.POST.get("note") or "").strip()
    anomaly.status = "已处理"
    anomaly.handler = request.user
    anomaly.handled_at = timezone.now()
    anomaly.handle_note = note[:200]
    anomaly.save(update_fields=["status", "handler", "handled_at", "handle_note"])
    log_action(request, "处理异常", f"异常#{anomaly.id}", f"{anomaly.anomaly_type} {note}")
    return ok(
        {"id": anomaly.id, "handler": request.user.get_username(),
         "handled_at": anomaly.handled_at.strftime("%Y-%m-%d %H:%M")},
        message="异常已标记处理",
    )


@admin_required
@require_POST
def scan_view(request):
    result = scan_overdue()
    log_action(request, "扫描超时未出场", f"在场{result['scanned']}辆", f"新增异常 {result['created']} 条")
    return ok(result, message=f"扫描完成：在场 {result['scanned']} 辆，新增超时异常 {result['created']} 条")