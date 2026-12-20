"""Idempotent, isolated reviewer demo database seeder for ScholarGo.

Builds a clean SQLite database at a target path (never touching the live
development database ``database/scholargo.db``), loads all 151 canonical
scholarships + 197 countries + 5 official exams, and seeds synthetic demo data
without any hardcoded passwords in source code.
"""

import argparse
import os
from pathlib import Path
import secrets
import sqlite3
import sys

from werkzeug.security import generate_password_hash

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DEMO_DB = PROJECT_ROOT / "database" / "scholargo_reviewer_demo.db"
LIVE_DEV_DB = (PROJECT_ROOT / "database" / "scholargo.db").resolve()

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import get_db_connection  # noqa: E402
from import_catalogue import DEFAULT_CATALOGUE_PATH, import_catalogue  # noqa: E402
from update_database import migrate  # noqa: E402


DEMO_STUDENT_EMAIL = "reviewer.student@scholargo-demo.invalid"
DEMO_ADMIN_EMAIL = "reviewer.admin@scholargo-demo.invalid"


def _validate_target_db_path(target_path: Path) -> Path:
    resolved = target_path.resolve()
    if resolved == LIVE_DEV_DB:
        raise ValueError(
            f"Refusing to modify the live development database ({LIVE_DEV_DB}). "
            "Specify a separate path such as database/scholargo_reviewer_demo.db or /var/data/scholargo_demo.db."
        )
    return resolved


def seed_reviewer_demo_database(
    db_path=None,
    student_password=None,
    admin_password=None,
):
    """Idempotently initialize and populate an isolated external-reviewer SQLite DB."""
    chosen = Path(db_path) if db_path else Path(os.environ.get("SCHOLARGO_DATABASE") or DEFAULT_DEMO_DB)
    resolved_db = _validate_target_db_path(chosen)
    resolved_db.parent.mkdir(parents=True, exist_ok=True)

    effective_student_pw = (
        student_password
        or os.environ.get("SCHOLARGO_DEMO_STUDENT_PASSWORD")
        or secrets.token_urlsafe(14)
    )
    if len(effective_student_pw) < 10:
        raise ValueError("Demo student password must be at least 10 characters.")

    effective_admin_pw = admin_password or os.environ.get("SCHOLARGO_DEMO_ADMIN_PASSWORD")
    if effective_admin_pw is not None and len(effective_admin_pw) < 10:
        raise ValueError("Demo admin password must be at least 10 characters.")

    prev_db_env = os.environ.get("SCHOLARGO_DATABASE")
    os.environ["SCHOLARGO_DATABASE"] = str(resolved_db)
    try:
        migrate(create_backup=False)
        report = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=resolved_db,
            dry_run=False,
            create_backup=False,
        )
        if report.get("rejected"):
            raise RuntimeError(f"Catalogue import rejected records: {report['rejected']}")

        conn = get_db_connection()
        try:
            # 1. Upsert synthetic reviewer student account
            existing_student = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = LOWER(?)",
                (DEMO_STUDENT_EMAIL,),
            ).fetchone()
            student_hash = generate_password_hash(effective_student_pw)
            if existing_student:
                student_id = existing_student["id"]
                conn.execute(
                    """
                    UPDATE users
                    SET full_name = ?, password_hash = ?, role = 'student',
                        preferred_language = 'en', timezone = 'Asia/Kolkata'
                    WHERE id = ?
                    """,
                    ("Reviewer Demo Student", student_hash, student_id),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, role, preferred_language, timezone)
                    VALUES (?, ?, ?, 'student', 'en', 'Asia/Kolkata')
                    """,
                    ("Reviewer Demo Student", DEMO_STUDENT_EMAIL, student_hash),
                )
                student_id = cur.lastrowid

            # 2. Seed synthetic opted-in assistant profile (only synthetic data)
            conn.execute(
                """
                INSERT INTO assistant_profiles (
                    user_id, education, state, course, indian_citizen,
                    percentage, income_rupees, grading_scale,
                    income_amount, income_currency, income_period,
                    preferred_language, timezone, profile_consent, history_consent
                )
                VALUES (?, 'undergraduate', 'Delhi', 'B.Tech Computer Science', 'yes',
                        88.5, 350000, 'percentage_100',
                        350000, 'INR', 'per_year',
                        'en', 'Asia/Kolkata', 1, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    education = excluded.education,
                    state = excluded.state,
                    course = excluded.course,
                    indian_citizen = excluded.indian_citizen,
                    percentage = excluded.percentage,
                    income_rupees = excluded.income_rupees,
                    grading_scale = excluded.grading_scale,
                    income_amount = excluded.income_amount,
                    income_currency = excluded.income_currency,
                    income_period = excluded.income_period,
                    profile_consent = 1,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (student_id,),
            )
            conn.execute(
                """
                INSERT INTO student_citizenships (user_id, country_code)
                VALUES (?, 'IN')
                ON CONFLICT(user_id, country_code) DO NOTHING
                """,
                (student_id,),
            )

            # 3. Seed 1 sample saved scholarship + 1 tracked application + checklist (idempotent)
            sample_sch = conn.execute(
                """
                SELECT id, name FROM scholarships
                WHERE COALESCE(is_archived, 0) = 0
                  AND COALESCE(record_status, 'date_unverified') NOT IN ('draft', 'under_review', 'archived')
                ORDER BY id ASC
                LIMIT 1
                """
            ).fetchone()
            if sample_sch:
                sch_id = sample_sch["id"]
                conn.execute(
                    """
                    INSERT INTO saved_scholarships (user_id, scholarship_id)
                    VALUES (?, ?)
                    ON CONFLICT(user_id, scholarship_id) DO NOTHING
                    """,
                    (student_id, sch_id),
                )
                conn.execute(
                    """
                    INSERT INTO application_tracker (user_id, scholarship_id, application_status, notes)
                    VALUES (?, ?, 'preparing', 'Synthetic demo note: confirm current-cycle dates on official portal.')
                    ON CONFLICT(user_id, scholarship_id) DO NOTHING
                    """,
                    (student_id, sch_id),
                )
                tracker_row = conn.execute(
                    "SELECT id FROM application_tracker WHERE user_id = ? AND scholarship_id = ?",
                    (student_id, sch_id),
                ).fetchone()
                if tracker_row:
                    existing_chk = conn.execute(
                        "SELECT COUNT(*) FROM application_checklist WHERE tracker_id = ?",
                        (tracker_row["id"],),
                    ).fetchone()[0]
                    if existing_chk == 0:
                        conn.execute(
                            "INSERT INTO application_checklist (tracker_id, task_title, is_completed) VALUES (?, ?, 1)",
                            (tracker_row["id"], "Confirm official cycle dates on provider portal"),
                        )
                        conn.execute(
                            "INSERT INTO application_checklist (tracker_id, task_title, is_completed) VALUES (?, ?, 0)",
                            (tracker_row["id"], "Prepare academic transcript & income certificate"),
                        )

            # 4. Seed 1 verified-exam in-app reminder (GATE 2027, idempotent)
            gate_exam = conn.execute(
                "SELECT id, name, event_date FROM exam_dates WHERE exam_code = 'gate-2027'"
            ).fetchone()
            if gate_exam and gate_exam["event_date"]:
                existing_rem = conn.execute(
                    """
                    SELECT id FROM user_reminders
                    WHERE user_id = ? AND target_type = 'exam' AND target_id = ?
                    """,
                    (student_id, gate_exam["id"]),
                ).fetchone()
                if not existing_rem:
                    conn.execute(
                        """
                        INSERT INTO user_reminders (
                            user_id, target_type, target_id, target_title, target_date,
                            remind_at, timezone, note, is_dismissed
                        )
                        VALUES (?, 'exam', ?, ?, ?, '2027-01-15T09:00', 'Asia/Kolkata',
                                'Sample reminder for verified exam date', 0)
                        """,
                        (student_id, gate_exam["id"], gate_exam["name"], gate_exam["event_date"]),
                    )

            # 5. Optionally seed restricted demo admin only when password is explicitly supplied
            admin_seeded = False
            if effective_admin_pw:
                admin_hash = generate_password_hash(effective_admin_pw)
                existing_admin = conn.execute(
                    "SELECT id FROM users WHERE LOWER(email) = LOWER(?)",
                    (DEMO_ADMIN_EMAIL,),
                ).fetchone()
                if existing_admin:
                    conn.execute(
                        """
                        UPDATE users
                        SET full_name = ?, password_hash = ?, role = 'admin',
                            preferred_language = 'en', timezone = 'Asia/Kolkata'
                        WHERE id = ?
                        """,
                        ("Reviewer Demo Admin", admin_hash, existing_admin["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO users (full_name, email, password_hash, role, preferred_language, timezone)
                        VALUES (?, ?, ?, 'admin', 'en', 'Asia/Kolkata')
                        """,
                        ("Reviewer Demo Admin", DEMO_ADMIN_EMAIL, admin_hash),
                    )
                admin_seeded = True

            conn.commit()

            integrity = conn.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise sqlite3.DatabaseError(f"Integrity check failed: {integrity}")
            fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk_issues:
                raise sqlite3.IntegrityError(f"Foreign key violations detected: {len(fk_issues)}")

            sch_count = conn.execute("SELECT COUNT(*) FROM scholarships").fetchone()[0]
            country_count = conn.execute("SELECT COUNT(*) FROM countries").fetchone()[0]
            exam_count = conn.execute("SELECT COUNT(*) FROM exam_dates").fetchone()[0]
            user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        finally:
            conn.close()
    finally:
        if prev_db_env is None:
            os.environ.pop("SCHOLARGO_DATABASE", None)
        else:
            os.environ["SCHOLARGO_DATABASE"] = prev_db_env

    return {
        "db_path": str(resolved_db),
        "scholarships": sch_count,
        "countries": country_count,
        "exam_dates": exam_count,
        "users": user_count,
        "student_email": DEMO_STUDENT_EMAIL,
        "student_password_generated": student_password is None and not os.environ.get("SCHOLARGO_DEMO_STUDENT_PASSWORD"),
        "student_password": effective_student_pw,
        "admin_seeded": admin_seeded,
        "admin_email": DEMO_ADMIN_EMAIL if admin_seeded else None,
    }


def main():
    parser = argparse.ArgumentParser(description="Seed an isolated ScholarGo external-reviewer demo SQLite DB.")
    parser.add_argument("--db", default=None, help="Target SQLite DB path (defaults to SCHOLARGO_DATABASE or database/scholargo_reviewer_demo.db).")
    parser.add_argument("--student-password", default=None, help="Password for reviewer.student@scholargo-demo.invalid (min 10 chars). Generated randomly if omitted.")
    parser.add_argument("--admin-password", default=None, help="Optional password for reviewer.admin@scholargo-demo.invalid (min 10 chars). Admin account is skipped if omitted.")
    args = parser.parse_args()

    result = seed_reviewer_demo_database(
        db_path=args.db,
        student_password=args.student_password,
        admin_password=args.admin_password,
    )
    print(f"Reviewer demo DB ready at: {result['db_path']}")
    print(f"Loaded {result['scholarships']} scholarships, {result['countries']} countries, {result['exam_dates']} exams, {result['users']} user(s).")
    print(f"Demo student email: {result['student_email']}")
    if result["student_password_generated"]:
        print(f"Generated demo student password (save securely, shown once): {result['student_password']}")
    if result["admin_seeded"]:
        print(f"Demo admin email: {result['admin_email']} (password set from CLI/env)")
    else:
        print("Demo admin account: not created (pass --admin-password or SCHOLARGO_DEMO_ADMIN_PASSWORD to enable).")


if __name__ == "__main__":
    main()
