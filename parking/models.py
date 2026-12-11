"""智慧停车管理系统 数据模型。"""
import re
from datetime import date, datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

# 中国大陆车牌：省份简称 + 发牌机关字母 + 5 位序号（新能源 6 位），末位可为挂/学/警/港/澳
PLATE_REGEX = re.compile(
    r"^[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领]"
    r"[A-HJ-NP-Z]"
    r"[A-HJ-NP-Z0-9]{4,5}"
    r"[A-HJ-NP-Z0-9挂学警港澳]$"
)


def validate_plate(value):
    """校验中国车牌格式（普通 7 位 / 新能源 8 位）。"""
    plate = (value or "").strip().upper()
    if not plate:
        raise ValidationError("车牌号不能为空")
    if not PLATE_REGEX.match(plate):
        raise ValidationError("车牌号格式不正确，例如：川A12345、川AD12345")
    return plate


class Vehicle(models.Model):
    """车辆档案。"""

    TYPE_CHOICES = [
        ("小型车", "小型车"),
        ("中型车", "中型车"),
        ("大型车", "大型车"),
        ("新能源车", "新能源车"),
        ("摩托车", "摩托车"),
    ]
    STATUS_CHOICES = [("正常", "正常"), ("停用", "停用")]

    plate_no = models.CharField("车牌号", max_length=16, unique=True, db_index=True)
    owner_name = models.CharField("车主姓名", max_length=32)
    phone = models.CharField("手机号", max_length=20)
    vehicle_type = models.CharField("车型", max_length=16, choices=TYPE_CHOICES, default="小型车")
    color = models.CharField("车身颜色", max_length=16, blank=True, default="")
    photo = models.ImageField("车辆照片", upload_to="vehicle/%Y%m/", blank=True, null=True)
    status = models.CharField("状态", max_length=8, choices=STATUS_CHOICES, default="正常")
    remark = models.CharField("备注", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "sp_vehicle"
        verbose_name = "车辆档案"
        verbose_name_plural = "车辆档案"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.plate_no}({self.owner_name})"

    def save(self, *args, **kwargs):
        self.plate_no = (self.plate_no or "").strip().upper()
        super().save(*args, **kwargs)

    def has_valid_card(self, at=None):
        """指定时刻是否存在有效月卡。"""
        at = at or timezone.now()
        day = at.date() if isinstance(at, datetime) else at
        return self.cards.filter(
            status="有效", start_date__lte=day, end_date__gte=day
        ).exists()

    def latest_card(self):
        return self.cards.order_by("-end_date").first()


class MonthlyCard(models.Model):
    """月卡。"""

    STATUS_CHOICES = [
        ("有效", "有效"),
        ("停用", "停用"),
        ("作废", "作废"),
    ]

    vehicle = models.ForeignKey(
        Vehicle, verbose_name="车辆", on_delete=models.CASCADE, related_name="cards"
    )
    start_date = models.DateField("生效日期")
    end_date = models.DateField("到期日期")
    amount = models.DecimalField("金额(元)", max_digits=10, decimal_places=2, default=0)
    status = models.CharField("状态", max_length=8, choices=STATUS_CHOICES, default="有效")
    remark = models.CharField("备注", max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="经办人", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="cards_created",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "sp_monthly_card"
        verbose_name = "月卡"
        verbose_name_plural = "月卡"
        ordering = ["-end_date", "-id"]

    def __str__(self):
        return f"{self.vehicle.plate_no} {self.start_date}~{self.end_date}"

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": ["到期日期不能早于生效日期"]})

    @property
    def plate_no(self):
        return self.vehicle.plate_no

    @property
    def days_left(self):
        return (self.end_date - date.today()).days

    @property
    def is_expiring(self):
        """30 天内到期（扩展功能：到期提醒）。"""
        return self.status == "有效" and 0 <= self.days_left <= 30

    @property
    def is_valid_now(self):
        today = date.today()
        return self.status == "有效" and self.start_date <= today <= self.end_date


class BillingRule(models.Model):
    """计费规则。"""

    name = models.CharField("规则名称", max_length=64, default="默认计费规则")
    free_minutes = models.PositiveIntegerField("免费时长(分钟)", default=15)
    unit_minutes = models.PositiveIntegerField("计费单位(分钟)", default=15)
    first_hour_fee = models.DecimalField("首小时单价(元)", max_digits=8, decimal_places=2, default=5)
    extra_hour_fee = models.DecimalField("后续每小时单价(元)", max_digits=8, decimal_places=2, default=2)
    daily_cap = models.DecimalField("单日封顶(元)", max_digits=8, decimal_places=2, default=30)
    is_active = models.BooleanField("启用", default=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "sp_billing_rule"
        verbose_name = "计费规则"
        verbose_name_plural = "计费规则"
        ordering = ["-is_active", "-id"]

    def __str__(self):
        return f"{self.name}(免费{self.free_minutes}分钟)"

    def to_data(self):
        """转换为纯数据对象，供 utils.billing 使用。"""
        return {
            "free_minutes": self.free_minutes,
            "unit_minutes": self.unit_minutes,
            "first_hour_fee": str(self.first_hour_fee),
            "extra_hour_fee": str(self.extra_hour_fee),
            "daily_cap": str(self.daily_cap),
        }

    @classmethod
    def current(cls):
        rule = cls.objects.filter(is_active=True).order_by("-id").first()
        if rule:
            return rule
        default = settings.PARKING["DEFAULT_RULE"]
        return default


class ParkingLot(models.Model):
    """车场。"""

    name = models.CharField("车场名称", max_length=64)
    total_spaces = models.PositiveIntegerField("总车位", default=100)
    address = models.CharField("地址", max_length=200, blank=True, default="")
    phone = models.CharField("值班电话", max_length=32, blank=True, default="")
    is_active = models.BooleanField("启用", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "sp_parking_lot"
        verbose_name = "车场"
        verbose_name_plural = "车场"
        ordering = ["id"]

    def __str__(self):
        return self.name

    @classmethod
    def default(cls):
        lot = cls.objects.filter(is_active=True).order_by("id").first()
        if lot:
            return lot
        return cls.objects.create(name="校园中心停车场", total_spaces=80, address="校区东门")


class ParkingSpace(models.Model):
    """车位（扩展功能：车位级管理）。"""

    STATUS_CHOICES = [("空闲", "空闲"), ("占用", "占用"), ("维修", "维修")]

    lot = models.ForeignKey(ParkingLot, verbose_name="车场", on_delete=models.CASCADE,
                            related_name="spaces")
    code = models.CharField("车位编号", max_length=16)
    zone = models.CharField("区域", max_length=16, default="A")
    status = models.CharField("状态", max_length=8, choices=STATUS_CHOICES, default="空闲")
    plate_no = models.CharField("当前车牌", max_length=16, blank=True, default="")
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "sp_parking_space"
        verbose_name = "车位"
        verbose_name_plural = "车位"
        ordering = ["zone", "code"]
        unique_together = [("lot", "zone", "code")]

    def __str__(self):
        return f"{self.zone}{self.code}"


class ParkingRecord(models.Model):
    """停车记录。"""

    STATUS_CHOICES = [
        ("在场", "在场"),
        ("已收费", "已收费"),
        ("免费", "免费"),
        ("月卡", "月卡"),
        ("异常", "异常"),
        ("已作废", "已作废"),
    ]
    SOURCE_CHOICES = [("auto", "自动识别"), ("manual", "人工录入")]

    plate_no = models.CharField("车牌号", max_length=16, db_index=True)
    vehicle = models.ForeignKey(Vehicle, verbose_name="车辆", on_delete=models.SET_NULL,
                                null=True, blank=True, related_name="records")
    entry_time = models.DateTimeField("入场时间", db_index=True)
    exit_time = models.DateTimeField("出场时间", null=True, blank=True, db_index=True)
    duration_minutes = models.PositiveIntegerField("停车时长(分钟)", null=True, blank=True)
    amount = models.DecimalField("应收金额(元)", max_digits=10, decimal_places=2,
                                 null=True, blank=True)
    billing_detail = models.TextField("计费明细", blank=True, default="")
    status = models.CharField("状态", max_length=8, choices=STATUS_CHOICES,
                              default="在场", db_index=True)
    entry_image = models.CharField("入场抓拍图", max_length=200, blank=True, default="")
    exit_image = models.CharField("出场抓拍图", max_length=200, blank=True, default="")
    entry_confidence = models.FloatField("入场置信度", null=True, blank=True)
    exit_confidence = models.FloatField("出场置信度", null=True, blank=True)
    source = models.CharField("来源", max_length=8, choices=SOURCE_CHOICES, default="auto")
    entry_operator = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="入场操作员",
                                       on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="entry_records")
    exit_operator = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="出场操作员",
                                      on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name="exit_records")
    space = models.ForeignKey(ParkingSpace, verbose_name="车位", on_delete=models.SET_NULL,
                              null=True, blank=True, related_name="records")
    remark = models.CharField("备注", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "sp_parking_record"
        verbose_name = "停车记录"
        verbose_name_plural = "停车记录"
        ordering = ["-id"]
        indexes = [models.Index(fields=["plate_no", "status"])]

    def __str__(self):
        return f"{self.plate_no} {self.entry_time:%Y-%m-%d %H:%M}"

    @property
    def is_in_park(self):
        return self.status == "在场"

    @property
    def duration_text(self):
        minutes = self.duration_minutes
        if minutes is None:
            return "-"
        return f"{minutes // 60}小时{minutes % 60}分"

    @property
    def entry_image_url(self):
        return settings.MEDIA_URL + self.entry_image if self.entry_image else ""

    @property
    def exit_image_url(self):
        return settings.MEDIA_URL + self.exit_image if self.exit_image else ""

    def mark_void(self):
        self.status = "已作废"
        self.save(update_fields=["status", "updated_at"])


class Anomaly(models.Model):
    """异常台账。"""

    TYPE_CHOICES = [
        ("无入场记录", "无入场记录"),
        ("重复入场", "重复入场"),
        ("超时未出场", "超时未出场"),
        ("识别低置信", "识别低置信"),
        ("车位已满", "车位已满"),
    ]
    STATUS_CHOICES = [("待处理", "待处理"), ("已处理", "已处理")]

    record = models.ForeignKey(ParkingRecord, verbose_name="关联记录", on_delete=models.SET_NULL,
                               null=True, blank=True, related_name="anomalies")
    plate_no = models.CharField("车牌号", max_length=16, blank=True, default="", db_index=True)
    anomaly_type = models.CharField("异常类型", max_length=16, choices=TYPE_CHOICES)
    message = models.CharField("说明", max_length=255, blank=True, default="")
    status = models.CharField("处理状态", max_length=8, choices=STATUS_CHOICES,
                              default="待处理", db_index=True)
    handler = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="处理人",
                                on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="anomalies_handled")
    handled_at = models.DateTimeField("处理时间", null=True, blank=True)
    handle_note = models.CharField("处理备注", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "sp_anomaly"
        verbose_name = "异常"
        verbose_name_plural = "异常"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.plate_no} {self.anomaly_type}"


class OperationLog(models.Model):
    """操作日志。"""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="操作人",
                             on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="operation_logs")
    action = models.CharField("动作", max_length=32)
    target = models.CharField("对象", max_length=64, blank=True, default="")
    detail = models.CharField("明细", max_length=500, blank=True, default="")
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    created_at = models.DateTimeField("时间", auto_now_add=True, db_index=True)

    class Meta:
        db_table = "sp_operation_log"
        verbose_name = "操作日志"
        verbose_name_plural = "操作日志"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.action} {self.target}"


class Profile(models.Model):
    """用户扩展：角色。"""

    ROLE_CHOICES = [("admin", "管理员"), ("operator", "收费员")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, verbose_name="用户",
                                on_delete=models.CASCADE, related_name="profile")
    role = models.CharField("角色", max_length=16, choices=ROLE_CHOICES, default="operator")
    phone = models.CharField("联系电话", max_length=20, blank=True, default="")

    class Meta:
        db_table = "sp_profile"
        verbose_name = "用户信息"
        verbose_name_plural = "用户信息"

    def __str__(self):
        return f"{self.user.username}({self.get_role_display()})"

    @property
    def is_admin(self):
        return self.role == "admin"


def get_role(user):
    """返回用户角色：admin / operator。"""
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return "admin"
    profile = getattr(user, "profile", None)
    if profile:
        return profile.role
    return "operator"