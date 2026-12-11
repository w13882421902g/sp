"""权限装饰器。"""
from functools import wraps

from django.shortcuts import render

from .models import get_role
from .utils.response import fail


def role_required(*roles):
    """限定角色访问；管理员始终放行。"""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            role = get_role(request.user)
            if role == "admin" or role in roles:
                return view_func(request, *args, **kwargs)
            if request.headers.get("x-requested-with") == "XMLHttpRequest" or \
                    request.path.startswith("/api/"):
                return fail("当前角色无权执行该操作")
            return render(request, "parking/403.html", {"required_roles": roles}, status=403)

        return wrapper

    return decorator


admin_required = role_required("admin")
operator_required = role_required("admin", "operator")