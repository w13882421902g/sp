"""计费纯函数模块。

规则（与需求说明一致）：
- 免费 15 分钟；
- 首小时 5 元，之后 2 元/小时；
- 按 15 分钟向上取整；
- 单日封顶 30 元；
- 跨天按自然日分别计算。

本模块不依赖 Django，可独立单元测试。规则由调用方（视图层）从数据库读取后传入，
视图层不写死任何金额。
"""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from math import ceil

MONEY = Decimal("0.01")


# ------------------------------------------------------------------ 工具
def _get(rule, key, default=None):
    """兼容 dict 与模型对象两种规则载体。"""
    if rule is None:
        return default
    if isinstance(rule, dict):
        return rule.get(key, default)
    return getattr(rule, key, default)


def to_decimal(value):
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def money(value):
    """金额保留两位小数（四舍五入）。"""
    return to_decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def format_minutes(minutes):
    minutes = int(minutes or 0)
    return f"{minutes // 60}小时{minutes % 60}分"


def next_day_start(moment):
    return datetime.combine(moment.date() + timedelta(days=1), datetime.min.time())


def split_by_day(entry_time, exit_time):
    """按自然日切分停车区间。

    返回 [(date, start, end, seconds)]，各段秒数之和等于总秒数。
    """
    segments = []
    cursor = entry_time
    while cursor < exit_time:
        boundary = min(next_day_start(cursor), exit_time)
        seconds = int((boundary - cursor).total_seconds())
        if seconds > 0:
            segments.append((cursor.date(), cursor, boundary, seconds))
        cursor = boundary
    return segments


def _seconds_to_minutes(segments):
    """秒 -> 分钟（向下取整，余秒计入最后一段，保证总时长不丢分钟）。"""
    total_seconds = sum(s[3] for s in segments)
    total_minutes = int(ceil(total_seconds / 60))
    minutes = [s[3] // 60 for s in segments]
    if minutes:
        minutes[-1] += total_minutes - sum(minutes)
    return total_minutes, minutes


def _segment_fee(minutes, rule):
    """单日计费：minutes 为该日扣除免费时长后的计费分钟数。"""
    if minutes <= 0:
        return money(0), "未产生费用"

    first_hour_fee = to_decimal(_get(rule, "first_hour_fee", 5))
    extra_hour_fee = to_decimal(_get(rule, "extra_hour_fee", 2))
    unit_minutes = int(_get(rule, "unit_minutes", 15) or 15)
    daily_cap = to_decimal(_get(rule, "daily_cap", 30))

    if minutes <= 60:
        fee = first_hour_fee
        formula = f"首小时{_fmt(first_hour_fee)}元"
    else:
        extra_minutes = minutes - 60
        blocks = int(ceil(extra_minutes / unit_minutes))
        unit_price = extra_hour_fee * unit_minutes / Decimal(60)
        extra_fee = money(unit_price * blocks)
        fee = money(first_hour_fee + extra_fee)
        formula = (
            f"首小时{_fmt(first_hour_fee)}元 + 超出{extra_minutes}分钟按{unit_minutes}分钟"
            f"计{blocks}段×{_fmt(unit_price, 2)}元/段={_fmt(extra_fee)}元"
        )

    if fee > daily_cap:
        formula += f"，达单日封顶{_fmt(daily_cap)}元"
        fee = money(daily_cap)
    return money(fee), formula


def _fmt(value, places=2):
    """金额文本化：按指定小数位四舍五入。"""
    exp = Decimal("1").scaleb(-places)
    return f"{to_decimal(value).quantize(exp, rounding=ROUND_HALF_UP):.{places}f}"


# ------------------------------------------------------------------ 主函数
def calculate(entry_time, exit_time, rule, monthly_card_valid=False):
    """计算停车费用。

    :param entry_time: 入场时间（datetime）
    :param exit_time: 出场时间（datetime）
    :param rule: 计费规则（dict 或 BillingRule 实例）
    :param monthly_card_valid: 出场时刻是否处于有效月卡期内
    :return: dict(amount, duration_minutes, detail, daily, is_free, monthly)
    """
    if not isinstance(entry_time, datetime) or not isinstance(exit_time, datetime):
        raise TypeError("entry_time / exit_time 必须为 datetime")
    if exit_time < entry_time:
        raise ValueError("出场时间不能早于入场时间")

    total_seconds = int((exit_time - entry_time).total_seconds())
    if total_seconds < 60:
        total_minutes = 1 if total_seconds > 0 else 0
    else:
        total_minutes = int(ceil(total_seconds / 60))

    free_minutes = int(_get(rule, "free_minutes", 15) or 0)
    rule_name = _get(rule, "name", None)

    if monthly_card_valid:
        detail = (
            f"停车时长 {format_minutes(total_minutes)}（{total_minutes}分钟）；"
            f"车辆处于月卡有效期内，免收停车费"
        )
        return {
            "amount": money(0),
            "duration_minutes": total_minutes,
            "detail": detail,
            "daily": [],
            "is_free": True,
            "monthly": True,
        }

    if total_minutes <= free_minutes:
        detail = (
            f"停车时长 {format_minutes(total_minutes)}（{total_minutes}分钟）；"
            f"未超过免费时长{free_minutes}分钟，免收停车费"
        )
        return {
            "amount": money(0),
            "duration_minutes": total_minutes,
            "detail": detail,
            "daily": [],
            "is_free": True,
            "monthly": False,
        }

    segments = split_by_day(entry_time, exit_time)
    total_minutes, minutes_list = _seconds_to_minutes(segments)

    lines = [
        f"停车时长 {format_minutes(total_minutes)}（{total_minutes}分钟），"
        f"免费时长{free_minutes}分钟，按自然日分段计费"
        + (f"（规则：{rule_name}）" if rule_name else "")
    ]
    remaining_free = free_minutes
    total_fee = Decimal("0")
    daily_rows = []

    for idx, ((day, start, end, _sec), mins) in enumerate(zip(segments, minutes_list), start=1):
        deduct = min(remaining_free, mins)
        remaining_free -= deduct
        billable = mins - deduct
        fee, formula = _segment_fee(billable, rule)
        total_fee += fee
        daily_rows.append({
            "date": day.strftime("%Y-%m-%d"),
            "start": start.strftime("%H:%M"),
            "end": end.strftime("%H:%M"),
            "minutes": int(mins),
            "billable_minutes": int(billable),
            "fee": f"{fee:.2f}",
        })
        free_note = f"，扣除免费{deduct}分钟" if deduct else ""
        lines.append(
            f"第{idx}段 {day:%Y-%m-%d} {start:%H:%M}~{end:%H:%M}："
            f"停车{mins}分钟{free_note}，计费{billable}分钟，{formula}，小计{fee:.2f}元"
        )

    total_fee = money(total_fee)
    lines.append(f"应收合计 {total_fee:.2f} 元")
    return {
        "amount": total_fee,
        "duration_minutes": total_minutes,
        "detail": "\n".join(lines),
        "daily": daily_rows,
        "is_free": total_fee == 0,
        "monthly": False,
    }


def preview(entry_time, exit_time, rule):
    """前端试算接口使用的简化输出。"""
    result = calculate(entry_time, exit_time, rule)
    result["amount_text"] = f"{result['amount']:.2f}"
    return result