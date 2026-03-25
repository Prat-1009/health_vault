# Personal Health Vault

End-to-end app with Django backend and Streamlit frontend.

## Features
- Register and login with token-based auth
- Create, list, and delete personal health records
- Dashboard summary with total/average/category insights
- User-level data isolation (each user sees only own records)
- Medical report timeline with doctor assessments (date/time wise)
- Medicine tracker with plans and intake compliance logs (taken/missed)
- Insights dashboard with 7-day medicine adherence
- Search/filter on records, reports, medicine logs, and timeline
- CSV exports for records, reports, plans, logs, and timeline
- Role-aware signup (`patient`, `caregiver`, `doctor`)
- Optional report file upload (PDF/images)
- Daily reminder overview for active medicines
- Soft delete + audit logs for core data changes
- Backup/restore support with JSON export/import
- OTP-based password reset flow
- Encrypted backup export/import with password-based encryption
- Send daily pending medicine reminders to email (console backend in development)
- Robust OCR pipeline for report files with status tracking and OCR retry
- Multi-language OCR (`eng`, `hin`, `eng+hin`) with confidence score tracking

## Stack
- Backend: Django + Django REST Framework
- Frontend: Streamlit
- DB: SQLite (local development)

## Run Backend
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
python backend/manage.py makemigrations
python backend/manage.py migrate
python backend/manage.py runserver
```

Backend URL: `http://127.0.0.1:8000`

## Run Frontend
Open another terminal:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r frontend/requirements.txt
streamlit run frontend/app.py
```

Frontend URL: `http://localhost:8501`

## API Routes
- `GET /api/health/`
- `POST /api/auth/register/`
- `POST /api/auth/login/`
- `GET /api/auth/me/`
- `POST /api/auth/password-reset/request/`
- `POST /api/auth/password-reset/confirm/`
- `GET /api/records/`
- `POST /api/records/`
- `DELETE /api/records/<id>/`
- `GET /api/summary/`
- `GET /api/timeline/`
- `GET /api/insights/`
- `GET /api/reminders/today/`
- `POST /api/reminders/send-email/`
- `GET /api/backup/`
- `POST /api/backup/encrypted/`
- `POST /api/restore/`
- `POST /api/restore/encrypted/`
- `GET/POST /api/reports/`
- `POST /api/reports/<id>/run-ocr/`
- `GET/POST /api/medicine-plans/`
- `GET/POST /api/medicine-intake-logs/`

## OCR Setup (important)
- OCR uses `pytesseract` for images, `pypdf` for text-based PDFs, and `pypdfium2` to OCR scanned PDF pages.
- Install Tesseract OCR engine on your OS for image OCR:
  - Windows: install Tesseract and ensure `tesseract.exe` is available in `PATH`.
- Install required language packs in Tesseract for non-English OCR (example: Hindi `hin`).
- Scanned PDFs are rendered page-by-page (up to first 10 pages) and OCR is applied automatically when embedded text is missing.
- In the reports tab:
  - upload report file (image/pdf),
  - OCR runs automatically after save (default `eng`),
  - choose OCR language and use **Re-run OCR** if needed,
  - extracted text, status, confidence, and OCR errors are visible in UI.
