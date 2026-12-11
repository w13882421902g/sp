"""操作日志查看（扩展功能）。"""
from django.db.models import Q
from django.shortcuts import render

from ..decorators import admin_required
from ..models import OperationLog
from ..utils.pagination import paginate


@admin_required
def list_view(request):
    keyword = (request.GET.get("q") or "").strip()
    action = (request.GET.get("action") or "").strip()
    start = (request.GET.get("start") or "").strip()
    end = (request.GET.get("end") or "").strip()

    queryset = OperationLog.objects.select_related("user")
    if keyword:
        queryset = queryset.filter(
            Q(target__icontains=keyword) | Q(detail__icontains=keyword)
            | Q(user__username__icontains=keyword)
        )
    if action:
        queryset = queryset.filter(action=action)
    if start:
        queryset = queryset.filter(created_at__date__gte=start)
    if end:
        queryset = queryset.filter(created_at__date__lte=end)

    page, querystring = paginate(request, queryset.order_by("-id"), per_page=15)
    actions = (OperationLog.objects.order_by("action")
               .values_list("action", flat=True).distinct())
    return render(request, "parking/log_list.html", {
        "page": page,
        "querystring": querystring,
        "total": page.paginator.count,
        "actions": actions,
        "params": {"q": keyword, "action": action, "start": start, "end": end},
    })