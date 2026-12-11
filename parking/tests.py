"""单元测试与流程测试。"""
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Anomaly,
    BillingRule,
    MonthlyCard,
    ParkingLot,
    ParkingRecord,
    ParkingSpace,
    Profile,
    Vehicle,
    validate_plate,
)
from .utils import billing

User = get_user_model()

RULE = {
    "free_minutes": 15,
    "unit_minutes": 15,
    "first_hour_fee": "5.00",
    "extra_hour_fee": "2.00",
    "daily_cap": "30.00",
}


class BillingTests(TestCase):
    """计费纯函数测试（不访问数据库）。"""

    def calc(self, minutes, **kwargs):
        start = datetime(2026, 12, 10, 8, 0)
        return billing.calculate(start, start + timedelta(minutes=minutes), RULE, **kwargs)

    def test_free_within_15_minutes(self):
        self.assertEqual(self.calc(10)["amount"], Decimal("0.00"))
        self.assertEqual(self.calc(15)["amount"], Decimal("0.00"))

    def test_first_hour_flat_fee(self):
        self.assertEqual(self.calc(16)["amount"], Decimal("5.00"))
        self.assertEqual(self.calc(60)["amount"], Decimal("5.00"))

    def test_extra_unit_rounding(self):
        # 免费 15 分钟先从总时长扣除：61 分钟 -> 计费 46 分钟，仍按首小时收费
        self.assertEqual(self.calc(61)["amount"], Decimal("5.00"))
        # 90 分钟 -> 计费 75 分钟，超出 15 分钟按 1 段
        self.assertEqual(self.calc(90)["amount"], Decimal("5.50"))
        # 120 分钟 -> 计费 105 分钟，超出 45 分钟 = 3 段
        self.assertEqual(self.calc(120)["amount"], Decimal("6.50"))

    def test_five_hours(self):
        # 300 分钟：计费 285 分钟，超出 225 分钟 = 15 段
        self.assertEqual(self.calc(300)["amount"], Decimal("12.50"))

    def test_daily_cap(self):
        # 同一天内 00:00 - 23:59，计费分钟远超封顶值
        start = datetime(2026, 12, 10, 0, 0)
        result = billing.calculate(start, start + timedelta(minutes=1439), RULE)
        self.assertEqual(len(result["daily"]), 1)
        self.assertEqual(result["amount"], Decimal("30.00"))

    def test_cross_day_separately(self):
        entry = datetime(2026, 12, 10, 20, 0)
        exit_at = datetime(2026, 12, 11, 8, 0)
        result = billing.calculate(entry, exit_at, RULE)
        self.assertEqual(result["duration_minutes"], 720)
        self.assertEqual(len(result["daily"]), 2)
        # 第一天 240 分钟（扣 15 分钟免费）=> 10.50；第二天 480 分钟 => 19.00
        self.assertEqual(result["daily"][0]["fee"], "10.50")
        self.assertEqual(result["daily"][1]["fee"], "19.00")
        self.assertEqual(result["amount"], Decimal("29.50"))

    def test_monthly_card_free(self):
        result = self.calc(300, monthly_card_valid=True)
        self.assertEqual(result["amount"], Decimal("0.00"))
        self.assertTrue(result["monthly"])
        self.assertIn("月卡", result["detail"])

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            billing.calculate(datetime(2026, 12, 10, 9), datetime(2026, 12, 10, 8), RULE)


class PlateTests(TestCase):
    def test_valid_plates(self):
        for plate in ["川A12345", "川AD12345", "京A88888", "粤B1234A"]:
            self.assertEqual(validate_plate(plate), plate)

    def test_invalid_plates(self):
        for plate in ["", "12345", "川A1234", "AA12345", "川I12345"]:
            with self.assertRaises(Exception):
                validate_plate(plate)


class BaseFlow(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="admin123")
        Profile.objects.create(user=self.admin, role="admin")
        self.cashier = User.objects.create_user("cashier", password="cashier123")
        Profile.objects.create(user=self.cashier, role="operator")
        self.lot = ParkingLot.objects.create(name="测试车场", total_spaces=5)
        for i in range(1, 6):
            ParkingSpace.objects.create(lot=self.lot, zone="A", code=f"{i:02d}")
        self.rule = BillingRule.objects.create(
            name="测试规则", free_minutes=15, unit_minutes=15,
            first_hour_fee=Decimal("5"), extra_hour_fee=Decimal("2"),
            daily_cap=Decimal("30"), is_active=True,
        )
        self.client = Client()

    def login(self, user="cashier", password="cashier123"):
        self.client.force_login(User.objects.get(username=user))


class AuthTests(BaseFlow):
    def test_anonymous_redirected(self):
        response = self.client.get(reverse("vehicle_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_ajax_anonymous_gets_json(self):
        response = self.client.get(reverse("vehicle_list"), HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["status"])

    def test_captcha_whitelisted(self):
        response = self.client.get(reverse("captcha"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("captcha_code", self.client.session)

    def test_login_requires_captcha(self):
        response = self.client.post(reverse("login"), {
            "username": "admin", "password": "admin123", "captcha": "XXXX",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "验证码不正确")

    def test_login_success(self):
        session = self.client.session
        session["captcha_code"] = "ABCD"
        session.save()
        response = self.client.post(reverse("login"), {
            "username": "admin", "password": "admin123", "captcha": "abcd",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get("_auth_user_id"))


class VehicleAjaxTests(BaseFlow):
    def setUp(self):
        super().setUp()
        self.login()

    def test_create_vehicle(self):
        response = self.client.post(reverse("vehicle_save"), {
            "plate_no": "川A12345", "owner_name": "张三", "phone": "13800138000",
            "vehicle_type": "小型车", "status": "正常",
        }, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertTrue(response.json()["status"])
        self.assertTrue(Vehicle.objects.filter(plate_no="川A12345").exists())

    def test_invalid_plate_returns_field_error(self):
        response = self.client.post(reverse("vehicle_save"), {
            "plate_no": "川A1234", "owner_name": "张三", "phone": "13800138000",
            "vehicle_type": "小型车", "status": "正常",
        })
        body = response.json()
        self.assertFalse(body["status"])
        self.assertIn("plate_no", body["errors"])

    def test_duplicate_plate_rejected(self):
        Vehicle.objects.create(plate_no="川A12345", owner_name="李四", phone="13900139000")
        response = self.client.post(reverse("vehicle_save"), {
            "plate_no": "川A12345", "owner_name": "张三", "phone": "13800138000",
            "vehicle_type": "小型车", "status": "正常",
        })
        self.assertIn("plate_no", response.json()["errors"])

    def test_list_partial_search(self):
        Vehicle.objects.create(plate_no="川A12345", owner_name="李四", phone="13900139000")
        response = self.client.get(reverse("vehicle_list"), {"q": "12345", "partial": "1"})
        self.assertContains(response, "川A12345")


class CardTests(BaseFlow):
    def setUp(self):
        super().setUp()
        self.login("admin", "admin123")
        self.vehicle = Vehicle.objects.create(
            plate_no="川A12345", owner_name="张三", phone="13800138000"
        )

    def test_date_order_validation(self):
        response = self.client.post(reverse("card_save"), {
            "vehicle": self.vehicle.id, "start_date": "2026-12-31",
            "end_date": "2026-12-01", "amount": "300", "status": "有效",
        })
        body = response.json()
        self.assertFalse(body["status"])
        self.assertIn("end_date", body["errors"])

    def test_create_card(self):
        response = self.client.post(reverse("card_save"), {
            "vehicle": self.vehicle.id, "start_date": "2026-01-01",
            "end_date": "2026-12-31", "amount": "300", "status": "有效",
        })
        self.assertTrue(response.json()["status"])
        self.assertEqual(MonthlyCard.objects.count(), 1)


class GateFlowTests(BaseFlow):
    def setUp(self):
        super().setUp()
        self.login()

    def test_entry_creates_record(self):
        response = self.client.post(reverse("api_entry"), {"plate": "川A12345"})
        body = response.json()
        self.assertTrue(body["status"])
        record = ParkingRecord.objects.get(plate_no="川A12345")
        self.assertEqual(record.status, "在场")
        self.assertTrue(record.vehicle is not None)
        self.assertTrue(record.space is not None)

    def test_entry_idempotent_within_60s(self):
        self.client.post(reverse("api_entry"), {"plate": "川A12345"})
        response = self.client.post(reverse("api_entry"), {"plate": "川A12345"})
        body = response.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["duplicated"])
        self.assertEqual(ParkingRecord.objects.filter(plate_no="川A12345").count(), 1)

    def test_duplicate_entry_anomaly(self):
        record = ParkingRecord.objects.create(
            plate_no="川A12345", entry_time=timezone.now() - timedelta(hours=2), status="在场"
        )
        response = self.client.post(reverse("api_entry"), {"plate": "川A12345"})
        body = response.json()
        self.assertFalse(body["status"])
        self.assertEqual(body["anomaly"], "重复入场")
        self.assertTrue(Anomaly.objects.filter(anomaly_type="重复入场").exists())
        self.assertEqual(ParkingRecord.objects.filter(status="在场").count(), 1)

    def test_lot_full_rejected(self):
        for i in range(5):
            ParkingRecord.objects.create(
                plate_no=f"川A0000{i}", entry_time=timezone.now() - timedelta(hours=1),
                status="在场",
            )
        response = self.client.post(reverse("api_entry"), {"plate": "川B11111"})
        body = response.json()
        self.assertFalse(body["status"])
        self.assertEqual(body["anomaly"], "车位已满")
        self.assertTrue(Anomaly.objects.filter(anomaly_type="车位已满").exists())

    def test_exit_billing(self):
        entry = timezone.now() - timedelta(minutes=130)
        record = ParkingRecord.objects.create(plate_no="川A12345", entry_time=entry, status="在场")
        response = self.client.post(reverse("api_exit"), {"plate": "川A12345"})
        body = response.json()
        self.assertTrue(body["status"])
        record.refresh_from_db()
        self.assertEqual(record.status, "已收费")
        self.assertEqual(record.amount, Decimal("7.00"))  # 130 分钟 -> 115 分钟计费
        self.assertEqual(record.duration_minutes, 130)
        self.assertIn("应收合计", record.billing_detail)

    def test_exit_with_monthly_card_is_free(self):
        vehicle = Vehicle.objects.create(plate_no="川A12345", owner_name="张三", phone="13800138000")
        today = timezone.now().date()
        MonthlyCard.objects.create(
            vehicle=vehicle, start_date=today - timedelta(days=5),
            end_date=today + timedelta(days=25), amount=Decimal("300"), status="有效",
        )
        ParkingRecord.objects.create(
            plate_no="川A12345", vehicle=vehicle,
            entry_time=timezone.now() - timedelta(hours=4), status="在场",
        )
        response = self.client.post(reverse("api_exit"), {"plate": "川A12345"})
        self.assertTrue(response.json()["status"])
        record = ParkingRecord.objects.get(plate_no="川A12345")
        self.assertEqual(record.status, "月卡")
        self.assertEqual(record.amount, Decimal("0.00"))

    def test_exit_without_entry_requires_manual_time(self):
        response = self.client.post(reverse("api_exit"), {"plate": "川A99999"})
        body = response.json()
        self.assertFalse(body["status"])
        self.assertTrue(body["need_entry_time"])
        self.assertTrue(Anomaly.objects.filter(anomaly_type="无入场记录").exists())

        entry_time = (timezone.now() - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
        response = self.client.post(reverse("api_exit"), {
            "plate": "川A99999", "entry_time": entry_time, "manual": "1",
        })
        body = response.json()
        self.assertTrue(body["status"])
        record = ParkingRecord.objects.get(plate_no="川A99999")
        self.assertEqual(record.source, "manual")
        self.assertGreater(record.amount, 0)

    def test_low_confidence_creates_anomaly(self):
        self.client.post(reverse("api_entry"), {"plate": "川A12345", "confidence": "0.5"})
        self.assertTrue(Anomaly.objects.filter(anomaly_type="识别低置信").exists())

    def test_space_released_after_exit(self):
        self.client.post(reverse("api_entry"), {"plate": "川A12345"})
        record = ParkingRecord.objects.get(plate_no="川A12345")
        space = record.space
        self.assertEqual(space.status, "占用")
        self.client.post(reverse("api_exit"), {"plate": "川A12345"})
        space.refresh_from_db()
        self.assertEqual(space.status, "空闲")


class StatsAndExportTests(BaseFlow):
    def setUp(self):
        super().setUp()
        self.login("admin", "admin123")
        now = timezone.now()
        ParkingRecord.objects.create(
            plate_no="川A12345", entry_time=now - timedelta(hours=3),
            exit_time=now, duration_minutes=180, amount=Decimal("8.00"), status="已收费",
        )

    def test_overview_metrics(self):
        response = self.client.get(reverse("stats_overview"))
        data = response.json()["data"]
        self.assertEqual(data["metrics"]["today_exit"], 1)
        self.assertEqual(len(data["trend"]["dates"]), 7)
        self.assertEqual(len(data["hours"]), 24)

    def test_day_detail(self):
        day = timezone.now().date().isoformat()
        response = self.client.get(reverse("stats_day"), {"date": day})
        self.assertEqual(response.json()["data"]["count"], 1)

    def test_export_excel(self):
        response = self.client.get(reverse("record_export"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response["Content-Type"])

    def test_operator_forbidden_billing(self):
        self.login()
        response = self.client.get(reverse("billing"))
        self.assertEqual(response.status_code, 403)


class RecordTests(BaseFlow):
    def setUp(self):
        super().setUp()
        self.login()
        now = timezone.now()
        self.record = ParkingRecord.objects.create(
            plate_no="川A12345", entry_time=now - timedelta(hours=2),
            exit_time=now, duration_minutes=120, amount=Decimal("6.50"),
            status="已收费", billing_detail="测试",
        )

    def test_filter_by_status(self):
        response = self.client.get(reverse("record_list"), {"status": "已收费"})
        self.assertContains(response, '<span class="plate">川A12345</span>', html=False)
        response = self.client.get(reverse("record_list"), {"status": "在场"})
        self.assertNotContains(response, '<span class="plate">川A12345</span>', html=False)

    def test_pagination_keeps_filters(self):
        response = self.client.get(reverse("record_list"), {"status": "已收费", "plate": "川A"})
        self.assertContains(response, 'name="status"')
        self.assertContains(response, "川A")

    def test_detail_json(self):
        response = self.client.get(reverse("record_detail", args=[self.record.id]))
        self.assertEqual(response.json()["data"]["plate_no"], "川A12345")


class OverdueTests(BaseFlow):
    def test_scan_creates_anomaly(self):
        ParkingRecord.objects.create(
            plate_no="川A12345", entry_time=timezone.now() - timedelta(hours=30), status="在场"
        )
        self.login("admin", "admin123")
        response = self.client.post(reverse("anomaly_scan"), {})
        self.assertTrue(response.json()["status"])
        self.assertEqual(Anomaly.objects.filter(anomaly_type="超时未出场").count(), 1)
        # 幂等：再次扫描不重复写入
        self.client.post(reverse("anomaly_scan"), {})
        self.assertEqual(Anomaly.objects.filter(anomaly_type="超时未出场").count(), 1)