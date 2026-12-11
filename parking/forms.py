"""表单：服务端校验 + 字段级错误返回。"""
import re

from django import forms

from .models import BillingRule, MonthlyCard, ParkingLot, ParkingSpace, Vehicle, validate_plate

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, attrs=None, format="%Y-%m-%d"):
        attrs = {**(attrs or {}), "class": "form-control"}
        super().__init__(attrs=attrs, format=format)


class VehicleForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ["plate_no", "owner_name", "phone", "vehicle_type", "color", "status",
                  "photo", "remark"]
        widgets = {
            "plate_no": forms.TextInput(attrs={"class": "form-control text-uppercase",
                                               "placeholder": "如：川A12345", "maxlength": 8}),
            "owner_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "车主姓名"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "11 位手机号"}),
            "vehicle_type": forms.Select(attrs={"class": "form-select"}),
            "color": forms.TextInput(attrs={"class": "form-control", "placeholder": "选填"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
            "remark": forms.TextInput(attrs={"class": "form-control", "placeholder": "选填"}),
        }

    def clean_plate_no(self):
        plate = (self.cleaned_data.get("plate_no") or "").strip().upper()
        plate = validate_plate(plate)
        query = Vehicle.objects.filter(plate_no=plate)
        if self.instance.pk:
            query = query.exclude(pk=self.instance.pk)
        if query.exists():
            raise forms.ValidationError("该车牌已存在，请勿重复录入")
        return plate

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if phone and not PHONE_RE.match(phone):
            raise forms.ValidationError("手机号格式不正确（11 位，以 1 开头）")
        return phone

    def clean_owner_name(self):
        name = (self.cleaned_data.get("owner_name") or "").strip()
        if len(name) < 2:
            raise forms.ValidationError("车主姓名至少 2 个字符")
        return name


class MonthlyCardForm(forms.ModelForm):
    class Meta:
        model = MonthlyCard
        fields = ["vehicle", "start_date", "end_date", "amount", "status", "remark"]
        widgets = {
            "vehicle": forms.Select(attrs={"class": "form-select select2"}),
            "start_date": DateInput(),
            "end_date": DateInput(),
            "amount": forms.NumberInput(attrs={"class": "form-control", "step": "0.01",
                                               "min": "0"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "remark": forms.TextInput(attrs={"class": "form-control", "placeholder": "选填"}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_date")
        end = cleaned.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "到期日期不能早于生效日期")
        vehicle = cleaned.get("vehicle")
        if vehicle and start and end:
            overlap = MonthlyCard.objects.filter(
                vehicle=vehicle, status="有效", start_date__lte=end, end_date__gte=start
            )
            if self.instance.pk:
                overlap = overlap.exclude(pk=self.instance.pk)
            if overlap.exists():
                self.add_error("vehicle", "该车辆在所选时间段内已有有效月卡")
        return cleaned


class BillingRuleForm(forms.ModelForm):
    class Meta:
        model = BillingRule
        fields = ["name", "free_minutes", "unit_minutes", "first_hour_fee",
                  "extra_hour_fee", "daily_cap", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "free_minutes": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
            "unit_minutes": forms.NumberInput(attrs={"class": "form-control", "min": "1"}),
            "first_hour_fee": forms.NumberInput(attrs={"class": "form-control", "step": "0.01",
                                                       "min": "0"}),
            "extra_hour_fee": forms.NumberInput(attrs={"class": "form-control", "step": "0.01",
                                                        "min": "0"}),
            "daily_cap": forms.NumberInput(attrs={"class": "form-control", "step": "0.01",
                                                  "min": "0"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean(self):
        cleaned = super().clean()
        first = cleaned.get("first_hour_fee")
        cap = cleaned.get("daily_cap")
        if first is not None and cap is not None and cap < first:
            self.add_error("daily_cap", "单日封顶不能低于首小时单价")
        unit = cleaned.get("unit_minutes")
        if unit and unit > 60:
            self.add_error("unit_minutes", "计费单位不应大于 60 分钟")
        return cleaned


class ParkingLotForm(forms.ModelForm):
    class Meta:
        model = ParkingLot
        fields = ["name", "total_spaces", "address", "phone", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "total_spaces": forms.NumberInput(attrs={"class": "form-control", "min": "1"}),
            "address": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class ParkingSpaceForm(forms.ModelForm):
    class Meta:
        model = ParkingSpace
        fields = ["lot", "zone", "code", "status"]
        widgets = {
            "lot": forms.Select(attrs={"class": "form-select"}),
            "zone": forms.TextInput(attrs={"class": "form-control", "maxlength": 16}),
            "code": forms.TextInput(attrs={"class": "form-control", "maxlength": 16}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }