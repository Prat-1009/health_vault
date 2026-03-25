from datetime import datetime, timedelta
import base64
import json
import secrets
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models import Avg, Count
from django.db.models import Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from PIL import Image, ImageOps
import pypdfium2 as pdfium
from pypdf import PdfReader
import pytesseract

from .models import (
    AuditLog,
    HealthRecord,
    MedicalReport,
    MedicineIntakeLog,
    MedicinePlan,
    PasswordResetOTP,
    UserProfile,
)
from .serializers import (
    HealthRecordSerializer,
    LoginSerializer,
    MedicalReportSerializer,
    MedicineIntakeLogSerializer,
    MedicinePlanSerializer,
    RegisterSerializer,
    UserSerializer,
)


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(_request):
    return Response({"status": "ok"})


@api_view(["POST"])
@permission_classes([AllowAny])
def register(request):
    serializer = RegisterSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    user = serializer.save()
    UserProfile.objects.get_or_create(user=user, defaults={"role": request.data.get("role", "patient")})
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {
            "token": token.key,
            "user": UserSerializer(user).data,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    identifier = serializer.validated_data["identifier"].strip()
    password = serializer.validated_data["password"]

    user_obj = User.objects.filter(email__iexact=identifier).first()
    username = user_obj.username if user_obj else identifier
    user = authenticate(username=username, password=password)
    if not user:
        return Response(
            {"detail": "Invalid credentials."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": UserSerializer(user).data})


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_request(request):
    email = (request.data.get("email") or "").strip().lower()
    if not email:
        return Response({"email": "Email is required."}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return Response({"detail": "If this email exists, an OTP has been sent."}, status=status.HTTP_200_OK)

    otp = f"{secrets.randbelow(1000000):06d}"
    expires_at = timezone.now() + timedelta(minutes=10)
    PasswordResetOTP.objects.create(user=user, otp_code=otp, expires_at=expires_at, used=False)

    send_mail(
        subject="Health Vault Password Reset OTP",
        message=f"Your OTP is {otp}. It expires in 10 minutes.",
        from_email=None,
        recipient_list=[user.email],
        fail_silently=True,
    )
    return Response({"detail": "If this email exists, an OTP has been sent."}, status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_confirm(request):
    email = (request.data.get("email") or "").strip().lower()
    otp = (request.data.get("otp") or "").strip()
    new_password = request.data.get("new_password") or ""
    confirm_password = request.data.get("confirm_password") or ""

    if not email or not otp or not new_password or not confirm_password:
        return Response({"detail": "Email, OTP, and passwords are required."}, status=status.HTTP_400_BAD_REQUEST)
    if len(new_password) < 8:
        return Response({"new_password": "Password must be at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
    if new_password != confirm_password:
        return Response({"confirm_password": "Passwords do not match."}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return Response({"detail": "Invalid OTP or email."}, status=status.HTTP_400_BAD_REQUEST)

    otp_obj = PasswordResetOTP.objects.filter(
        user=user,
        otp_code=otp,
        used=False,
        expires_at__gt=timezone.now(),
    ).first()
    if not otp_obj:
        return Response({"detail": "Invalid OTP or expired OTP."}, status=status.HTTP_400_BAD_REQUEST)

    user.set_password(new_password)
    user.save(update_fields=["password"])
    otp_obj.used = True
    otp_obj.save(update_fields=["used"])
    _log_action(user, "update", "user_password", user.id, {})
    return Response({"detail": "Password reset successful."})


@api_view(["GET"])
def me(request):
    return Response(UserSerializer(request.user).data)


class HealthRecordViewSet(viewsets.ModelViewSet):
    serializer_class = HealthRecordSerializer

    def get_queryset(self):
        queryset = HealthRecord.objects.filter(user=self.request.user, is_deleted=False)
        category = self.request.query_params.get("category")
        search = self.request.query_params.get("search")
        if category:
            queryset = queryset.filter(category=category)
        if search:
            queryset = queryset.filter(title__icontains=search)
        return queryset

    def perform_create(self, serializer):
        obj = serializer.save(user=self.request.user)
        _log_action(self.request.user, "create", "health_record", obj.id, {"title": obj.title})

    def perform_update(self, serializer):
        obj = serializer.save()
        _log_action(self.request.user, "update", "health_record", obj.id, {"title": obj.title})

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["is_deleted", "deleted_at"])
        _log_action(self.request.user, "delete", "health_record", instance.id, {"title": instance.title})


class MedicalReportViewSet(viewsets.ModelViewSet):
    serializer_class = MedicalReportSerializer

    def get_queryset(self):
        queryset = MedicalReport.objects.filter(user=self.request.user, is_deleted=False)
        doctor = self.request.query_params.get("doctor")
        search = self.request.query_params.get("search")
        if doctor:
            queryset = queryset.filter(doctor_name__icontains=doctor)
        if search:
            queryset = queryset.filter(Q(report_title__icontains=search) | Q(ocr_text__icontains=search))
        return queryset

    def perform_create(self, serializer):
        obj = serializer.save(user=self.request.user)
        _run_ocr_for_report(obj, language=obj.ocr_language or settings.OCR_DEFAULT_LANGUAGE)
        _log_action(self.request.user, "create", "medical_report", obj.id, {"report_title": obj.report_title})

    def perform_update(self, serializer):
        obj = serializer.save()
        if "report_file" in serializer.validated_data:
            _run_ocr_for_report(obj, language=obj.ocr_language or settings.OCR_DEFAULT_LANGUAGE)
        _log_action(self.request.user, "update", "medical_report", obj.id, {"report_title": obj.report_title})

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["is_deleted", "deleted_at"])
        _log_action(self.request.user, "delete", "medical_report", instance.id, {"report_title": instance.report_title})

    @action(detail=True, methods=["post"], url_path="run-ocr")
    def run_ocr(self, request, pk=None):
        report = self.get_object()
        if report.user_id != request.user.id:
            return Response({"detail": "Not allowed."}, status=status.HTTP_403_FORBIDDEN)
        language = (request.data.get("language") or report.ocr_language or settings.OCR_DEFAULT_LANGUAGE).strip()
        if language not in settings.OCR_ALLOWED_LANGUAGES:
            return Response(
                {"language": f"Unsupported OCR language. Allowed: {', '.join(settings.OCR_ALLOWED_LANGUAGES)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        result = _run_ocr_for_report(report, language=language)
        _log_action(request.user, "update", "medical_report_ocr", report.id, {"status": report.ocr_status})
        return Response(result)


class MedicinePlanViewSet(viewsets.ModelViewSet):
    serializer_class = MedicinePlanSerializer

    def get_queryset(self):
        queryset = MedicinePlan.objects.filter(user=self.request.user, is_deleted=False)
        active = self.request.query_params.get("active")
        search = self.request.query_params.get("search")
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        if search:
            queryset = queryset.filter(medicine_name__icontains=search)
        return queryset

    def perform_create(self, serializer):
        obj = serializer.save(user=self.request.user)
        _log_action(self.request.user, "create", "medicine_plan", obj.id, {"medicine_name": obj.medicine_name})

    def perform_update(self, serializer):
        obj = serializer.save()
        _log_action(self.request.user, "update", "medicine_plan", obj.id, {"medicine_name": obj.medicine_name})

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["is_deleted", "deleted_at"])
        _log_action(self.request.user, "delete", "medicine_plan", instance.id, {"medicine_name": instance.medicine_name})


class MedicineIntakeLogViewSet(viewsets.ModelViewSet):
    serializer_class = MedicineIntakeLogSerializer

    def get_queryset(self):
        queryset = MedicineIntakeLog.objects.filter(
            user=self.request.user, is_deleted=False
        ).select_related("medicine_plan")
        status_value = self.request.query_params.get("status")
        if status_value in {"taken", "missed"}:
            queryset = queryset.filter(status=status_value)
        return queryset

    def perform_create(self, serializer):
        obj = serializer.save(user=self.request.user)
        _log_action(
            self.request.user,
            "create",
            "medicine_intake_log",
            obj.id,
            {"medicine": obj.medicine_plan.medicine_name, "status": obj.status},
        )

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["is_deleted", "deleted_at"])
        _log_action(
            self.request.user,
            "delete",
            "medicine_intake_log",
            instance.id,
            {"medicine": instance.medicine_plan.medicine_name},
        )


@api_view(["GET"])
def summary(request):
    queryset = HealthRecord.objects.filter(user=request.user, is_deleted=False)
    return Response(
        {
            "total_records": queryset.count(),
            "average_value": queryset.aggregate(avg=Avg("value"))["avg"],
            "by_category": list(
                queryset.values("category").annotate(total=Count("id")).order_by("category")
            ),
            "latest_records": HealthRecordSerializer(queryset[:5], many=True).data,
        }
    )


@api_view(["GET"])
def timeline(request):
    records = HealthRecord.objects.filter(user=request.user, is_deleted=False)
    reports = MedicalReport.objects.filter(user=request.user, is_deleted=False)
    intake_logs = MedicineIntakeLog.objects.filter(
        user=request.user, is_deleted=False
    ).select_related("medicine_plan")

    events = []
    for rec in records:
        events.append(
            {
                "type": "health_record",
                "at": rec.recorded_at,
                "title": rec.title,
                "details": f"{rec.value} {rec.unit}".strip(),
                "extra": {"category": rec.category, "notes": rec.notes},
            }
        )

    for rep in reports:
        events.append(
            {
                "type": "medical_report",
                "at": rep.report_date,
                "title": rep.report_title,
                "details": f"Doctor: {rep.doctor_name}",
                "extra": {"doctor_assessment": rep.doctor_assessment},
            }
        )

    for log in intake_logs:
        events.append(
            {
                "type": "medicine_intake",
                "at": log.taken_at,
                "title": log.medicine_plan.medicine_name,
                "details": f"Status: {log.status}",
                "extra": {
                    "dosage": log.medicine_plan.dosage,
                    "note": log.note,
                },
            }
        )

    events.sort(key=lambda item: item["at"], reverse=True)

    event_type = request.query_params.get("type")
    from_date = request.query_params.get("from")
    to_date = request.query_params.get("to")

    if event_type in {"health_record", "medical_report", "medicine_intake"}:
        events = [item for item in events if item["type"] == event_type]

    def _parse_date(value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    from_dt = _parse_date(from_date) if from_date else None
    to_dt = _parse_date(to_date) if to_date else None

    if from_dt:
        events = [item for item in events if item["at"] >= from_dt]
    if to_dt:
        events = [item for item in events if item["at"] <= to_dt]

    return Response(events)


@api_view(["GET"])
def insights(request):
    now = timezone.now()
    seven_days_ago = now - timedelta(days=7)

    intake_last_7 = MedicineIntakeLog.objects.filter(
        user=request.user, is_deleted=False, taken_at__gte=seven_days_ago
    )
    taken_count = intake_last_7.filter(status="taken").count()
    missed_count = intake_last_7.filter(status="missed").count()
    total = taken_count + missed_count
    adherence_rate = round((taken_count / total) * 100, 2) if total else None

    reports_count = MedicalReport.objects.filter(user=request.user, is_deleted=False).count()
    latest_report = MedicalReport.objects.filter(
        user=request.user, is_deleted=False
    ).order_by("-report_date").first()
    active_meds = MedicinePlan.objects.filter(user=request.user, is_active=True, is_deleted=False).count()
    total_records = HealthRecord.objects.filter(user=request.user, is_deleted=False).count()

    return Response(
        {
            "adherence_rate_7d": adherence_rate,
            "taken_count_7d": taken_count,
            "missed_count_7d": missed_count,
            "reports_count": reports_count,
            "active_medicines": active_meds,
            "health_records_count": total_records,
            "latest_doctor_assessment": (
                latest_report.doctor_assessment if latest_report else ""
            ),
        }
    )


@api_view(["GET"])
def reminders_today(request):
    today = timezone.localdate()
    already_taken_ids = set(
        MedicineIntakeLog.objects.filter(
            user=request.user,
            is_deleted=False,
            status="taken",
            taken_at__date=today,
        ).values_list("medicine_plan_id", flat=True)
    )

    plans = MedicinePlan.objects.filter(
        user=request.user, is_active=True, is_deleted=False, reminder_time__isnull=False
    )
    due = [
        {
            "medicine_plan_id": p.id,
            "medicine_name": p.medicine_name,
            "dosage": p.dosage,
            "schedule_note": p.schedule_note,
            "reminder_time": p.reminder_time,
            "taken_today": p.id in already_taken_ids,
        }
        for p in plans
    ]
    return Response(due)


@api_view(["POST"])
def reminders_send_email(request):
    reminders = reminders_today(request).data
    pending = [item for item in reminders if not item["taken_today"]]
    if not pending:
        return Response({"detail": "No pending reminders for today."})

    lines = ["Pending medicine reminders:"]
    for item in pending:
        lines.append(
            f"- {item['medicine_name']} ({item.get('dosage', '')}) at {item.get('reminder_time', '')}"
        )
    message = "\n".join(lines)
    send_mail(
        subject="Health Vault Medicine Reminders",
        message=message,
        from_email=None,
        recipient_list=[request.user.email] if request.user.email else [],
        fail_silently=True,
    )
    return Response({"detail": "Reminder email sent (console backend in dev)."})


@api_view(["GET"])
def backup_data(request):
    return Response(
        {
            "records": HealthRecordSerializer(
                HealthRecord.objects.filter(user=request.user, is_deleted=False), many=True
            ).data,
            "reports": MedicalReportSerializer(
                MedicalReport.objects.filter(user=request.user, is_deleted=False),
                many=True,
                context={"request": request},
            ).data,
            "medicine_plans": MedicinePlanSerializer(
                MedicinePlan.objects.filter(user=request.user, is_deleted=False), many=True
            ).data,
            "medicine_intake_logs": MedicineIntakeLogSerializer(
                MedicineIntakeLog.objects.filter(user=request.user, is_deleted=False), many=True
            ).data,
        }
    )


@api_view(["POST"])
def backup_data_encrypted(request):
    password = request.data.get("password") or ""
    if len(password) < 8:
        return Response({"password": "Password must be at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)

    raw_backup = backup_data(request).data
    plaintext = json.dumps(raw_backup, default=str).encode("utf-8")
    salt = secrets.token_bytes(16)
    key = _derive_fernet_key(password, salt)
    token = Fernet(key).encrypt(plaintext)

    return Response(
        {
            "salt_b64": base64.urlsafe_b64encode(salt).decode("utf-8"),
            "encrypted_backup_b64": base64.urlsafe_b64encode(token).decode("utf-8"),
        }
    )


@api_view(["POST"])
def restore_data(request):
    payload = request.data if isinstance(request.data, dict) else {}
    return _restore_from_payload(request.user, payload)


@api_view(["POST"])
def restore_data_encrypted(request):
    password = request.data.get("password") or ""
    salt_b64 = request.data.get("salt_b64") or ""
    encrypted_backup_b64 = request.data.get("encrypted_backup_b64") or ""
    if not password or not salt_b64 or not encrypted_backup_b64:
        return Response({"detail": "password, salt_b64 and encrypted_backup_b64 are required."}, status=400)

    try:
        salt = base64.urlsafe_b64decode(salt_b64.encode("utf-8"))
        token = base64.urlsafe_b64decode(encrypted_backup_b64.encode("utf-8"))
        key = _derive_fernet_key(password, salt)
        plaintext = Fernet(key).decrypt(token)
        payload = json.loads(plaintext.decode("utf-8"))
    except Exception:
        return Response({"detail": "Invalid password or encrypted backup payload."}, status=400)

    return _restore_from_payload(request.user, payload)


def _restore_from_payload(user, payload):
    payload = payload if isinstance(payload, dict) else {}

    records = payload.get("records", [])
    reports = payload.get("reports", [])
    plans = payload.get("medicine_plans", [])
    logs = payload.get("medicine_intake_logs", [])

    plan_id_map = {}

    for item in records:
        item.pop("id", None)
        item.pop("created_at", None)
        item.pop("updated_at", None)
        item.pop("is_deleted", None)
        serializer = HealthRecordSerializer(data=item)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save(user=user)
        _log_action(user, "restore", "health_record", obj.id, {})

    for item in plans:
        old_id = item.pop("id", None)
        item.pop("created_at", None)
        item.pop("is_deleted", None)
        serializer = MedicinePlanSerializer(data=item)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save(user=user)
        if old_id:
            plan_id_map[old_id] = obj.id
        _log_action(user, "restore", "medicine_plan", obj.id, {})

    for item in logs:
        item.pop("id", None)
        item.pop("created_at", None)
        item.pop("is_deleted", None)
        old_plan = item.get("medicine_plan")
        if old_plan in plan_id_map:
            item["medicine_plan"] = plan_id_map[old_plan]
        serializer = MedicineIntakeLogSerializer(data=item)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save(user=user)
        _log_action(user, "restore", "medicine_intake_log", obj.id, {})

    for item in reports:
        item.pop("id", None)
        item.pop("created_at", None)
        item.pop("is_deleted", None)
        item.pop("report_file_url", None)
        serializer = MedicalReportSerializer(data=item)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save(user=user)
        _log_action(user, "restore", "medical_report", obj.id, {})

    return Response({"detail": "Backup restored successfully."}, status=status.HTTP_201_CREATED)


def _log_action(user, action, entity_type, entity_id, payload):
    AuditLog.objects.create(
        user=user,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload or {},
    )


def _derive_fernet_key(password, salt):
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=390000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))
    return key


def _run_ocr_for_report(report, language):
    report.ocr_status = "processing"
    report.ocr_error = ""
    report.ocr_language = language
    report.save(update_fields=["ocr_status", "ocr_error", "ocr_language"])

    if not report.report_file:
        report.ocr_status = "failed"
        report.ocr_error = "No report file attached."
        report.ocr_extracted_at = timezone.now()
        report.save(update_fields=["ocr_status", "ocr_error", "ocr_extracted_at"])
        return {"status": report.ocr_status, "detail": report.ocr_error}

    try:
        text, confidence = _extract_text_from_file(report.report_file.path, language=language)
        cleaned = (text or "").strip()
        if cleaned:
            report.ocr_status = "completed"
            report.ocr_text = cleaned
            report.ocr_confidence = confidence
            report.ocr_error = ""
        else:
            report.ocr_status = "empty"
            report.ocr_text = ""
            report.ocr_confidence = confidence
            report.ocr_error = "OCR ran but no readable text was found."
    except Exception as exc:
        report.ocr_status = "failed"
        report.ocr_confidence = None
        report.ocr_error = f"OCR failed: {exc}"
    report.ocr_extracted_at = timezone.now()
    report.save(
        update_fields=[
            "ocr_status",
            "ocr_text",
            "ocr_confidence",
            "ocr_error",
            "ocr_extracted_at",
            "ocr_language",
        ]
    )
    return {
        "status": report.ocr_status,
        "ocr_extracted_at": report.ocr_extracted_at,
        "ocr_language": report.ocr_language,
        "ocr_confidence": report.ocr_confidence,
        "ocr_error": report.ocr_error,
    }


def _extract_text_from_file(file_path, language):
    lower = file_path.lower()
    if lower.endswith(".pdf"):
        return _extract_text_from_pdf(file_path, language=language)
    return _extract_text_from_image(file_path, language=language)


def _extract_text_from_pdf(file_path, language):
    reader = PdfReader(file_path)
    parts = []
    for page in reader.pages:
        page_text = (page.extract_text() or "").strip()
        if page_text:
            parts.append(page_text)
    if parts:
        return "\n\n".join(parts), None

    # Fallback for scanned PDFs: render pages to images and OCR.
    return _extract_text_from_scanned_pdf(file_path, language=language)


def _extract_text_from_scanned_pdf(file_path, language):
    pdf = pdfium.PdfDocument(file_path)
    page_count = len(pdf)
    max_pages = min(page_count, 10)
    all_text = []
    conf_values = []

    for idx in range(max_pages):
        page = pdf[idx]
        bitmap = page.render(scale=2.0)
        pil_image = bitmap.to_pil()
        text, confidence = _extract_text_from_pil_image(pil_image, language=language)
        cleaned = (text or "").strip()
        if cleaned:
            all_text.append(cleaned)
        if confidence is not None:
            conf_values.append(confidence)

    joined_text = "\n\n".join(all_text).strip()
    avg_conf = round(sum(conf_values) / len(conf_values), 2) if conf_values else None
    return joined_text, avg_conf


def _extract_text_from_image(file_path, language):
    with Image.open(file_path) as image:
        return _extract_text_from_pil_image(image, language=language)


def _extract_text_from_pil_image(image, language):
    gray = ImageOps.grayscale(image)
    bw = gray.point(lambda x: 0 if x < 180 else 255, "1")
    primary_text, primary_conf = _ocr_image_with_confidence(gray, language=language)
    fallback_text, fallback_conf = _ocr_image_with_confidence(bw, language=language)

    primary = (primary_text or "").strip()
    fallback = (fallback_text or "").strip()
    if len(primary) >= len(fallback):
        return primary, primary_conf
    return fallback, fallback_conf


def _ocr_image_with_confidence(image, language):
    data = pytesseract.image_to_data(image, lang=language, output_type=pytesseract.Output.DICT)
    words = []
    conf_values = []
    for word, conf in zip(data.get("text", []), data.get("conf", [])):
        value = (word or "").strip()
        if not value:
            continue
        words.append(value)
        try:
            conf_num = float(conf)
            if conf_num >= 0:
                conf_values.append(conf_num)
        except (TypeError, ValueError):
            continue
    text = " ".join(words)
    confidence = round(sum(conf_values) / len(conf_values), 2) if conf_values else None
    return text, confidence
