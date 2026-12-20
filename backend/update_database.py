from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import secrets
import sqlite3

from countries_data import COUNTRIES, RECORD_STATUS_FROM_APPLICATION, infer_provider_type
from db import SCHEMA_PATH, database_path

EXAM_DATES_JSON_PATH = Path(__file__).resolve().parent / "data" / "exam_dates.json"


def seed_countries(connection):
    """Idempotently populate canonical ISO 3166-1 alpha-2 country rows."""
    connection.executemany(
        """
        INSERT INTO countries (code, name, region)
        VALUES (?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET
            name = excluded.name,
            region = excluded.region
        """,
        COUNTRIES,
    )


def seed_exam_dates(connection, exam_json_path=None):
    """Idempotently upsert official exam dates keyed by exam_code."""
    source_path = Path(exam_json_path) if exam_json_path else EXAM_DATES_JSON_PATH
    if not source_path.exists():
        return 0

    records = json.loads(source_path.read_text(encoding="utf-8"))
    count = 0
    for rec in records:
        exam_code = (rec.get("exam_code") or "").strip()
        if not exam_code:
            continue
        existing = connection.execute(
            "SELECT id FROM exam_dates WHERE LOWER(exam_code) = LOWER(?)",
            (exam_code,),
        ).fetchone()
        values = (
            rec["name"],
            rec["conducting_body"],
            rec.get("category", "entrance_exam"),
            rec["relevance_note"],
            rec.get("event_date"),
            rec.get("event_time"),
            rec["date_window_text"],
            rec["date_status"],
            rec.get("timezone", "Asia/Kolkata"),
            rec.get("country_code", "IN"),
            rec["official_url"],
            rec["official_source_url"],
            rec["last_verified"],
            rec["verification_notes"],
        )
        if existing:
            connection.execute(
                """
                UPDATE exam_dates
                SET name = ?,
                    conducting_body = ?,
                    category = ?,
                    relevance_note = ?,
                    event_date = ?,
                    event_time = ?,
                    date_window_text = ?,
                    date_status = ?,
                    timezone = ?,
                    country_code = ?,
                    official_url = ?,
                    official_source_url = ?,
                    last_verified = ?,
                    verification_notes = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                values + (existing[0],),
            )
        else:
            connection.execute(
                """
                INSERT INTO exam_dates (
                    exam_code, name, conducting_body, category, relevance_note,
                    event_date, event_time, date_window_text, date_status, timezone,
                    country_code, official_url, official_source_url, last_verified, verification_notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (exam_code,) + values,
            )
        count += 1
    return count


def _backfill_existing_scholarships_to_global(connection):
    """Idempotently backfill global normalized tables and defaults for existing Indian rows."""
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """
        SELECT id, scheme_code, provider, provider_country, provider_type,
               citizenship_scope, residence_scope, destination_scope,
               application_status, record_status, official_source_url,
               last_verified, academic_cycle, verification_notes, is_archived
        FROM scholarships
        """
    ).fetchall()

    for row in rows:
        sid = row["id"]
        has_hist = connection.execute(
            "SELECT 1 FROM scholarship_verification_history WHERE scholarship_id = ? LIMIT 1",
            (sid,),
        ).fetchone()
        provider_country = (row["provider_country"] or "IN").strip().upper()
        inferred_type = row["provider_type"] or infer_provider_type(row["provider"])
        # Only re-infer foundation/etc. on rows that have not been backfilled yet
        if not has_hist and inferred_type == "government":
            inferred_type = infer_provider_type(row["provider"])

        mapped_record_status = row["record_status"]
        if not mapped_record_status or (
            mapped_record_status == "date_unverified" and row["application_status"] != "date_unverified"
        ):
            mapped_record_status = RECORD_STATUS_FROM_APPLICATION.get(
                (row["application_status"] or "date_unverified").lower(),
                "date_unverified",
            )
        if row["is_archived"] == 1:
            mapped_record_status = "archived"

        if not has_hist:
            connection.execute(
                """
                UPDATE scholarships
                SET provider_country = ?,
                    provider_type = ?,
                    record_status = ?
                WHERE id = ?
                """,
                (provider_country, inferred_type, mapped_record_status, sid),
            )

        # Backfill normalized citizenship/residence/destination only for unmigrated legacy rows (not has_hist)
        if not has_hist and (row["citizenship_scope"] or "specific").strip().lower() != "all":
            has_cit = connection.execute(
                "SELECT 1 FROM scholarship_citizenship_eligibility WHERE scholarship_id = ? LIMIT 1",
                (sid,),
            ).fetchone()
            if not has_cit:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO scholarship_citizenship_eligibility (scholarship_id, country_code, rule_type)
                    VALUES (?, ?, 'include')
                    """,
                    (sid, provider_country),
                )

        if (row["residence_scope"] or "specific").strip().lower() != "all":
            has_res = connection.execute(
                "SELECT 1 FROM scholarship_residence_eligibility WHERE scholarship_id = ? LIMIT 1",
                (sid,),
            ).fetchone()
            if not has_res:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO scholarship_residence_eligibility (scholarship_id, country_code, rule_type)
                    VALUES (?, ?, 'include')
                    """,
                    (sid, provider_country),
                )

        if (row["destination_scope"] or "specific").strip().lower() != "all":
            has_dest = connection.execute(
                "SELECT 1 FROM scholarship_destination_eligibility WHERE scholarship_id = ? LIMIT 1",
                (sid,),
            ).fetchone()
            if not has_dest:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO scholarship_destination_eligibility (scholarship_id, country_code)
                    VALUES (?, ?)
                    """,
                    (sid, provider_country),
                )

        # Backfill primary official source row
        src_url = (row["official_source_url"] or "").strip()
        if src_url:
            connection.execute(
                """
                INSERT OR IGNORE INTO scholarship_sources (
                    scholarship_id, source_url, source_label, source_type, is_primary
                )
                VALUES (?, ?, 'Official Source', 'official_guideline', 1)
                """,
                (sid, src_url),
            )

        # Seed initial verification history row if none exists
        has_hist = connection.execute(
            "SELECT 1 FROM scholarship_verification_history WHERE scholarship_id = ? LIMIT 1",
            (sid,),
        ).fetchone()
        if not has_hist:
            connection.execute(
                """
                INSERT INTO scholarship_verification_history (
                    scholarship_id, scheme_code, action, previous_status, new_status,
                    academic_cycle, verification_notes
                )
                VALUES (?, ?, 'initial_record', '', ?, ?, ?)
                """,
                (
                    sid,
                    row["scheme_code"],
                    mapped_record_status,
                    row["academic_cycle"] or "",
                    (row["verification_notes"] or f"Last verified: {row['last_verified']}")[:500],
                ),
            )


def _reconcile_legacy_swanath_diploma(connection):
    """Deliberately preserve and archive database-only AICTE-SWANATH-DIPLOMA without deletion.

    Row id=2 in the baseline SQLite database predates the canonical JSON record 'aicte-swanath',
    which now covers both undergraduate and diploma students from AICTE's May 2025 PDF.
    Archiving it keeps foreign keys and historical IDs intact while avoiding duplicate unverified
    listings in active student discovery.
    """
    connection.row_factory = sqlite3.Row
    row = connection.execute(
        """
        SELECT id, scheme_code, is_archived, record_status, verification_notes
        FROM scholarships
        WHERE scheme_code = 'AICTE-SWANATH-DIPLOMA'
        """
    ).fetchone()
    if not row:
        return

    already_reconciled = connection.execute(
        """
        SELECT 1 FROM scholarship_verification_history
        WHERE scholarship_id = ? AND action = 'reconcile_legacy_archive'
        LIMIT 1
        """,
        (row["id"],),
    ).fetchone()
    if already_reconciled:
        return

    reconciliation_note = (
        "[Reconciled legacy DB record: archived without deletion to preserve ID/history continuity; "
        "superseded by verified canonical scheme 'aicte-swanath' covering both UG and diploma.]"
    )
    notes = (row["verification_notes"] or "").strip()
    if reconciliation_note not in notes:
        notes = f"{notes} {reconciliation_note}".strip()

    prev_status = row["record_status"] or "date_unverified"
    connection.execute(
        """
        UPDATE scholarships
        SET is_archived = 1,
            record_status = 'archived',
            verification_notes = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (notes, row["id"]),
    )
    connection.execute(
        """
        INSERT INTO scholarship_verification_history (
            scholarship_id, scheme_code, action, previous_status, new_status,
            academic_cycle, verification_notes
        )
        VALUES (?, ?, 'reconcile_legacy_archive', ?, 'archived', '', ?)
        """,
        (row["id"], row["scheme_code"], prev_status, reconciliation_note),
    )


def _upgrade_scholarships_provider_type_check(connection):
    """Safely widen scholarships.provider_type CHECK constraint inside an atomic transaction without triggering FK cascades."""
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'scholarships'"
    ).fetchone()
    if not row or not row[0]:
        return
    if "'national_government'" in row[0] and "'charitable_trust'" in row[0]:
        return

    _add_missing_columns(
        connection,
        "scholarships",
        {
            "max_family_income": "REAL",
            "income_limit_inclusive": "INTEGER",
            "application_open_date": "TEXT",
            "application_deadline": "TEXT",
            "exceptions": "TEXT NOT NULL DEFAULT ''",
            "verification_notes": "TEXT NOT NULL DEFAULT ''",
            "created_at": "TEXT",
            "funding_type": "TEXT NOT NULL DEFAULT 'varies'",
            "tuition_coverage": "TEXT NOT NULL DEFAULT ''",
            "living_allowance": "TEXT NOT NULL DEFAULT ''",
            "travel_allowance": "TEXT NOT NULL DEFAULT ''",
            "other_benefits": "TEXT NOT NULL DEFAULT ''",
            "min_age": "REAL",
            "max_age": "REAL",
            "verification_level": "TEXT NOT NULL DEFAULT 'date_unverified'",
        },
    )
    connection.execute("UPDATE scholarships SET created_at = COALESCE(created_at, updated_at, CURRENT_TIMESTAMP)")
    connection.commit()

    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE scholarships_v2 (
                id INTEGER PRIMARY KEY,
                scheme_code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                provider TEXT NOT NULL,
                provider_country TEXT NOT NULL DEFAULT 'IN',
                provider_type TEXT NOT NULL DEFAULT 'government',
                description TEXT NOT NULL,
                education_levels TEXT NOT NULL,
                eligible_states TEXT NOT NULL,
                eligible_courses TEXT NOT NULL,
                study_modes TEXT NOT NULL DEFAULT '["regular"]',
                amount TEXT NOT NULL,
                award_amount_min REAL,
                award_amount_max REAL,
                award_currency TEXT NOT NULL DEFAULT 'INR',
                award_period TEXT NOT NULL DEFAULT 'per_year',
                funding_type TEXT NOT NULL DEFAULT 'varies',
                tuition_coverage TEXT NOT NULL DEFAULT '',
                living_allowance TEXT NOT NULL DEFAULT '',
                travel_allowance TEXT NOT NULL DEFAULT '',
                other_benefits TEXT NOT NULL DEFAULT '',
                min_age REAL,
                max_age REAL,
                verification_level TEXT NOT NULL DEFAULT 'date_unverified',
                income_limit_text TEXT NOT NULL,
                max_family_income REAL,
                income_limit_inclusive INTEGER,
                financial_currency TEXT NOT NULL DEFAULT 'INR',
                financial_period TEXT NOT NULL DEFAULT 'per_year',
                academic_grading_scale TEXT NOT NULL DEFAULT 'percentage_100',
                application_open_date TEXT,
                application_deadline TEXT,
                deadline_time TEXT,
                deadline_timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
                academic_cycle TEXT NOT NULL DEFAULT '',
                application_status TEXT NOT NULL,
                record_status TEXT NOT NULL DEFAULT 'date_unverified',
                citizenship_scope TEXT NOT NULL DEFAULT 'specific',
                residence_scope TEXT NOT NULL DEFAULT 'specific',
                destination_scope TEXT NOT NULL DEFAULT 'specific',
                official_application_url TEXT NOT NULL,
                official_source_url TEXT NOT NULL,
                last_verified TEXT NOT NULL,
                last_reviewed_by INTEGER,
                eligibility_rules TEXT NOT NULL,
                exceptions TEXT NOT NULL,
                verification_notes TEXT NOT NULL,
                rules_json TEXT NOT NULL,
                required_documents_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                is_archived INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (is_archived IN (0, 1)),
                CHECK (application_status IN ('open', 'upcoming', 'closed', 'date_unverified')),
                CHECK (provider_type IN (
                    'national_government', 'state_provincial_government', 'government_ministry',
                    'public_university', 'private_university', 'private_foundation',
                    'corporate_programme', 'nonprofit', 'international_org',
                    'research_institution', 'charitable_trust', 'other',
                    'government', 'university', 'foundation', 'corporate'
                )),
                CHECK (record_status IN (
                    'draft', 'under_review', 'verified_open', 'upcoming',
                    'closed', 'date_unverified', 'expired', 'archived', 'needs_review'
                )),
                CHECK (citizenship_scope IN ('all', 'specific')),
                CHECK (residence_scope IN ('all', 'specific')),
                CHECK (destination_scope IN ('all', 'specific')),
                CHECK (income_limit_inclusive IN (0, 1) OR income_limit_inclusive IS NULL),
                UNIQUE (name, provider)
            );
            INSERT INTO scholarships_v2 (
                id, scheme_code, name, provider, provider_country, provider_type,
                description, education_levels, eligible_states, eligible_courses,
                study_modes, amount, award_amount_min, award_amount_max, award_currency,
                award_period, funding_type, tuition_coverage, living_allowance,
                travel_allowance, other_benefits, min_age, max_age, verification_level,
                income_limit_text, max_family_income, income_limit_inclusive,
                financial_currency, financial_period, academic_grading_scale,
                application_open_date, application_deadline, deadline_time, deadline_timezone,
                academic_cycle, application_status, record_status, citizenship_scope,
                residence_scope, destination_scope, official_application_url, official_source_url,
                last_verified, last_reviewed_by, eligibility_rules, exceptions,
                verification_notes, rules_json, required_documents_json,
                created_at, is_archived, updated_at
            )
            SELECT
                id, scheme_code, name, provider, provider_country, provider_type,
                description, education_levels, eligible_states, eligible_courses,
                study_modes, amount, award_amount_min, award_amount_max, award_currency,
                award_period, funding_type, tuition_coverage, living_allowance,
                travel_allowance, other_benefits, min_age, max_age, verification_level,
                income_limit_text, max_family_income, income_limit_inclusive,
                financial_currency, financial_period, academic_grading_scale,
                application_open_date, application_deadline, deadline_time, deadline_timezone,
                academic_cycle, application_status, record_status, citizenship_scope,
                residence_scope, destination_scope, official_application_url, official_source_url,
                last_verified, last_reviewed_by, eligibility_rules, exceptions,
                verification_notes, rules_json, required_documents_json,
                created_at, is_archived, updated_at
            FROM scholarships;
            DROP TABLE scholarships;
            ALTER TABLE scholarships_v2 RENAME TO scholarships;
            CREATE INDEX IF NOT EXISTS idx_scholarships_record_status ON scholarships(record_status, is_archived);
            CREATE INDEX IF NOT EXISTS idx_scholarships_provider_country ON scholarships(provider_country);
            COMMIT;
            """
        )
    finally:
        connection.execute("PRAGMA foreign_keys = ON")


def _upgrade_admin_audit_logs_check(connection):
    """Widen admin_audit_logs.action CHECK constraint safely while preserving all rows."""
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'admin_audit_logs'"
    ).fetchone()
    if not row or not row[0]:
        return
    if "moderate_review" in row[0]:
        return

    connection.executescript(
        """
        CREATE TABLE admin_audit_logs_v2 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_user_id INTEGER NOT NULL,
            record_type TEXT NOT NULL DEFAULT 'scholarship',
            record_id INTEGER NOT NULL,
            scheme_code TEXT NOT NULL DEFAULT '',
            action TEXT NOT NULL,
            change_summary TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_user_id) REFERENCES users(id) ON DELETE CASCADE,
            CHECK (action IN (
                'create', 'update', 'archive', 'restore',
                'verify', 'reconcile', 'moderate_review', 'delete_review', 'resolve_report'
            ))
        );
        INSERT INTO admin_audit_logs_v2 (
            id, admin_user_id, record_type, record_id, scheme_code, action, change_summary, created_at
        )
        SELECT id, admin_user_id, record_type, record_id, scheme_code, action, change_summary, created_at
        FROM admin_audit_logs;
        DROP TABLE admin_audit_logs;
        ALTER TABLE admin_audit_logs_v2 RENAME TO admin_audit_logs;
        CREATE INDEX IF NOT EXISTS idx_admin_audit_logs_created ON admin_audit_logs(created_at DESC, id DESC);
        """
    )


def _add_missing_columns(connection, table_name, columns_dict):
    existing = {
        row[1]
        for row in connection.execute(f"PRAGMA table_info({table_name})")
    }
    for column, sql_type in columns_dict.items():
        if column not in existing:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {column} {sql_type}"
            )


def _sqlite_backup_copy(source_path, dest_path):
    """Copy a SQLite database safely using SQLite's online backup API."""
    src_conn = sqlite3.connect(source_path, timeout=15.0)
    dst_conn = sqlite3.connect(dest_path, timeout=15.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()


def backup_database_before_migration(db_path=None, backup_dir=None, max_backups=25):
    """Create a timestamped SQLite backup before modifying an existing database."""
    target = Path(db_path) if db_path else database_path()
    if not target.exists() or target.stat().st_size == 0:
        return None

    backups = Path(backup_dir) if backup_dir else target.parent / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup_file = backups / f"{target.stem}_pre_migrate_{timestamp}.db"
    counter = 1
    while backup_file.exists():
        backup_file = backups / f"{target.stem}_pre_migrate_{timestamp}_{counter}.db"
        counter += 1

    _sqlite_backup_copy(target, backup_file)

    if max_backups and max_backups > 0:
        existing_backups = sorted(
            backups.glob(f"{target.stem}_pre_migrate_*.db"),
            key=lambda p: p.stat().st_mtime,
        )
        while len(existing_backups) > max_backups:
            oldest = existing_backups.pop(0)
            try:
                oldest.unlink()
            except OSError:
                pass

    return backup_file


def _prune_preexisting_user_orphans(connection):
    """Clean pre-existing orphaned rows referencing missing users(id) before DDL/migration.

    Legacy or manually edited SQLite databases (modified while PRAGMA foreign_keys = OFF)
    can contain child rows whose user_id no longer exists in users. Pruning only those
    pre-existing user-owned orphans (and setting SET NULL user reference columns to NULL)
    allows safe additive migration without masking migration-introduced FK bugs.
    """
    has_users = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if not has_users:
        return

    fk_rows = connection.execute("PRAGMA foreign_key_check").fetchall()
    if not fk_rows:
        return

    logger = logging.getLogger(__name__)
    fk_meta_cache = {}
    cleaned = 0

    for table, rowid, parent, fkid in fk_rows:
        if parent != "users":
            continue
        if not table or not table.isidentifier():
            continue

        if table not in fk_meta_cache:
            fk_meta_cache[table] = {
                row[0]: (row[3], (row[6] or "").upper())
                for row in connection.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
            }

        col_info = fk_meta_cache[table].get(fkid)
        from_col = col_info[0] if col_info else None
        on_delete = col_info[1] if col_info else ""

        if on_delete == "SET NULL" and from_col and from_col.isidentifier():
            connection.execute(
                f'UPDATE "{table}" SET "{from_col}" = NULL WHERE rowid = ?',
                (rowid,),
            )
            logger.warning(
                "Nullified pre-existing orphaned user reference %s.%s (rowid=%s).",
                table,
                from_col,
                rowid,
            )
            cleaned += 1
        else:
            connection.execute(f'DELETE FROM "{table}" WHERE rowid = ?', (rowid,))
            logger.warning(
                "Removed pre-existing orphaned user-owned row %s (rowid=%s).",
                table,
                rowid,
            )
            cleaned += 1

    if cleaned:
        connection.commit()


def _apply_migration_steps(connection):
    connection.execute("PRAGMA busy_timeout = 15000")
    connection.execute("PRAGMA foreign_keys = ON")
    _prune_preexisting_user_orphans(connection)
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    if "scholarships" in tables:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(scholarships)")
        }
        if "scheme_code" not in columns:
            connection.execute(
                "ALTER TABLE scholarships RENAME TO scholarships_legacy"
            )
            print("Renamed the old scholarships table to scholarships_legacy.")

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    connection.executescript(schema_sql)

    _add_missing_columns(
        connection,
        "assistant_profiles",
        {
            "education": "TEXT",
            "state": "TEXT",
            "course": "TEXT",
            "income_rupees": "REAL",
            "board_percentile": "REAL",
            "receives_other_scholarship": "TEXT",
            "profile_consent": "INTEGER NOT NULL DEFAULT 0",
            "history_consent": "INTEGER NOT NULL DEFAULT 0",
            "updated_at": "TEXT",
            "indian_citizen": "TEXT",
            "current_class": "INTEGER",
            "study_year": "INTEGER",
            "percentage": "REAL",
            "renewal_percentage": "REAL",
            "cgpa": "REAL",
            "gate_score": "REAL",
            "category": "TEXT",
            "gender": "TEXT",
            "disability_percent": "REAL",
            "special_circumstance": "TEXT",
            "study_mode": "TEXT",
            "aicte_approved": "TEXT",
            "notified_premier_institution": "TEXT",
            "gap_after_class12": "TEXT",
            "age_at_admission": "REAL",
            "recognised_institution": "TEXT",
            "already_has_pg": "TEXT",
            "residence_country": "TEXT",
            "citizenship_countries_json": "TEXT",
            "destination_countries_json": "TEXT",
            "grading_scale": "TEXT",
            "gpa_value": "REAL",
            "grade_text": "TEXT",
            "income_amount": "REAL",
            "income_currency": "TEXT",
            "income_period": "TEXT",
            "preferred_language": "TEXT DEFAULT 'en'",
            "timezone": "TEXT DEFAULT 'Asia/Kolkata'",
        },
    )

    _add_missing_columns(
        connection,
        "users",
        {
            "role": "TEXT NOT NULL DEFAULT 'student'",
            "preferred_language": "TEXT NOT NULL DEFAULT 'en'",
            "timezone": "TEXT NOT NULL DEFAULT 'Asia/Kolkata'",
        },
    )

    _add_missing_columns(
        connection,
        "scholarships",
        {
            "is_archived": "INTEGER NOT NULL DEFAULT 0",
            "provider_country": "TEXT NOT NULL DEFAULT 'IN'",
            "provider_type": "TEXT NOT NULL DEFAULT 'government'",
            "award_amount_min": "REAL",
            "award_amount_max": "REAL",
            "award_currency": "TEXT NOT NULL DEFAULT 'INR'",
            "award_period": "TEXT NOT NULL DEFAULT 'per_year'",
            "study_modes": "TEXT NOT NULL DEFAULT '[\"regular\"]'",
            "academic_cycle": "TEXT NOT NULL DEFAULT ''",
            "deadline_time": "TEXT",
            "deadline_timezone": "TEXT NOT NULL DEFAULT 'Asia/Kolkata'",
            "record_status": "TEXT NOT NULL DEFAULT 'date_unverified'",
            "citizenship_scope": "TEXT NOT NULL DEFAULT 'specific'",
            "residence_scope": "TEXT NOT NULL DEFAULT 'specific'",
            "destination_scope": "TEXT NOT NULL DEFAULT 'specific'",
            "academic_grading_scale": "TEXT NOT NULL DEFAULT 'percentage_100'",
            "financial_currency": "TEXT NOT NULL DEFAULT 'INR'",
            "financial_period": "TEXT NOT NULL DEFAULT 'per_year'",
            "required_documents_json": "TEXT NOT NULL DEFAULT '[]'",
            "last_reviewed_by": "INTEGER",
            "funding_type": "TEXT NOT NULL DEFAULT 'varies'",
            "tuition_coverage": "TEXT NOT NULL DEFAULT ''",
            "living_allowance": "TEXT NOT NULL DEFAULT ''",
            "travel_allowance": "TEXT NOT NULL DEFAULT ''",
            "other_benefits": "TEXT NOT NULL DEFAULT ''",
            "min_age": "REAL",
            "max_age": "REAL",
            "verification_level": "TEXT NOT NULL DEFAULT 'date_unverified'",
        },
    )

    _add_missing_columns(
        connection,
        "exam_dates",
        {
            "event_time": "TEXT",
            "country_code": "TEXT NOT NULL DEFAULT 'IN'",
        },
    )

    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_scholarships_record_status ON scholarships(record_status, is_archived)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_scholarships_provider_country ON scholarships(provider_country)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_saved_scholarship_id ON saved_scholarships(scholarship_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tracker_scholarship_id ON application_tracker(scholarship_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_user_oauth_identities_user ON user_oauth_identities(user_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_scholarship_sources_sch ON scholarship_sources(scholarship_id)"
    )

    _upgrade_scholarships_provider_type_check(connection)
    _upgrade_admin_audit_logs_check(connection)
    seed_countries(connection)
    _backfill_existing_scholarships_to_global(connection)
    _reconcile_legacy_swanath_diploma(connection)
    seed_exam_dates(connection)

    integrity = connection.execute("PRAGMA integrity_check").fetchone()
    if not integrity or integrity[0] != "ok":
        raise sqlite3.DatabaseError(f"Database integrity check failed after migration: {integrity}")

    fk_violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if fk_violations:
        details = "; ".join(
            f"{row[0]}(rowid={row[1]} -> {row[2]}, fkid={row[3]})"
            for row in fk_violations[:10]
        )
        raise sqlite3.IntegrityError(
            f"Foreign key violations detected after migration: {len(fk_violations)} [{details}]"
        )

    connection.commit()


def migrate(create_backup=True, backup_dir=None):
    """Apply additive, idempotent database changes atomically without deleting user data.

    Creates a timestamped backup before modifying an existing database and stages
    all DDL/data updates in a temporary copy so a failure never leaves the live
    database partially modified.
    """
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    has_existing_db = path.exists() and path.stat().st_size > 0

    if has_existing_db and create_backup:
        backup_database_before_migration(db_path=path, backup_dir=backup_dir)

    staged_path = path.parent / f".{path.name}.migrating_{secrets.token_hex(6)}"
    try:
        if has_existing_db:
            _sqlite_backup_copy(path, staged_path)

        connection = sqlite3.connect(staged_path, timeout=15.0)
        try:
            _apply_migration_steps(connection)
        finally:
            connection.close()

        try:
            os.replace(staged_path, path)
        except PermissionError:
            _sqlite_backup_copy(staged_path, path)
            staged_path.unlink(missing_ok=True)
    except Exception:
        staged_path.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    migrate()
    print("ScholarGo database migration completed.")
