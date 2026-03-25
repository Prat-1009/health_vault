from django.conf import settings
from django.db import models


class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ("patient", "Patient"),
        ("caregiver", "Caregiver"),
        ("doctor", "Doctor"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="patient")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"


class HealthRecord(SoftDeleteModel):
    CATEGORY_CHOICES = [
        ("vitals", "Vitals"),
        ("medication", "Medication"),
        ("lab", "Lab"),
        ("activity", "Activity"),
        ("sleep", "Sleep"),
        ("nutrition", "Nutrition"),
        ("other", "Other"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="health_records"
    )
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, default="other")
    title = models.CharField(max_length=120)
    value = models.FloatField()
    unit = models.CharField(max_length=30, blank=True)
    notes = models.TextField(blank=True)
    recorded_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-recorded_at", "-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.title} ({self.value} {self.unit})"


class MedicalReport(SoftDeleteModel):
    OCR_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("empty", "Empty"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="medical_reports"
    )
    report_title = models.CharField(max_length=160)
    doctor_name = models.CharField(max_length=120)
    doctor_assessment = models.TextField()
    report_date = models.DateTimeField()
    report_file = models.FileField(upload_to="medical_reports/", null=True, blank=True)
    ocr_status = models.CharField(max_length=16, choices=OCR_STATUS_CHOICES, default="pending")
    ocr_language = models.CharField(max_length=20, default="eng")
    ocr_confidence = models.FloatField(null=True, blank=True)
    ocr_text = models.TextField(blank=True)
    ocr_error = models.TextField(blank=True)
    ocr_extracted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-report_date", "-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.report_title}"


class MedicinePlan(SoftDeleteModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="medicine_plans"
    )
    medicine_name = models.CharField(max_length=120)
    dosage = models.CharField(max_length=80, blank=True)
    schedule_note = models.CharField(
        max_length=120, help_text="Examples: 8AM/8PM, after lunch, bedtime"
    )
    reminder_time = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["medicine_name"]

    def __str__(self):
        return f"{self.user.username} - {self.medicine_name}"


class MedicineIntakeLog(SoftDeleteModel):
    STATUS_CHOICES = [
        ("taken", "Taken"),
        ("missed", "Missed"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="medicine_intake_logs"
    )
    medicine_plan = models.ForeignKey(
        MedicinePlan, on_delete=models.CASCADE, related_name="intake_logs"
    )
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="taken")
    taken_at = models.DateTimeField()
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-taken_at", "-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.medicine_plan.medicine_name} - {self.status}"


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("restore", "Restore"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="audit_logs"
    )
    action = models.CharField(max_length=16, choices=ACTION_CHOICES)
    entity_type = models.CharField(max_length=64)
    entity_id = models.PositiveIntegerField()
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.action} {self.entity_type}#{self.entity_id}"


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="password_reset_otps"
    )
    otp_code = models.CharField(max_length=6)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} - OTP ({'used' if self.used else 'active'})"
