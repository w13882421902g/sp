"""车位图、车场设置与计费规则（扩展功能）。"""
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from ..decorators import admin_required, operator_required
from ..forms import BillingRuleForm, ParkingLotForm, ParkingSpaceForm
from ..models import BillingRule, ParkingLot, ParkingSpace, ParkingRecord
from ..services import log_action
from ..utils.response import fail, form_errors, ok


@operator_required
def space_view(request):
    lot = ParkingLot.default()
    spaces = list(ParkingSpace.objects.filter(lot=lot).order_by("zone", "code"))
    in_park = ParkingRecord.objects.filter(status="在场").count()
    stats = {
        "total": len(spaces) or lot.total_spaces,
        "planned": lot.total_spaces,
        "free": sum(1 for s in spaces if s.status == "空闲"),
        "occupied": sum(1 for s in spaces if s.status == "占用"),
        "repair": sum(1 for s in spaces if s.status == "维修"),
        "in_park": in_park,
        "unassigned": max(in_park - sum(1 for s in spaces if s.status == "占用"), 0),
    }
    zones = {}
    for space in spaces:
        zones.setdefault(space.zone, []).append(space)
    return render(request, "parking/space.html", {
        "lot": lot,
        "zones": zones,
        "spaces": spaces,
        "stats": stats,
    })


@admin_required
@require_POST
def space_save_view(request):
    pk = request.POST.get("id")
    instance = get_object_or_404(ParkingSpace, pk=pk) if pk else None
    form = ParkingSpaceForm(request.POST, instance=instance)
    if not form.is_valid():
        return fail("表单校验未通过", errors=form_errors(form))
    space = form.save()
    log_action(request, "编辑车位" if instance else "新增车位",
               f"{space.zone}{space.code}", f"状态 {space.status}")
    return ok({"id": space.id}, message="保存成功")


@admin_required
@require_POST
def space_delete_view(request, pk):
    space = get_object_or_404(ParkingSpace, pk=pk)
    if space.status == "占用":
        return fail("车位当前被占用，请先完成出场结算")
    label = f"{space.zone}{space.code}"
    space.delete()
    log_action(request, "删除车位", label)
    return ok({"id": pk}, message="删除成功")


@admin_required
@require_POST
def space_generate_view(request):
    """按车场总车位数批量生成车位。"""
    lot = ParkingLot.default()
    zone = (request.POST.get("zone") or "A").strip().upper()[:8] or "A"
    try:
        count = int(request.POST.get("count") or 0)
    except (TypeError, ValueError):
        return fail("车位数量必须为数字")
    if count < 1 or count > 200:
        return fail("单次生成数量需在 1~200 之间")

    existing = set(ParkingSpace.objects.filter(lot=lot, zone=zone).values_list("code", flat=True))
    created = 0
    for index in range(1, count + 1):
        code = f"{index:02d}"
        if code in existing:
            continue
        ParkingSpace.objects.create(lot=lot, zone=zone, code=code, status="空闲")
        created += 1
    log_action(request, "批量生成车位", f"{zone}区", f"新增 {created} 个")
    return ok({"created": created}, message=f"{zone}区新增 {created} 个车位")


@admin_required
def billing_view(request):
    rule = BillingRule.objects.filter(is_active=True).order_by("-id").first()
    if rule is None:
        rule = BillingRule.objects.create(name="默认计费规则")
    return render(request, "parking/billing.html", {
        "rule": rule,
        "lot": ParkingLot.default(),
        "form": BillingRuleForm(instance=rule),
    })


@admin_required
@require_POST
def billing_save_view(request):
    rule = BillingRule.objects.filter(is_active=True).order_by("-id").first()
    form = BillingRuleForm(request.POST, instance=rule)
    if not form.is_valid():
        return fail("表单校验未通过", errors=form_errors(form))
    rule = form.save()
    log_action(
        request, "修改计费规则", rule.name,
        f"免费{rule.free_minutes}分钟，首小时{rule.first_hour_fee}元，"
        f"后续{rule.extra_hour_fee}元/小时，封顶{rule.daily_cap}元",
    )
    return ok({"id": rule.id}, message="计费规则已保存，将对新的出场结算生效")


@admin_required
@require_POST
def billing_preview_view(request):
    """计费试算：用当前规则计算任意时间段的费用（验证计费纯函数）。"""
    from datetime import datetime

    from ..models import BillingRule
    from ..utils import billing

    raw_entry = (request.POST.get("entry_time") or "").replace("T", " ")
    raw_exit = (request.POST.get("exit_time") or "").replace("T", " ")

    def parse(value):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None

    entry = parse(raw_entry)
    exit_at = parse(raw_exit)
    if entry is None or exit_at is None:
        return fail("请填写正确的入场与出场时间")
    if exit_at < entry:
        return fail("出场时间不能早于入场时间")

    rule = BillingRule.current()
    monthly = request.POST.get("monthly") in ("1", "true", "on")
    result = billing.calculate(entry, exit_at, rule, monthly_card_valid=monthly)
    return ok({
        "amount": float(result["amount"]),
        "amount_text": f"{result['amount']:.2f}",
        "duration_minutes": result["duration_minutes"],
        "detail": result["detail"],
        "daily": result["daily"],
    })


@admin_required
@require_POST
def lot_save_view(request):
    lot = ParkingLot.default()
    form = ParkingLotForm(request.POST, instance=lot)
    if not form.is_valid():
        return fail("表单校验未通过", errors=form_errors(form))
    lot = form.save()
    log_action(request, "修改车场信息", lot.name, f"总车位 {lot.total_spaces}")
    return ok({"id": lot.id}, message="车场信息已保存")