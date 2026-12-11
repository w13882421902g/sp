"""初始化演示数据：账号、车场、车位、车辆、月卡、计费规则、历史记录、异常。

用法：
    python manage.py seed_demo          # 首次部署执行
    python manage.py seed_demo --reset  # 清空业务数据后重新生成
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from parking.models import (
    Anomaly,
    BillingRule,
    MonthlyCard,
    ParkingLot,
    ParkingRecord,
    ParkingSpace,
    Profile,
    Vehicle,
)
from parking.utils import billing

User = get_user_model()

# 车位分区规划：合计 80，与车场“总车位”保持一致
ZONES = [("A", 24), ("B", 24), ("C", 20), ("D", 12)]

VEHICLES = [
    ("川A12345", "张伟", "13800138001", "小型车", "白色"),
    ("川A88662", "李娜", "13800138002", "小型车", "黑色"),
    ("川AD12345", "王强", "13800138003", "新能源车", "蓝色"),
    ("川AF66778", "刘敏", "13800138004", "新能源车", "灰色"),
    ("川B55678", "陈晨", "13800138005", "中型车", "银色"),
    ("川A66699", "杨帆", "13800138006", "小型车", "红色"),
    ("川A32108", "赵磊", "13800138007", "大型车", "蓝色"),
    ("川A90876", "孙丽", "13800138008", "小型车", "白色"),
    ("川AD88990", "周涛", "13800138009", "新能源车", "黑色"),
    ("川A55443", "吴静", "13800138010", "小型车", "灰色"),
    ("川A77821", "郑凯", "13800138011", "中型车", "白色"),
    ("川A10293", "冯雪", "13800138012", "小型车", "红色"),
]


class Command(BaseCommand):
    help = "初始化演示数据"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="清空业务数据后重建")

    def handle(self, *args, **options):
        random.seed(20261210)

        if options["reset"]:
            ParkingRecord.objects.all().delete()
            Anomaly.objects.all().delete()
            MonthlyCard.objects.all().delete()
            Vehicle.objects.all().delete()
            ParkingSpace.objects.all().delete()
            self.stdout.write(self.style.WARNING("已清空既有业务数据"))

        users = self.create_users()
        lot = ParkingLot.objects.first() or ParkingLot.objects.create(
            name="校园中心停车场", total_spaces=80, address="校区东门 · 综合楼地下层", phone="028-8888-6666"
        )
        lot.total_spaces = max(lot.total_spaces, 80)
        lot.save()

        rule = self.create_rule()
        self.create_spaces(lot)
        self.create_vehicles()
        self.create_cards(users)
        self.create_records(users, rule)

        self.stdout.write(self.style.SUCCESS("演示数据初始化完成"))
        self.stdout.write("  管理员：admin / admin123")
        self.stdout.write("  收费员：cashier / cashier123")

    # ------------------------------------------------------------------
    def create_users(self):
        users = {}
        for username, password, role, first_name, phone in [
            ("admin", "admin123", "admin", "系统管理员", "13900000001"),
            ("cashier", "cashier123", "operator", "前台收费员", "13900000002"),
        ]:
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password(password)
                user.is_staff = role == "admin"
                user.is_superuser = role == "admin"
                user.first_name = first_name
                user.save()
                self.stdout.write(f"创建账号 {username}（{password}）")
            Profile.objects.get_or_create(user=user, defaults={"role": role, "phone": phone})
            users[role] = user
        return users

    def create_rule(self):
        rule = BillingRule.objects.filter(is_active=True).first()
        if rule is None:
            rule = BillingRule.objects.create(
                name="校园停车标准计费规则",
                free_minutes=15,
                unit_minutes=15,
                first_hour_fee=Decimal("5.00"),
                extra_hour_fee=Decimal("2.00"),
                daily_cap=Decimal("30.00"),
                is_active=True,
            )
            self.stdout.write("创建默认计费规则")
        return rule

    def create_spaces(self, lot):
        """按分区补齐车位（幂等），合计与车场“总车位”一致。"""
        created = 0
        for zone, count in ZONES:
            existing = set(
                ParkingSpace.objects.filter(lot=lot, zone=zone).values_list("code", flat=True)
            )
            for index in range(1, count + 1):
                code = f"{index:02d}"
                if code in existing:
                    continue
                ParkingSpace.objects.create(lot=lot, zone=zone, code=code, status="空闲")
                created += 1
        total = ParkingSpace.objects.filter(lot=lot).count()
        self.stdout.write(f"车位就绪：本次新增 {created} 个，当前共 {total} 个（规划 {sum(c for _, c in ZONES)} 个）")

    def create_vehicles(self):
        for plate, owner, phone, vtype, color in VEHICLES:
            Vehicle.objects.get_or_create(
                plate_no=plate,
                defaults={
                    "owner_name": owner,
                    "phone": phone,
                    "vehicle_type": vtype,
                    "color": color,
                    "status": "正常",
                },
            )

    def create_cards(self, users):
        if MonthlyCard.objects.exists():
            return
        today = date.today()
        plans = [
            ("川A12345", -60, 305, 1200),
            ("川AD12345", -120, 245, 900),
            ("川A66699", -10, 20, 300),   # 即将到期，用于到期提醒
            ("川A90876", -30, 335, 1000),
        ]
        for plate, start_offset, end_offset, amount in plans:
            vehicle = Vehicle.objects.filter(plate_no=plate).first()
            if not vehicle:
                continue
            MonthlyCard.objects.create(
                vehicle=vehicle,
                start_date=today + timedelta(days=start_offset),
                end_date=today + timedelta(days=end_offset),
                amount=Decimal(amount),
                status="有效",
                created_by=users["admin"],
                remark="演示数据",
            )
        self.stdout.write("创建 4 张月卡")

    def create_records(self, users, rule):
        if ParkingRecord.objects.exists():
            self.stdout.write(self.style.WARNING("已存在停车记录，跳过历史数据生成"))
            self.fix_spaces()
            return

        now = timezone.now()
        cashier = users["operator"]
        admin = users["admin"]
        plates = [v[0] for v in VEHICLES]
        monthly_plates = set(MonthlyCard.objects.values_list("vehicle__plate_no", flat=True))

        # 历史 7 天：每天 8~14 笔，入场/出场时间随机
        for offset in range(6, -1, -1):
            day = now - timedelta(days=offset)
            count = random.randint(8, 14)
            for _ in range(count):
                plate = random.choice(plates)
                entry_hour = random.randint(7, 20)
                entry_minute = random.randint(0, 59)
                entry_time = day.replace(hour=entry_hour, minute=entry_minute,
                                         second=random.randint(0, 59), microsecond=0)
                stay_minutes = random.choice([8, 12, 25, 45, 75, 95, 130, 185, 240, 320, 480])
                exit_time = entry_time + timedelta(minutes=stay_minutes)
                if exit_time > now:
                    exit_time = now - timedelta(minutes=random.randint(1, 30))
                if exit_time <= entry_time:
                    continue
                vehicle = Vehicle.objects.filter(plate_no=plate).first()
                is_monthly = plate in monthly_plates and vehicle and vehicle.has_valid_card(exit_time)
                result = billing.calculate(entry_time, exit_time, rule, monthly_card_valid=is_monthly)
                if result["monthly"]:
                    status = "月卡"
                elif result["is_free"]:
                    status = "免费"
                else:
                    status = "已收费"
                ParkingRecord.objects.create(
                    plate_no=plate,
                    vehicle=vehicle,
                    entry_time=entry_time,
                    exit_time=exit_time,
                    duration_minutes=result["duration_minutes"],
                    amount=result["amount"],
                    billing_detail=result["detail"],
                    status=status,
                    entry_confidence=round(random.uniform(0.86, 0.99), 3),
                    exit_confidence=round(random.uniform(0.82, 0.99), 3),
                    source="auto" if random.random() > 0.15 else "manual",
                    entry_operator=cashier if random.random() > 0.3 else admin,
                    exit_operator=cashier,
                )

        # 今日在场车辆
        in_park_plates = random.sample(plates, 6)
        free_spaces = list(ParkingSpace.objects.filter(status="空闲").order_by("zone", "code"))
        for index, plate in enumerate(in_park_plates):
            entry_time = now - timedelta(hours=random.randint(1, 9), minutes=random.randint(0, 59))
            space = free_spaces.pop() if free_spaces else None
            if space:
                space.status = "占用"
                space.plate_no = plate
                space.save(update_fields=["status", "plate_no", "updated_at"])
            ParkingRecord.objects.create(
                plate_no=plate,
                vehicle=Vehicle.objects.filter(plate_no=plate).first(),
                entry_time=entry_time,
                status="在场",
                entry_confidence=round(random.uniform(0.85, 0.98), 3),
                entry_operator=cashier,
                source="auto",
                space=space,
            )

        # 异常样例
        sample = ParkingRecord.objects.filter(status="已收费").first()
        Anomaly.objects.create(
            plate_no="川A55443", anomaly_type="无入场记录",
            message="出口识别到车头照片，但未找到进场记录，等待人工补录", status="待处理",
        )
        Anomaly.objects.create(
            plate_no="川A10293", anomaly_type="识别低置信",
            message="出场识别置信度 0.62，低于阈值，已人工确认车牌", status="待处理",
            record=sample,
        )
        Anomaly.objects.create(
            plate_no="川B55678", anomaly_type="重复入场",
            message="车辆存在未结束的在场记录，入口再次触发抓拍", status="已处理",
            handler=admin, handled_at=now - timedelta(hours=2), handle_note="已核对监控，车辆未离场",
        )
        self.stdout.write(f"生成历史停车记录 {ParkingRecord.objects.count()} 条")
        self.fix_spaces()

    def fix_spaces(self):
        """给在场记录补齐车位占用，保持一致。"""
        in_park = ParkingRecord.objects.filter(status="在场", space__isnull=True)
        for record in in_park:
            space = ParkingSpace.objects.filter(status="空闲").first()
            if space:
                space.status = "占用"
                space.plate_no = record.plate_no
                space.save(update_fields=["status", "plate_no", "updated_at"])
                record.space = space
                record.save(update_fields=["space", "updated_at"])