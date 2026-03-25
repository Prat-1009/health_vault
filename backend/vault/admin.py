from django.contrib import admin

from .models import (
    AuditLog,
    HealthRecord,
    MedicalReport,
    MedicineIntakeLog,
    MedicinePlan,
    PasswordResetOTP,
    UserProfile,
)


@admin.register(HealthRecord)
class HealthRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "category", "title", "value", "unit", "recorded_at")
    search_fields = ("user__username", "title", "category")
    list_filter = ("category", "recorded_at")


@admin.register(MedicalReport)
class MedicalReportAdmin(admin.ModelAdmin):
    list_display = ("user", "report_title", "doctor_name", "report_date")
    search_fields = ("user__username", "report_title", "doctor_name")
    list_filter = ("report_date",)


@admin.register(MedicinePlan)
class MedicinePlanAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "medicine_name",
        "dosage",
        "schedule_note",
        "reminder_time",
        "is_active",
        "start_date",
        "end_date",
    )
    search_fields = ("user__username", "medicine_name", "dosage")
    list_filter = ("is_active", "start_date")


@admin.register(MedicineIntakeLog)
class MedicineIntakeLogAdmin(admin.ModelAdmin):
    list_display = ("user", "medicine_plan", "status", "taken_at")
    search_fields = ("user__username", "medicine_plan__medicine_name", "note")
    list_filter = ("status", "taken_at")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("user", "action", "entity_type", "entity_id", "created_at")
    list_filter = ("action", "entity_type", "created_at")
    search_fields = ("user__username", "entity_type")


@admin.register(PasswordResetOTP)
class PasswordResetOTPAdmin(admin.ModelAdmin):
    list_display = ("user", "otp_code", "expires_at", "used", "created_at")
    list_filter = ("used", "expires_at")
    search_fields = ("user__username", "user__email")
