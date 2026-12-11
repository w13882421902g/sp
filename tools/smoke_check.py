"""页面与接口冒烟检查（可直接运行，不污染数据库）。

用法：
    python tools/smoke_check.py

工作方式：登录管理员账号，逐个请求页面与接口；业务写入放在事务中并回滚。
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "smartpark.settings")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

import django  # noqa: E402

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.db import transaction  # noqa: E402
from django.test import Client  # noqa: E402

User = get_user_model()

PAGES = [
    ("/", "工作台跳转"),
    ("/stats/", "数据看板"),
    ("/vehicle/", "车辆档案"),
    ("/card/", "月卡管理"),
    ("/access/in/", "入场抓拍"),
    ("/access/out/", "出场结算"),
    ("/record/", "停车记录"),
    ("/anomaly/", "异常台账"),
    ("/space/", "车位图"),
    ("/billing/", "计费规则"),
    ("/log/", "操作日志"),
]

API_GET = [
    ("/stats/api/overview/", "看板聚合数据"),
    ("/stats/api/day/", "按日流水"),
    ("/vehicle/options/", "车辆下拉"),
    ("/vehicle/1/", "车辆详情"),
]

failures = []


def check(label, condition, detail=""):
    status = "OK  " if condition else "FAIL"
    print(f"[{status}] {label} {detail}")
    if not condition:
        failures.append(label)


def main():
    client = Client()

    # 未登录访问业务页面应跳转登录
    response = client.get("/record/")
    check("未登录跳转登录页", response.status_code == 302 and "/login/" in response["Location"],
          f"HTTP {response.status_code}")

    response = client.get("/login/")
    check("登录页渲染", response.status_code == 200 and "验证码" in response.content.decode())

    response = client.get("/captcha/")
    check("验证码接口", response.status_code == 200 and response["Content-Type"] == "image/png")

    # 管理员登录（绕过验证码写 session）
    session = client.session
    session["captcha_code"] = "TEST"
    session.save()
    response = client.post("/login/", {"username": "admin", "password": "admin123", "captcha": "test"})
    check("管理员登录", response.status_code == 302, f"HTTP {response.status_code}")

    for url, label in PAGES:
        resp = client.get(url, follow=True)
        check(f"页面 {label} {url}", resp.status_code == 200 and len(resp.content) > 2000,
              f"HTTP {resp.status_code}, {len(resp.content)} bytes")

    for url, label in API_GET:
        resp = client.get(url)
        ok = resp.status_code == 200 and resp.json().get("status")
        check(f"接口 {label} {url}", ok, f"HTTP {resp.status_code}")

    # 业务写入（事务内，最后回滚）
    try:
        with transaction.atomic():
            body = client.post("/api/entry/", {"plate": "川A88888"}).json()
            check("入场接口", body["status"], body.get("message") or body.get("error"))
            body = client.post("/api/exit/", {"plate": "川A88888"}).json()
            check("出场接口与计费", body["status"],
                  f"应收 {body.get('billing', {}).get('amount_text')} 元")
            body = client.post("/api/entry/", {"plate": "川A88888"}).json()
            check("60 秒幂等", body["status"] is False or body.get("duplicated"),
                  body.get("error") or "已复用原记录")

            resp = client.get("/record/export/")
            check("导出 Excel", resp.status_code == 200 and "spreadsheetml" in resp["Content-Type"],
                  f"{len(resp.content)} bytes")

            resp = client.get("/card/template/")
            check("月卡模板下载", resp.status_code == 200 and len(resp.content) > 3000,
                  f"{len(resp.content)} bytes")

            body = client.post("/billing/preview/", {
                "entry_time": "2026-12-10 08:00", "exit_time": "2026-12-10 11:00",
            }).json()
            check("计费试算", body["status"], f"应收 {body.get('data', {}).get('amount_text')} 元")

            raise RuntimeError("rollback")
    except RuntimeError:
        pass

    print("-" * 56)
    if failures:
        print(f"存在 {len(failures)} 项失败：{failures}")
        return 1
    print("全部冒烟检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())