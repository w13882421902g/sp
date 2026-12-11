"""首页跳转：管理员进看板，收费员进收费岗。"""
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from ..models import get_role


@login_required
def home(request):
    role = get_role(request.user)
    if role == "admin":
        return redirect("stats_board")
    return redirect("gate_in")


def forbidden(request, exception=None):
    return render(request, "parking/403.html", status=403)