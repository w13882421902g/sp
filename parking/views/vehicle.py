"""车辆档案管理。"""
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from ..decorators import operator_required
from ..forms import VehicleForm
from ..models import BillingRule, MonthlyCard, Vehicle
from ..services import log_action
from ..utils.pagination import paginate
from ..utils.response import fail, form_errors, ok


def _rows(page_obj):
    """给每辆车补上“有效月卡”信息，避免模板里 N+1 查询。"""
    vehicles = list(page_obj.object_list)
    today = None
    cards = MonthlyCard.objects.filter(
        vehicle__in=vehicles, status="有效"
    ).select_related("vehicle")
    valid = {}
    for card in cards:
        if card.is_valid_now:
            valid[card.vehicle_id] = card
    return [{"vehicle": v, "valid_card": valid.get(v.id)} for v in vehicles]


@operator_required
def list_view(request):
    keyword = (request.GET.get("q") or "").strip()
    queryset = Vehicle.objects.all()
    if keyword:
        queryset = queryset.filter(
            Q(plate_no__icontains=keyword)
            | Q(owner_name__icontains=keyword)
            | Q(phone__icontains=keyword)
        )
    page, querystring = paginate(request, queryset.order_by("-id"), per_page=8)
    context = {
        "page": page,
        "rows": _rows(page),
        "keyword": keyword,
        "querystring": querystring,
        "total": page.paginator.count,
    }
    if request.GET.get("partial"):
        return render(request, "parking/includes/vehicle_table.html", context)
    return render(request, "parking/vehicle_list.html", context)


@operator_required
def detail_view(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    card = vehicle.latest_card()
    data = {
        "id": vehicle.id,
        "plate_no": vehicle.plate_no,
        "owner_name": vehicle.owner_name,
        "phone": vehicle.phone,
        "vehicle_type": vehicle.vehicle_type,
        "color": vehicle.color,
        "status": vehicle.status,
        "remark": vehicle.remark,
        "photo": vehicle.photo.url if vehicle.photo else "",
        "card": {
            "start_date": card.start_date.strftime("%Y-%m-%d") if card else "",
            "end_date": card.end_date.strftime("%Y-%m-%d") if card else "",
            "status": card.status if card else "",
            "valid": bool(card and card.is_valid_now),
        },
        "created_at": vehicle.created_at.strftime("%Y-%m-%d %H:%M"),
    }
    return ok(data)


@operator_required
@require_POST
def save_view(request):
    pk = request.POST.get("id")
    instance = get_object_or_404(Vehicle, pk=pk) if pk else None
    form = VehicleForm(request.POST, request.FILES, instance=instance)
    if not form.is_valid():
        return fail("表单校验未通过", errors=form_errors(form))
    vehicle = form.save()
    log_action(
        request, "编辑车辆" if instance else "新增车辆", vehicle.plate_no,
        f"车主 {vehicle.owner_name} 车型 {vehicle.vehicle_type}",
    )
    return ok({
        "id": vehicle.id,
        "plate_no": vehicle.plate_no,
        "created": instance is None,
    }, message="保存成功")


@operator_required
@require_POST
def delete_view(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    plate = vehicle.plate_no
    record_count = vehicle.records.count()
    vehicle.delete()
    log_action(request, "删除车辆", plate, f"关联记录 {record_count} 条（记录保留，车辆置空）")
    return ok({"id": pk}, message="删除成功")


@operator_required
def options_view(request):
    """月卡表单中的车辆下拉数据。"""
    keyword = (request.GET.get("q") or "").strip()
    queryset = Vehicle.objects.filter(status="正常")
    if keyword:
        queryset = queryset.filter(
            Q(plate_no__icontains=keyword)
            | Q(owner_name__icontains=keyword)
            | Q(phone__icontains=keyword)
        )
    items = [
        {"id": v.id, "plate_no": v.plate_no, "owner_name": v.owner_name}
        for v in queryset.order_by("-id")[:30]
    ]
    return ok(items)


@operator_required
def billing_info_view(request):
    """当前计费规则（前端展示计费说明用）。"""
    rule = BillingRule.current()
    if isinstance(rule, dict):
        data = dict(rule)
    else:
        data = rule.to_data()
        data["name"] = rule.name
    return ok(data)