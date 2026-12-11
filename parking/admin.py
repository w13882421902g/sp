from django.contrib import admin

from .models import (
    Anomaly,
    BillingRule,
    MonthlyCard,
    OperationLog,
    ParkingLot,
    ParkingRecord,
    ParkingSpace,
    Profile,
    Vehicle,
)


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("plate_no", "owner_name", "phone", "vehicle_type", "status", "created_at")
    search_fields = ("plate_no", "owner_name", "phone")
    list_filter = ("vehicle_type", "status")


@admin.register(MonthlyCard)
class MonthlyCardAdmin(admin.ModelAdmin):
    list_display = ("vehicle", "start_date", "end_date", "amount", "status")
    list_filter = ("status",)
    search_fields = ("vehicle__plate_no",)


@admin.register(ParkingRecord)
class ParkingRecordAdmin(admin.ModelAdmin):
    list_display = ("plate_no", "entry_time", "exit_time", "duration_minutes", "amount", "status")
    list_filter = ("status", "source")
    search_fields = ("plate_no",)
    date_hierarchy = "entry_time"


@admin.register(Anomaly)
class AnomalyAdmin(admin.ModelAdmin):
    list_display = ("plate_no", "anomaly_type", "status", "handler", "created_at")
    list_filter = ("anomaly_type", "status")
    search_fields = ("plate_no", "message")


@admin.register(BillingRule)
class BillingRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "free_minutes", "unit_minutes", "first_hour_fee",
                    "extra_hour_fee", "daily_cap", "is_active")


@admin.register(ParkingLot)
class ParkingLotAdmin(admin.ModelAdmin):
    list_display = ("name", "total_spaces", "address", "is_active")


@admin.register(ParkingSpace)
class ParkingSpaceAdmin(admin.ModelAdmin):
    list_display = ("lot", "zone", "code", "status", "plate_no")
    list_filter = ("status", "zone")


@admin.register(OperationLog)
class OperationLogAdmin(admin.ModelAdmin):
    list_display = ("user", "action", "target", "created_at")
    list_filter = ("action",)
    search_fields = ("target", "detail")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "phone")
    list_filter = ("role",)