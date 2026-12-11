"""Excel 导入 / 导出（openpyxl）。"""
import io
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
THIN = Side(style="thin", color="D0D7E2")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _write_sheet(ws, headers, rows, widths=None, title=None):
    start = 1
    if title:
        ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=14)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        ws.cell(row=1, column=1).alignment = CENTER
        start = 2
    for col, name in enumerate(headers, start=1):
        cell = ws.cell(row=start, column=col, value=name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = CENTER
        cell.border = BORDER
        if widths and col <= len(widths):
            ws.column_dimensions[get_column_letter(col)].width = widths[col - 1]
    for r, row in enumerate(rows, start=start + 1):
        for c, value in enumerate(row, start=1):
            if isinstance(value, datetime):
                value = value.strftime("%Y-%m-%d %H:%M:%S")
            elif isinstance(value, date):
                value = value.strftime("%Y-%m-%d")
            elif isinstance(value, Decimal):
                value = float(value)
            cell = ws.cell(row=r, column=c, value=value)
            cell.border = BORDER
            cell.alignment = LEFT if isinstance(value, str) and len(value) > 12 else CENTER
    ws.freeze_panes = ws.cell(row=start + 1, column=1)


def records_workbook(records, conditions="", operator=""):
    """停车记录台账导出。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "停车记录"
    headers = [
        "记录编号", "车牌号", "车主", "车型", "入场时间", "出场时间", "停车时长(分钟)",
        "应收金额(元)", "状态", "计费明细", "入场置信度", "出场置信度", "来源", "操作员",
    ]
    rows = []
    for record in records:
        rows.append([
            record.id,
            record.plate_no,
            record.vehicle.owner_name if record.vehicle else "-",
            record.vehicle.vehicle_type if record.vehicle else "-",
            record.entry_time,
            record.exit_time or "",
            record.duration_minutes if record.duration_minutes is not None else "",
            float(record.amount) if record.amount is not None else "",
            record.get_status_display(),
            (record.billing_detail or "").replace("\n", " | "),
            round(record.entry_confidence, 3) if record.entry_confidence else "",
            round(record.exit_confidence, 3) if record.exit_confidence else "",
            record.get_source_display(),
            record.entry_operator.username if record.entry_operator else "",
        ])
    _write_sheet(ws, headers, rows, widths=[9, 12, 10, 10, 20, 20, 13, 12, 9, 46, 10, 10, 10, 10])

    meta = wb.create_sheet("导出说明")
    meta.column_dimensions["A"].width = 18
    meta.column_dimensions["B"].width = 70
    info = [
        ("导出时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("导出人", operator or "-"),
        ("筛选条件", conditions or "全部记录"),
        ("记录条数", len(rows)),
        ("应收合计(元)", f"{sum(float(r.amount or 0) for r in records):.2f}"),
    ]
    for r, (key, value) in enumerate(info, start=1):
        meta.cell(row=r, column=1, value=key).font = Font(bold=True)
        meta.cell(row=r, column=2, value=value)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def card_template_workbook():
    """月卡批量导入模板。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "月卡导入"
    headers = ["车牌号", "生效日期", "到期日期", "金额", "备注"]
    rows = [
        ["川A12345", "2026-01-01", "2026-12-31", 1200, "示例数据，可删除"],
        ["川AD12345", "2026-03-01", "2026-09-30", 800, ""],
    ]
    _write_sheet(ws, headers, rows, widths=[16, 14, 14, 10, 30], title="月卡批量导入模板（日期格式 YYYY-MM-DD）")
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def parse_card_workbook(file_bytes):
    """解析月卡导入文件，返回 [{row, plate_no, start_date, end_date, amount, remark}]。"""
    errors = []
    rows = []
    try:
        wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    except Exception:
        return rows, ["文件无法解析，请使用 .xlsx 格式模板"]

    ws = wb["月卡导入"] if "月卡导入" in wb.sheetnames else wb.active
    header_row = None
    for r in range(1, min(ws.max_row, 10) + 1):
        values = [str(ws.cell(row=r, column=c).value or "").strip() for c in range(1, 6)]
        if "车牌" in values[0]:
            header_row = r
            break
    if header_row is None:
        return rows, ["未找到表头，请使用模板文件（首列为“车牌号”）"]

    for r in range(header_row + 1, ws.max_row + 1):
        plate = ws.cell(row=r, column=1).value
        start = ws.cell(row=r, column=2).value
        end = ws.cell(row=r, column=3).value
        amount = ws.cell(row=r, column=4).value
        remark = ws.cell(row=r, column=5).value
        if not any([plate, start, end, amount]):
            continue
        rows.append({
            "row": r,
            "plate_no": str(plate or "").strip().upper(),
            "start_date": _to_date(start),
            "end_date": _to_date(end),
            "amount": amount if amount not in (None, "") else 0,
            "remark": str(remark or "").strip(),
        })
    if not rows:
        errors.append("文件中没有可导入的数据行")
    return rows, errors


def _to_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y%m%d"):
        try:
            return datetime.strptime(text[:19] if "%H" in fmt else text[:10], fmt).date()
        except ValueError:
            continue
    return None