"""统一 Ajax 返回结构。"""
from decimal import Decimal

from django.http import JsonResponse


def ok(data=None, **extra):
    payload = {"status": True, "data": data, "error": None}
    payload.update(extra)
    return JsonResponse(payload, safe=False)


def fail(error="操作失败", data=None, errors=None, **extra):
    payload = {"status": False, "data": data, "error": error}
    if errors:
        payload["errors"] = errors
    payload.update(extra)
    return JsonResponse(payload, safe=False)


def form_errors(form):
    """把 ModelForm 的错误整理成 {字段: [消息]}。"""
    return {field: [str(msg) for msg in msgs] for field, msgs in form.errors.items()}


def jsonable(value):
    """把 Decimal / datetime 等转成前端可用类型。"""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    return value