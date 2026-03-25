from django.contrib.auth.models import User
from rest_framework import serializers

from .models import HealthRecord, MedicalReport, MedicineIntakeLog, MedicinePlan, UserProfile


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "email", "role")

    def get_role(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.role if profile else "patient"


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    confirm_password = serializers.CharField(write_only=True, min_length=8)
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(choices=UserProfile.ROLE_CHOICES, required=False, default="patient")

    class Meta:
        model = User
        fields = ("id", "username", "email", "password", "confirm_password", "role")

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("Email is already in use.")
        return normalized

    def validate_username(self, value):
        username = value.strip()
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError("Username is already in use.")
        return username

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("confirm_password")
        role = validated_data.pop("role", "patient")
        user = User.objects.create_user(**validated_data)
        UserProfile.objects.update_or_create(user=user, defaults={"role": role})
        return user


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(required=True)
    password = serializers.CharField(required=True, write_only=True)


class HealthRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = HealthRecord
        fields = (
            "id",
            "category",
            "title",
            "value",
            "unit",
            "notes",
            "recorded_at",
            "created_at",
            "updated_at",
            "is_deleted",
        )
        read_only_fields = ("id", "created_at", "updated_at", "is_deleted")


class MedicalReportSerializer(serializers.ModelSerializer):
    report_file_url = serializers.SerializerMethodField()

    class Meta:
        model = MedicalReport
        fields = (
            "id",
            "report_title",
            "doctor_name",
            "doctor_assessment",
            "report_date",
            "report_file",
            "report_file_url",
            "ocr_status",
            "ocr_language",
            "ocr_confidence",
            "ocr_text",
            "ocr_error",
            "ocr_extracted_at",
            "created_at",
            "is_deleted",
        )
        read_only_fields = (
            "id",
            "created_at",
            "report_file_url",
            "is_deleted",
            "ocr_status",
        )

    def get_report_file_url(self, obj):
        request = self.context.get("request")
        if obj.report_file and request:
            return request.build_absolute_uri(obj.report_file.url)
        return obj.report_file.url if obj.report_file else ""


class MedicinePlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicinePlan
        fields = (
            "id",
            "medicine_name",
            "dosage",
            "schedule_note",
            "reminder_time",
            "is_active",
            "start_date",
            "end_date",
            "created_at",
            "is_deleted",
        )
        read_only_fields = ("id", "created_at", "is_deleted")


class MedicineIntakeLogSerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source="medicine_plan.medicine_name", read_only=True)

    class Meta:
        model = MedicineIntakeLog
        fields = (
            "id",
            "medicine_plan",
            "medicine_name",
            "status",
            "taken_at",
            "note",
            "created_at",
            "is_deleted",
        )
        read_only_fields = ("id", "created_at", "medicine_name", "is_deleted")

    def validate_medicine_plan(self, value):
        request = self.context.get("request")
        if request and value.user_id != request.user.id:
            raise serializers.ValidationError("Medicine plan does not belong to current user.")
        return value
