"""扫描超时未出场车辆并写入异常台账（可配 cron / 计划任务定时执行）。"""
from django.core.management.base import BaseCommand

from parking.services import scan_overdue


class Command(BaseCommand):
    help = "扫描在场超时车辆，生成“超时未出场”异常"

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=None, help="超时小时数，默认取 settings.PARKING")

    def handle(self, *args, **options):
        result = scan_overdue(options.get("hours"))
        self.stdout.write(self.style.SUCCESS(
            f"扫描完成：在场 {result['scanned']} 辆，新增超时异常 {result['created']} 条"
            f"（阈值 {result['hours']} 小时）"
        ))