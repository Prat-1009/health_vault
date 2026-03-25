from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    HealthRecordViewSet,
    MedicalReportViewSet,
    MedicineIntakeLogViewSet,
    MedicinePlanViewSet,
    health_check,
    login_view,
    me,
    register,
    insights,
    backup_data,
    backup_data_encrypted,
    summary,
    timeline,
    reminders_today,
    reminders_send_email,
    restore_data,
    restore_data_encrypted,
    password_reset_request,
    password_reset_confirm,
)

router = DefaultRouter()
router.register("records", HealthRecordViewSet, basename="records")
router.register("reports", MedicalReportViewSet, basename="reports")
router.register("medicine-plans", MedicinePlanViewSet, basename="medicine-plans")
router.register("medicine-intake-logs", MedicineIntakeLogViewSet, basename="medicine-intake-logs")

urlpatterns = [
    path("health/", health_check),
    path("auth/register/", register),
    path("auth/login/", login_view),
    path("auth/me/", me),
    path("auth/password-reset/request/", password_reset_request),
    path("auth/password-reset/confirm/", password_reset_confirm),
    path("summary/", summary),
    path("timeline/", timeline),
    path("insights/", insights),
    path("reminders/today/", reminders_today),
    path("reminders/send-email/", reminders_send_email),
    path("backup/", backup_data),
    path("backup/encrypted/", backup_data_encrypted),
    path("restore/", restore_data),
    path("restore/encrypted/", restore_data_encrypted),
    path("", include(router.urls)),
]
