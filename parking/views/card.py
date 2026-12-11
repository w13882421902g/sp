"""月卡管理：增删改、Excel 批量导入、批量延期。"""
from datetime import date, timedelta

from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from ..decorators import admin_required, operator_required
from ..forms import MonthlyCardForm
from ..models import MonthlyCard, Vehicle, validate_plate
from ..services import log_action
from ..utils import excel as excel_util
from ..utils.pagination import paginate
from ..utils.response import fail, form_errors, ok


@operator_required
def list_view(request):
    keyword = (request.GET.get("q") or "").strip()
    status = (request.GET.get("status") or "").strip()
    expiring = request.GET.get("expiring") == "1"

    queryset = MonthlyCard.objects.select_related("vehicle", "created_by")
    if keyword:
        queryset = queryset.filter(
            Q(vehicle__plate_no__icontains=keyword)
            | Q(vehicle__owner_name__icontains=keyword)
            | Q(vehicle__phone__icontains=keyword)
        )
    if status:
        queryset = queryset.filter(status=status)
    if expiring:
        today = date.today()
        queryset = queryset.filter(
            status="有效", end_date__gte=today, end_date__lte=today + timedelta(days=30)
        )

    page, querystring = paginate(request, queryset.order_by("-end_date", "-id"), per_page=10)
    context = {
        "page": page,
        "keyword": keyword,
        "status": status,
        "expiring": expiring,
        "querystring": querystring,
        "total": page.paginator.count,
        "today": date.today(),
        "expiring_count": MonthlyCard.objects.filter(
            status="有效", end_date__gte=date.today(),
            end_date__lte=date.today() + timedelta(days=30)
        ).count(),
    }
    if request.GET.get("partial"):
        return render(request, "parking/includes/card_table.html", context)
    return render(request, "parking/card_list.html", context)


@operator_required
def detail_view(request, pk):
    card = get_object_or_404(MonthlyCard.objects.select_related("vehicle"), pk=pk)
    return ok({
        "id": card.id,
        "vehicle": card.vehicle_id,
        "plate_no": card.vehicle.plate_no,
        "start_date": card.start_date.strftime("%Y-%m-%d"),
        "end_date": card.end_date.strftime("%Y-%m-%d"),
        "amount": str(card.amount),
        "status": card.status,
        "remark": card.remark,
    })


@admin_required
@require_POST
def save_view(request):
    pk = request.POST.get("id")
    instance = get_object_or_404(MonthlyCard, pk=pk) if pk else None
    form = MonthlyCardForm(request.POST, instance=instance)
    if not form.is_valid():
        return fail("表单校验未通过", errors=form_errors(form))
    card = form.save(commit=False)
    if not card.pk:
        card.created_by = request.user
    card.save()
    log_action(
        request, "编辑月卡" if instance else "新增月卡", card.vehicle.plate_no,
        f"{card.start_date}~{card.end_date} 金额{card.amount}元 状态{card.status}",
    )
    return ok({"id": card.id}, message="保存成功")


@admin_required
@require_POST
def delete_view(request, pk):
    card = get_object_or_404(MonthlyCard, pk=pk)
    plate = card.vehicle.plate_no
    card.delete()
    log_action(request, "删除月卡", plate, f"月卡#{pk}")
    return ok({"id": pk}, message="删除成功")


def template_view(request):
    """下载导入模板。"""
    buffer = excel_util.card_template_workbook()
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="monthly_card_template.xlsx"'
    return response


@admin_required
@require_POST
def import_view(request):
    upload = request.FILES.get("file")
    if not upload:
        return fail("请选择要导入的 Excel 文件")
    if not upload.name.lower().endswith((".xlsx", ".xlsm")):
        return fail("仅支持 .xlsx 格式，请先下载模板")

    rows, errors = excel_util.parse_card_workbook(upload.read())
    if errors and not rows:
        return fail(errors[0])

    result = {"total": len(rows), "success": 0, "skipped": 0, "failed": []}
    for row in rows:
        row_no = row["row"]
        plate = row["plate_no"]
        try:
            plate = validate_plate(plate)
        except Exception as exc:
            messages = getattr(exc, "messages", None) or [str(exc)]
            result["failed"].append({"row": row_no, "plate": plate, "reason": messages[0]})
            continue

        if not row["start_date"] or not row["end_date"]:
            result["failed"].append({"row": row_no, "plate": plate,
                                     "reason": "日期无法解析，请使用 YYYY-MM-DD"})
            continue
        if row["end_date"] < row["start_date"]:
            result["failed"].append({"row": row_no, "plate": plate,
                                     "reason": "到期日期早于生效日期"})
            continue

        vehicle = Vehicle.objects.filter(plate_no=plate).first()
        if vehicle is None:
            result["failed"].append({"row": row_no, "plate": plate,
                                     "reason": "车辆档案不存在，请先录入车辆"})
            continue

        overlap = MonthlyCard.objects.filter(
            vehicle=vehicle, status="有效",
            start_date__lte=row["end_date"], end_date__gte=row["start_date"],
        ).exists()
        if overlap:
            result["skipped"] += 1
            continue

        try:
            amount = float(row["amount"] or 0)
        except (TypeError, ValueError):
            amount = 0
        MonthlyCard.objects.create(
            vehicle=vehicle,
            start_date=row["start_date"],
            end_date=row["end_date"],
            amount=amount,
            status="有效",
            remark=row["remark"],
            created_by=request.user,
        )
        result["success"] += 1

    log_action(
        request, "导入月卡", f"{result['total']}行",
        f"成功{result['success']}，跳过{result['skipped']}，失败{len(result['failed'])}",
    )
    message = (
        f"导入完成：成功 {result['success']} 条，跳过 {result['skipped']} 条"
        f"（已存在有效月卡），失败 {len(result['failed'])} 条"
    )
    return ok(result, message=message)


@admin_required
@require_POST
def extend_view(request):
    """批量延期（扩展功能）。"""
    ids = request.POST.getlist("ids") or request.POST.getlist("ids[]")
    days = request.POST.get("days")
    try:
        days = int(days)
    except (TypeError, ValueError):
        return fail("延期天数必须为整数")
    if days <= 0 or days > 366:
        return fail("延期天数需在 1~366 天之间")
    cards = MonthlyCard.objects.filter(id__in=ids, status="有效")
    count = cards.count()
    if not count:
        return fail("请选择需要延期的有效月卡")
    for card in cards:
        card.end_date = card.end_date + timedelta(days=days)
        card.save(update_fields=["end_date", "updated_at"])
    log_action(request, "批量延期月卡", f"{count} 张", f"每张延长 {days} 天")
    return ok({"count": count, "days": days}, message=f"已为 {count} 张月卡延长 {days} 天")