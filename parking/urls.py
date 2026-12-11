"""URL 路由。"""
from django.urls import path

from .views import access, anomaly, auth, card, home, log, record, space, stats, vehicle

urlpatterns = [
    path("", home.home, name="home"),

    # 认证
    path("login/", auth.login_view, name="login"),
    path("logout/", auth.logout_view, name="logout"),
    path("captcha/", auth.captcha_view, name="captcha"),

    # 车辆档案
    path("vehicle/", vehicle.list_view, name="vehicle_list"),
    path("vehicle/save/", vehicle.save_view, name="vehicle_save"),
    path("vehicle/options/", vehicle.options_view, name="vehicle_options"),
    path("vehicle/<int:pk>/", vehicle.detail_view, name="vehicle_detail"),
    path("vehicle/delete/<int:pk>/", vehicle.delete_view, name="vehicle_delete"),

    # 月卡
    path("card/", card.list_view, name="card_list"),
    path("card/save/", card.save_view, name="card_save"),
    path("card/<int:pk>/", card.detail_view, name="card_detail"),
    path("card/delete/<int:pk>/", card.delete_view, name="card_delete"),
    path("card/import/", card.import_view, name="card_import"),
    path("card/template/", card.template_view, name="card_template"),
    path("card/extend/", card.extend_view, name="card_extend"),

    # 收费岗
    path("access/in/", access.gate_in, name="gate_in"),
    path("access/out/", access.gate_out, name="gate_out"),
    path("api/recognize/", access.api_recognize, name="api_recognize"),
    path("api/entry/", access.api_entry, name="api_entry"),
    path("api/exit/", access.api_exit, name="api_exit"),

    # 停车记录
    path("record/", record.list_view, name="record_list"),
    path("record/<int:pk>/", record.detail_view, name="record_detail"),
    path("record/export/", record.export_view, name="record_export"),
    path("record/void/", record.batch_void_view, name="record_void"),

    # 异常台账
    path("anomaly/", anomaly.list_view, name="anomaly_list"),
    path("anomaly/handle/<int:pk>/", anomaly.handle_view, name="anomaly_handle"),
    path("anomaly/scan-overdue/", anomaly.scan_view, name="anomaly_scan"),

    # 统计看板
    path("stats/", stats.board, name="stats_board"),
    path("stats/api/overview/", stats.api_overview, name="stats_overview"),
    path("stats/api/day/", stats.api_day_detail, name="stats_day"),

    # 车位 / 规则设置
    path("space/", space.space_view, name="space_map"),
    path("space/save/", space.space_save_view, name="space_save"),
    path("space/delete/<int:pk>/", space.space_delete_view, name="space_delete"),
    path("space/generate/", space.space_generate_view, name="space_generate"),
    path("billing/", space.billing_view, name="billing"),
    path("billing/save/", space.billing_save_view, name="billing_save"),
    path("billing/preview/", space.billing_preview_view, name="billing_preview"),
    path("lot/save/", space.lot_save_view, name="lot_save"),
    path("billing/info/", vehicle.billing_info_view, name="billing_info"),

    # 操作日志
    path("log/", log.list_view, name="log_list"),
]