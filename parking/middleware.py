"""登录拦截中间件：白名单之外的页面与接口都要求登录。"""
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse


def _is_ajax(request):
    return (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in (request.headers.get("accept") or "")
        or request.path.startswith("/api/")
        or request.GET.get("partial") == "1"
    )


class LoginRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.whitelist = tuple(settings.LOGIN_WHITELIST)

    def __call__(self, request):
        path = request.path_info
        if request.user.is_authenticated or path.startswith(self.whitelist):
            return self.get_response(request)

        if _is_ajax(request):
            return JsonResponse(
                {"status": False, "data": None, "error": "登录已失效，请重新登录",
                 "login_required": True},
                json_dumps_params={"ensure_ascii": False},
            )

        login_url = reverse("login")
        return redirect(f"{login_url}?next={path}")