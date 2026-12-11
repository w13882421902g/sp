"""认证：登录、注销、图片验证码。"""
from django.contrib.auth import authenticate, login, logout
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from ..utils import captcha as captcha_util
from ..utils.response import fail, ok


def captcha_view(request):
    """生成验证码图片，并把答案写入 session。"""
    code = captcha_util.generate_code()
    request.session["captcha_code"] = code
    request.session.set_expiry(0)
    image = captcha_util.render(code)
    response = HttpResponse(image, content_type="image/png")
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    return response


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    error = ""
    username = ""
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        captcha_input = (request.POST.get("captcha") or "").strip().upper()
        expected = (request.session.get("captcha_code") or "").upper()

        if not expected or captcha_input != expected:
            error = "验证码不正确，请重新输入"
        elif not username or not password:
            error = "请输入用户名和密码"
        else:
            user = authenticate(request, username=username, password=password)
            if user is None:
                error = "用户名或密码错误"
            elif not user.is_active:
                error = "该账号已被禁用，请联系管理员"
            else:
                login(request, user)
                request.session.pop("captcha_code", None)
                nxt = request.POST.get("next") or request.GET.get("next") or ""
                if nxt and url_has_allowed_host_and_scheme(
                    nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
                ):
                    return redirect(nxt)
                return redirect("home")
        # 校验失败后刷新验证码，避免重放
        request.session.pop("captcha_code", None)

    return render(request, "parking/login.html", {
        "error": error,
        "username": username,
        "next": request.GET.get("next", ""),
    })


def logout_view(request):
    logout(request)
    return redirect(reverse("login"))