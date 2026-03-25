import datetime as dt
import json
import os

import pandas as pd
import requests
import streamlit as st

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api")

st.set_page_config(page_title="Personal Health Vault", page_icon=":stethoscope:", layout="wide")
st.title("Personal Health Vault")
st.caption("Track your personal health records in one private place.")


def auth_headers():
    token = st.session_state.get("token")
    if not token:
        return {}
    return {"Authorization": f"Token {token}"}


def api_get(path):
    return requests.get(f"{API_BASE_URL}{path}", headers=auth_headers(), timeout=15)


def api_post(path, payload):
    return requests.post(f"{API_BASE_URL}{path}", json=payload, headers=auth_headers(), timeout=15)


def api_delete(path):
    return requests.delete(f"{API_BASE_URL}{path}", headers=auth_headers(), timeout=15)


def api_post_multipart(path, data, files):
    return requests.post(f"{API_BASE_URL}{path}", data=data, files=files, headers=auth_headers(), timeout=30)


def to_csv_download(df, filename, label):
    st.download_button(
        label=label,
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
    )


def format_api_error(response):
    try:
        data = response.json()
    except ValueError:
        return response.text

    if isinstance(data, dict):
        messages = []
        for field, value in data.items():
            if isinstance(value, list):
                messages.append(f"{field}: {', '.join(str(v) for v in value)}")
            else:
                messages.append(f"{field}: {value}")
        return " | ".join(messages)

    return str(data)


if "token" not in st.session_state:
    st.session_state["token"] = None
if "user" not in st.session_state:
    st.session_state["user"] = None

if not st.session_state["token"]:
    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        with st.form("login"):
            identifier = st.text_input("Username or Email")
            password = st.text_input("Password", type="password")
            submit = st.form_submit_button("Login")
        if submit:
            if not identifier.strip() or not password:
                st.error("Username/email and password are required.")
            else:
                resp = requests.post(
                    f"{API_BASE_URL}/auth/login/",
                    json={"identifier": identifier, "password": password},
                    timeout=15,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    st.session_state["token"] = data["token"]
                    st.session_state["user"] = data["user"]
                    st.success("Logged in.")
                    st.rerun()
                else:
                    st.error(format_api_error(resp))
        with st.expander("Forgot password? Reset with OTP"):
            reset_email = st.text_input("Account email", key="reset_email")
            if st.button("Send OTP", key="send_otp"):
                otp_resp = api_post("/auth/password-reset/request/", {"email": reset_email})
                if otp_resp.status_code == 200:
                    st.success("If email exists, OTP has been sent (check backend console logs in dev).")
                else:
                    st.error(format_api_error(otp_resp))
            reset_otp = st.text_input("OTP code", key="reset_otp")
            new_password = st.text_input("New password", type="password", key="reset_new_password")
            confirm_new_password = st.text_input(
                "Confirm new password", type="password", key="reset_confirm_new_password"
            )
            if st.button("Reset password", key="reset_password_btn"):
                confirm_resp = api_post(
                    "/auth/password-reset/confirm/",
                    {
                        "email": reset_email,
                        "otp": reset_otp,
                        "new_password": new_password,
                        "confirm_password": confirm_new_password,
                    },
                )
                if confirm_resp.status_code == 200:
                    st.success("Password reset successful. You can now login.")
                else:
                    st.error(format_api_error(confirm_resp))

    with tab_register:
        with st.form("register"):
            username = st.text_input("Username")
            email = st.text_input("Email address")
            role = st.selectbox("Role", ["patient", "caregiver", "doctor"])
            password = st.text_input("Password", type="password")
            confirm_password = st.text_input("Confirm password", type="password")
            submit = st.form_submit_button("Create account")
        if submit:
            if not username.strip() or not email.strip():
                st.error("Username and email are required.")
            elif len(password) < 8:
                st.error("Password must be at least 8 characters.")
            elif password != confirm_password:
                st.error("Passwords do not match.")
            else:
                resp = requests.post(
                    f"{API_BASE_URL}/auth/register/",
                    json={
                        "username": username,
                        "email": email,
                        "role": role,
                        "password": password,
                        "confirm_password": confirm_password,
                    },
                    timeout=15,
                )
                if resp.status_code == 201:
                    data = resp.json()
                    st.session_state["token"] = data["token"]
                    st.session_state["user"] = data["user"]
                    st.success("Account created.")
                    st.rerun()
                else:
                    st.error(format_api_error(resp))
else:
    with st.sidebar:
        st.write(f"Logged in as **{st.session_state['user']['username']}**")
        st.caption(f"Role: {st.session_state['user'].get('role', 'patient')}")
        st.caption(f"API: {API_BASE_URL}")
        reminders_resp = api_get("/reminders/today/")
        if reminders_resp.status_code == 200:
            reminders = reminders_resp.json()
            pending = [item for item in reminders if not item.get("taken_today")]
            if pending:
                st.warning(f"Pending medicine reminders today: {len(pending)}")
                for item in pending[:5]:
                    st.caption(f"- {item['medicine_name']} at {item.get('reminder_time', '')}")
            else:
                st.success("All reminder medicines marked taken today.")
        if st.button("Logout"):
            st.session_state["token"] = None
            st.session_state["user"] = None
            st.rerun()
        if st.button("Send today's reminders to email"):
            email_resp = api_post("/reminders/send-email/", {})
            if email_resp.status_code == 200:
                st.success("Reminder email triggered (console backend in development).")
            else:
                st.error(format_api_error(email_resp))

    tab_records, tab_reports, tab_medicine, tab_timeline, tab_insights, tab_export = st.tabs(
        ["Health Records", "Medical Reports", "Medicine Tracker", "Timeline", "Insights", "Export Data"]
    )

    with tab_records:
        st.subheader("Add Health Record")
        with st.form("add-record", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            with c1:
                category = st.selectbox(
                    "Category", ["vitals", "medication", "lab", "activity", "sleep", "nutrition", "other"]
                )
                title = st.text_input("Title")
            with c2:
                value = st.number_input("Value", value=0.0)
                unit = st.text_input("Unit")
            with c3:
                rec_date = st.date_input("Date", value=dt.date.today(), key="record_date")
                rec_time = st.time_input("Time", value=dt.datetime.now().time(), key="record_time")
            notes = st.text_area("Notes")
            submit_record = st.form_submit_button("Save")

        if submit_record:
            recorded_at = dt.datetime.combine(rec_date, rec_time).isoformat()
            resp = api_post(
                "/records/",
                {
                    "category": category,
                    "title": title,
                    "value": value,
                    "unit": unit,
                    "notes": notes,
                    "recorded_at": recorded_at,
                },
            )
            if resp.status_code == 201:
                st.success("Record saved.")
            else:
                st.error(format_api_error(resp))

        summary_resp = api_get("/summary/")
        record_search = st.text_input("Search records by title", key="record_search")
        category_filter = st.selectbox(
            "Filter by category",
            ["", "vitals", "medication", "lab", "activity", "sleep", "nutrition", "other"],
            format_func=lambda x: "All categories" if x == "" else x,
        )
        query = []
        if record_search:
            query.append(f"search={record_search}")
        if category_filter:
            query.append(f"category={category_filter}")
        records_path = "/records/" if not query else f"/records/?{'&'.join(query)}"
        records_resp = api_get(records_path)
        if summary_resp.status_code != 200 or records_resp.status_code != 200:
            st.error("Could not load records.")
        else:
            summary = summary_resp.json()
            records = records_resp.json()

            m1, m2 = st.columns(2)
            m1.metric("Total Records", summary.get("total_records", 0))
            avg = summary.get("average_value")
            m2.metric("Average Value", f"{avg:.2f}" if isinstance(avg, (int, float)) else "N/A")

            by_category = summary.get("by_category", [])
            if by_category:
                chart_df = pd.DataFrame(by_category).set_index("category")
                st.bar_chart(chart_df)

            if records:
                df = pd.DataFrame(records)
                st.dataframe(df, use_container_width=True)
                record_id = st.selectbox("Record ID to delete", df["id"].tolist())
                if st.button("Delete record"):
                    del_resp = api_delete(f"/records/{record_id}/")
                    if del_resp.status_code == 204:
                        st.success("Record deleted.")
                        st.rerun()
                    else:
                        st.error(format_api_error(del_resp))
            else:
                st.info("No records available.")

    with tab_reports:
        st.subheader("Add Medical Report and Doctor Assessment")
        with st.form("add-report", clear_on_submit=True):
            report_title = st.text_input("Report title (e.g. CBC, X-Ray)")
            doctor_name = st.text_input("Doctor name")
            doctor_assessment = st.text_area("Doctor assessment")
            report_file = st.file_uploader("Optional report file (PDF/image)", type=["pdf", "png", "jpg", "jpeg"])
            rep_date = st.date_input("Report date", value=dt.date.today(), key="report_date")
            rep_time = st.time_input("Report time", value=dt.datetime.now().time(), key="report_time")
            submit_report = st.form_submit_button("Save report")

        if submit_report:
            report_datetime = dt.datetime.combine(rep_date, rep_time).isoformat()
            payload = {
                "report_title": report_title,
                "doctor_name": doctor_name,
                "doctor_assessment": doctor_assessment,
                "report_date": report_datetime,
            }
            if report_file:
                file_tuple = (report_file.name, report_file.getvalue(), report_file.type)
                resp = api_post_multipart("/reports/", payload, {"report_file": file_tuple})
            else:
                resp = api_post("/reports/", payload)
            if resp.status_code == 201:
                st.success("Medical report saved.")
            else:
                st.error(format_api_error(resp))

        reports_resp = api_get("/reports/")
        report_search = st.text_input("Search reports by title", key="report_search")
        doctor_filter = st.text_input("Filter by doctor name", key="doctor_filter")
        report_query = []
        if report_search:
            report_query.append(f"search={report_search}")
        if doctor_filter:
            report_query.append(f"doctor={doctor_filter}")
        reports_path = "/reports/" if not report_query else f"/reports/?{'&'.join(report_query)}"
        reports_resp = api_get(reports_path)
        if reports_resp.status_code == 200:
            reports = reports_resp.json()
            if reports:
                report_df = pd.DataFrame(reports)
                st.dataframe(report_df, use_container_width=True)
                to_csv_download(report_df, "medical_reports.csv", "Download reports CSV")

                st.subheader("OCR Controls")
                report_options = {
                    f"{row['report_title']} (#{row['id']}) - {row.get('ocr_status', 'pending')}": row["id"]
                    for row in reports
                }
                selected_report = st.selectbox("Select report for OCR", list(report_options.keys()))
                ocr_language = st.selectbox("OCR language", ["eng", "hin", "eng+hin"], key="ocr_lang_selector")
                if st.button("Re-run OCR"):
                    run_ocr_resp = api_post(
                        f"/reports/{report_options[selected_report]}/run-ocr/",
                        {"language": ocr_language},
                    )
                    if run_ocr_resp.status_code == 200:
                        st.success("OCR re-run completed.")
                        st.rerun()
                    else:
                        st.error(format_api_error(run_ocr_resp))

                st.subheader("OCR Extracted Text")
                selected_report_row = next(
                    item for item in reports if item["id"] == report_options[selected_report]
                )
                st.caption(
                    f"OCR status: {selected_report_row.get('ocr_status', 'unknown')} | "
                    f"Lang: {selected_report_row.get('ocr_language', 'eng')} | "
                    f"Confidence: {selected_report_row.get('ocr_confidence', 'N/A')} | "
                    f"Extracted at: {selected_report_row.get('ocr_extracted_at', '')}"
                )
                if selected_report_row.get("ocr_error"):
                    st.warning(selected_report_row["ocr_error"])
                extracted_text = selected_report_row.get("ocr_text", "")
                st.text_area("Extracted text", value=extracted_text, height=220, disabled=True)
            else:
                st.info("No medical reports yet.")
        else:
            st.error("Could not load reports.")

    with tab_medicine:
        st.subheader("Medicine Plan")
        with st.form("add-medicine-plan", clear_on_submit=True):
            med_name = st.text_input("Medicine name (e.g. Dolo 250)")
            dosage = st.text_input("Dosage (e.g. 1 tablet)")
            schedule_note = st.text_input("Schedule (e.g. 8AM and 8PM)")
            start_date = st.date_input("Start date", value=dt.date.today(), key="med_start")
            end_date = st.date_input("End date", value=dt.date.today(), key="med_end")
            reminder_time = st.time_input("Daily reminder time", value=dt.time(8, 0), key="med_reminder")
            submit_plan = st.form_submit_button("Add medicine plan")

        if submit_plan:
            resp = api_post(
                "/medicine-plans/",
                {
                    "medicine_name": med_name,
                    "dosage": dosage,
                    "schedule_note": schedule_note,
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "reminder_time": reminder_time.isoformat(),
                    "is_active": True,
                },
            )
            if resp.status_code == 201:
                st.success("Medicine plan added.")
            else:
                st.error(format_api_error(resp))

        plans_resp = api_get("/medicine-plans/")
        if plans_resp.status_code != 200:
            st.error("Could not load medicine plans.")
        else:
            plans = plans_resp.json()
            if plans:
                plans_df = pd.DataFrame(plans)
                st.dataframe(plans_df, use_container_width=True)
                to_csv_download(plans_df, "medicine_plans.csv", "Download medicine plans CSV")

                st.subheader("Log Medicine Intake")
                plan_map = {f"{row['medicine_name']} (#{row['id']})": row["id"] for row in plans}
                selected_plan_label = st.selectbox("Select medicine", list(plan_map.keys()))
                intake_status = st.radio("Status", ["taken", "missed"], horizontal=True)
                intake_date = st.date_input("Intake date", value=dt.date.today(), key="intake_date")
                intake_time = st.time_input("Intake time", value=dt.datetime.now().time(), key="intake_time")
                intake_note = st.text_input("Note")
                if st.button("Save intake log"):
                    intake_datetime = dt.datetime.combine(intake_date, intake_time).isoformat()
                    resp = api_post(
                        "/medicine-intake-logs/",
                        {
                            "medicine_plan": plan_map[selected_plan_label],
                            "status": intake_status,
                            "taken_at": intake_datetime,
                            "note": intake_note,
                        },
                    )
                    if resp.status_code == 201:
                        st.success("Intake log saved.")
                        st.rerun()
                    else:
                        st.error(format_api_error(resp))
            else:
                st.info("No medicine plans yet. Add one above.")

        logs_resp = api_get("/medicine-intake-logs/")
        if logs_resp.status_code == 200 and logs_resp.json():
            logs_df = pd.DataFrame(logs_resp.json())
            st.subheader("Medicine Intake Logs")
            status_filter = st.selectbox(
                "Filter intake status",
                ["", "taken", "missed"],
                format_func=lambda x: "All statuses" if x == "" else x,
            )
            if status_filter:
                logs_df = logs_df[logs_df["status"] == status_filter]
            st.dataframe(logs_df, use_container_width=True)
            to_csv_download(logs_df, "medicine_intake_logs.csv", "Download intake logs CSV")

    with tab_timeline:
        st.subheader("Timeline (Date/Time Wise)")
        event_type_filter = st.selectbox(
            "Event type",
            ["", "health_record", "medical_report", "medicine_intake"],
            format_func=lambda x: "All event types" if x == "" else x,
        )
        from_date = st.date_input("From date", value=dt.date.today() - dt.timedelta(days=30), key="timeline_from")
        to_date = st.date_input("To date", value=dt.date.today(), key="timeline_to")
        timeline_query = [f"from={from_date.isoformat()}T00:00:00", f"to={to_date.isoformat()}T23:59:59"]
        if event_type_filter:
            timeline_query.append(f"type={event_type_filter}")
        timeline_resp = api_get(f"/timeline/?{'&'.join(timeline_query)}")
        if timeline_resp.status_code != 200:
            st.error("Could not load timeline.")
        else:
            timeline_data = timeline_resp.json()
            if not timeline_data:
                st.info("No timeline events yet.")
            else:
                timeline_rows = []
                for event in timeline_data:
                    when = event.get("at", "")
                    event_type = event.get("type", "event")
                    title = event.get("title", "")
                    details = event.get("details", "")
                    extra = event.get("extra", {})
                    timeline_rows.append(
                        {"when": when, "type": event_type, "title": title, "details": details}
                    )
                    st.markdown(f"**{when}** - `{event_type}` - **{title}**")
                    st.write(details)
                    if event_type == "medical_report" and extra.get("doctor_assessment"):
                        st.caption(f"Doctor assessment: {extra['doctor_assessment']}")
                    if event_type == "medicine_intake":
                        st.caption(f"Dose: {extra.get('dosage', '')} | Note: {extra.get('note', '')}")
                    st.divider()
                to_csv_download(pd.DataFrame(timeline_rows), "timeline_events.csv", "Download timeline CSV")

    with tab_insights:
        st.subheader("Health Insights")
        insights_resp = api_get("/insights/")
        if insights_resp.status_code != 200:
            st.error("Could not load insights.")
        else:
            data = insights_resp.json()
            c1, c2, c3 = st.columns(3)
            c1.metric("Health Records", data.get("health_records_count", 0))
            c2.metric("Active Medicines", data.get("active_medicines", 0))
            c3.metric("Medical Reports", data.get("reports_count", 0))

            c4, c5, c6 = st.columns(3)
            adherence = data.get("adherence_rate_7d")
            c4.metric("Adherence (7 days)", f"{adherence}%" if adherence is not None else "N/A")
            c5.metric("Taken (7 days)", data.get("taken_count_7d", 0))
            c6.metric("Missed (7 days)", data.get("missed_count_7d", 0))

            latest_assessment = data.get("latest_doctor_assessment", "")
            if latest_assessment:
                st.info(f"Latest doctor assessment: {latest_assessment}")
            else:
                st.info("No doctor assessment available yet.")

    with tab_export:
        st.subheader("Export Full Data")
        backup_resp = api_get("/backup/")

        if backup_resp.status_code == 200:
            backup_data = backup_resp.json()
            records_df = pd.DataFrame(backup_data.get("records", []))
            reports_df = pd.DataFrame(backup_data.get("reports", []))
            plans_df = pd.DataFrame(backup_data.get("medicine_plans", []))
            logs_df = pd.DataFrame(backup_data.get("medicine_intake_logs", []))
            timeline_df = pd.DataFrame(api_get("/timeline/").json())

            if not records_df.empty:
                to_csv_download(records_df, "records_full.csv", "Download records")
            if not reports_df.empty:
                to_csv_download(reports_df, "reports_full.csv", "Download reports")
            if not plans_df.empty:
                to_csv_download(plans_df, "medicine_plans_full.csv", "Download medicine plans")
            if not logs_df.empty:
                to_csv_download(logs_df, "intake_logs_full.csv", "Download intake logs")
            if not timeline_df.empty:
                to_csv_download(timeline_df, "timeline_full.csv", "Download timeline")

            st.download_button(
                label="Download full backup JSON",
                data=json.dumps(backup_data, indent=2, default=str),
                file_name="health_vault_backup.json",
                mime="application/json",
            )

            st.subheader("Encrypted Backup")
            enc_password = st.text_input("Encryption password", type="password", key="enc_backup_password")
            if st.button("Generate encrypted backup"):
                enc_resp = api_post("/backup/encrypted/", {"password": enc_password})
                if enc_resp.status_code == 200:
                    enc_data = enc_resp.json()
                    st.download_button(
                        label="Download encrypted backup JSON",
                        data=json.dumps(enc_data, indent=2),
                        file_name="health_vault_backup_encrypted.json",
                        mime="application/json",
                    )
                else:
                    st.error(format_api_error(enc_resp))
        else:
            st.error("Unable to prepare export files.")

        st.subheader("Restore From Backup JSON")
        uploaded_backup = st.file_uploader("Upload backup JSON", type=["json"], key="restore_json")
        if uploaded_backup and st.button("Restore backup now"):
            try:
                restore_payload = json.loads(uploaded_backup.getvalue().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                st.error("Invalid JSON file.")
            else:
                restore_resp = api_post("/restore/", restore_payload)
                if restore_resp.status_code in {200, 201}:
                    st.success("Backup restored.")
                else:
                    st.error(format_api_error(restore_resp))

        st.subheader("Restore Encrypted Backup")
        uploaded_encrypted_backup = st.file_uploader(
            "Upload encrypted backup JSON", type=["json"], key="restore_encrypted_json"
        )
        restore_password = st.text_input("Decryption password", type="password", key="decrypt_password")
        if uploaded_encrypted_backup and st.button("Restore encrypted backup now"):
            try:
                encrypted_payload = json.loads(uploaded_encrypted_backup.getvalue().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                st.error("Invalid encrypted JSON file.")
            else:
                encrypted_payload["password"] = restore_password
                restore_enc_resp = api_post("/restore/encrypted/", encrypted_payload)
                if restore_enc_resp.status_code in {200, 201}:
                    st.success("Encrypted backup restored.")
                else:
                    st.error(format_api_error(restore_enc_resp))
