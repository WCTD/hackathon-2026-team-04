import json

from countries_data import (
    COUNTRY_BY_CODE,
    COUNTRY_REGION_BY_CODE,
    GOVERNMENT_PROVIDER_TYPES,
    PRIVATE_PROVIDER_TYPES,
    PROVIDER_CATEGORY_LABELS,
    normalize_country_code,
)
from db import get_db_connection

PUBLIC_FIELDS = (
    "id",
    "scheme_code",
    "name",
    "provider",
    "provider_country",
    "provider_type",
    "description",
    "education_levels",
    "eligible_states",
    "eligible_courses",
    "study_modes",
    "amount",
    "award_amount_min",
    "award_amount_max",
    "award_currency",
    "award_period",
    "funding_type",
    "tuition_coverage",
    "living_allowance",
    "travel_allowance",
    "other_benefits",
    "min_age",
    "max_age",
    "verification_level",
    "provider_region",
    "provider_category_label",
    "income_limit_text",
    "max_family_income",
    "income_limit_inclusive",
    "financial_currency",
    "financial_period",
    "academic_grading_scale",
    "application_open_date",
    "application_deadline",
    "deadline_time",
    "deadline_timezone",
    "academic_cycle",
    "application_status",
    "record_status",
    "citizenship_scope",
    "residence_scope",
    "destination_scope",
    "eligible_citizenships",
    "excluded_citizenships",
    "eligible_residences",
    "excluded_residences",
    "study_destinations",
    "sources",
    "official_application_url",
    "official_source_url",
    "last_verified",
    "eligibility_rules",
    "exceptions",
    "verification_notes",
)


def _as_list(value):
    """Decode a JSON list, while tolerating older plain-text catalogue values."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    try:
        decoded = json.loads(value)
        if isinstance(decoded, list):
            return decoded
        if isinstance(decoded, str):
            return [decoded]
    except (TypeError, json.JSONDecodeError):
        pass
    text = str(value).strip()
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def _legacy_rules(record, raw_rules):
    """Convert the older add_schemes.py rule shape into matching.py rules."""
    rules = []
    education = _as_list(record.get("education_levels"))
    states = _as_list(record.get("eligible_states"))

    if education:
        rules.append({"type": "education_level", "levels": education})
    if states:
        rules.append({"type": "state_in", "states": states})

    income = raw_rules.get("income") if isinstance(raw_rules, dict) else None
    maximum = (
        income.get("maximum") if isinstance(income, dict)
        else record.get("max_family_income")
    )
    if maximum is not None:
        inclusive_value = (
            income.get("inclusive", True) if isinstance(income, dict)
            else record.get("income_limit_inclusive")
        )
        if inclusive_value is None:
            inclusive_value = True
        rules.append({
            "type": "income_max",
            "maximum": maximum,
            "inclusive": bool(inclusive_value),
            "currency": record.get("financial_currency") or "INR",
            "period": record.get("financial_period") or "per_year",
        })

    academic = raw_rules.get("academic_requirement") if isinstance(raw_rules, dict) else None
    if isinstance(academic, dict) and academic.get("type") == "percentile":
        rules.append({
            "type": "percentile_above" if academic.get("comparison") == "above" else "manual",
            **(
                {"above": academic.get("minimum", 0)}
                if academic.get("comparison") == "above"
                else {"label": "Academic requirement", "detail": "The older catalogue rule needs manual review."}
            )
        })

    if isinstance(raw_rules, dict) and raw_rules.get("regular_undergraduate_course"):
        rules.append({
            "type": "study_mode_in",
            "modes": ["regular"]
        })

    if isinstance(raw_rules, dict) and raw_rules.get("other_scholarship_restriction"):
        rules.append({
            "type": "other_award",
            "on_yes": "fail",
            "missing_detail": "Confirm whether you receive another scholarship or fee reimbursement.",
            "pass_detail": "You said you do not receive another scholarship.",
            "fail_detail": "The older catalogue record says another scholarship is not permitted.",
            "unknown_detail": "Whether you receive another scholarship needs confirmation."
        })

    if isinstance(raw_rules, dict):
        if raw_rules.get("special_circumstances_required"):
            rules.append({
                "type": "manual",
                "label": "Special circumstances",
                "detail": "The older catalogue record requires special circumstances to be checked against the current official rules."
            })
        if raw_rules.get("institution_requirement") or raw_rules.get("manual_verification"):
            rules.append({
                "type": "manual",
                "label": "Institution and scheme-specific conditions",
                "detail": "The older catalogue record contains conditions that need confirmation against current official guidelines."
            })

    if not rules:
        rules.append({
            "type": "manual",
            "label": "Eligibility rules",
            "detail": "This older catalogue record does not contain machine-readable eligibility rules."
        })
    return rules


def _load_scholarship_relations(connection, scholarship_ids):
    if not scholarship_ids:
        return {}
    placeholders = ",".join("?" for _ in scholarship_ids)
    relations = {
        sid: {
            "eligible_citizenships": [],
            "excluded_citizenships": [],
            "eligible_residences": [],
            "excluded_residences": [],
            "study_destinations": [],
            "sources": [],
        }
        for sid in scholarship_ids
    }

    for row in connection.execute(
        f"""
        SELECT scholarship_id, country_code, rule_type
        FROM scholarship_citizenship_eligibility
        WHERE scholarship_id IN ({placeholders})
        ORDER BY country_code
        """,
        scholarship_ids,
    ).fetchall():
        target = relations[row["scholarship_id"]]
        if row["rule_type"] == "exclude":
            target["excluded_citizenships"].append(row["country_code"])
        else:
            target["eligible_citizenships"].append(row["country_code"])

    for row in connection.execute(
        f"""
        SELECT scholarship_id, country_code, rule_type
        FROM scholarship_residence_eligibility
        WHERE scholarship_id IN ({placeholders})
        ORDER BY country_code
        """,
        scholarship_ids,
    ).fetchall():
        target = relations[row["scholarship_id"]]
        if row["rule_type"] == "exclude":
            target["excluded_residences"].append(row["country_code"])
        else:
            target["eligible_residences"].append(row["country_code"])

    for row in connection.execute(
        f"""
        SELECT scholarship_id, country_code
        FROM scholarship_destination_eligibility
        WHERE scholarship_id IN ({placeholders})
        ORDER BY country_code
        """,
        scholarship_ids,
    ).fetchall():
        relations[row["scholarship_id"]]["study_destinations"].append(row["country_code"])

    for row in connection.execute(
        f"""
        SELECT scholarship_id, source_url, source_label, source_type, is_primary
        FROM scholarship_sources
        WHERE scholarship_id IN ({placeholders})
        ORDER BY is_primary DESC, id ASC
        """,
        scholarship_ids,
    ).fetchall():
        relations[row["scholarship_id"]]["sources"].append({
            "url": row["source_url"],
            "label": row["source_label"] or "Official Source",
            "type": row["source_type"] or "official_guideline",
            "is_primary": bool(row["is_primary"]),
        })

    return relations


def _decode(row, relations=None):
    record = dict(row)
    record["education_levels"] = _as_list(record.get("education_levels"))
    record["eligible_states"] = _as_list(record.get("eligible_states"))
    record["study_modes"] = _as_list(record.get("study_modes") or '["regular"]')

    try:
        raw_docs = json.loads(record.get("required_documents_json") or "[]")
        record["required_documents"] = raw_docs if isinstance(raw_docs, list) else []
    except (TypeError, ValueError, json.JSONDecodeError):
        record["required_documents"] = []

    try:
        raw_rules = json.loads(record.pop("rules_json") or "null")
    except (TypeError, ValueError, json.JSONDecodeError):
        raw_rules = None

    if isinstance(raw_rules, list):
        record["rules"] = raw_rules or [{
            "type": "manual",
            "label": "Eligibility rules",
            "detail": "The catalogue record contains no structured eligibility rules."
        }]
    else:
        legacy_rules = _legacy_rules(
            record,
            raw_rules if isinstance(raw_rules, dict) else {}
        )
        if not isinstance(raw_rules, dict) and not any(
            isinstance(rule, dict) and rule.get("type") == "manual"
            for rule in legacy_rules
        ):
            legacy_rules.append({
                "type": "manual",
                "label": "Legacy catalogue record",
                "detail": "Some eligibility conditions may not be represented in the structured record and need manual verification."
            })
        record["rules"] = legacy_rules

    record["record_type"] = "scholarship"
    if record.get("income_limit_inclusive") is not None:
        record["income_limit_inclusive"] = bool(record["income_limit_inclusive"])

    rel = (relations or {}).get(record["id"])
    if rel:
        record.update(rel)
    else:
        record.setdefault("eligible_citizenships", [])
        record.setdefault("excluded_citizenships", [])
        record.setdefault("eligible_residences", [])
        record.setdefault("excluded_residences", [])
        record.setdefault("study_destinations", [])
        src = record.get("official_source_url")
        record.setdefault("sources", [{"url": src, "label": "Official Source", "type": "official_guideline", "is_primary": True}] if src else [])

    app_st = str(record.get("application_status") or "").lower()
    rec_st = str(record.get("record_status") or "").lower()
    if app_st in ("open", "upcoming", "closed") and rec_st in ("", "date_unverified"):
        record["record_status"] = {"open": "verified_open", "upcoming": "upcoming", "closed": "closed"}[app_st]

    p_cc = (record.get("provider_country") or "IN").upper()
    p_type = (record.get("provider_type") or "government").lower()
    record["provider_country_name"] = COUNTRY_BY_CODE.get(p_cc, p_cc)
    record["provider_region"] = COUNTRY_REGION_BY_CODE.get(p_cc, "Other")
    record["provider_category_label"] = PROVIDER_CATEGORY_LABELS.get(p_type, p_type.replace("_", " ").title())
    record.setdefault("funding_type", "varies")
    record.setdefault("tuition_coverage", "")
    record.setdefault("living_allowance", "")
    record.setdefault("travel_allowance", "")
    record.setdefault("other_benefits", "")
    if not record.get("verification_level"):
        if record.get("is_archived"):
            record["verification_level"] = "archived"
        elif record.get("record_status") == "verified_open":
            record["verification_level"] = "officially_verified"
        elif app_st == "closed":
            record["verification_level"] = "closed"
        else:
            record["verification_level"] = "date_unverified"
    return record


def public_scholarship(record):
    return {field: record.get(field) for field in PUBLIC_FIELDS}


def list_scholarships(
    education=None,
    state=None,
    search=None,
    include_archived=False,
    include_unpublished=False,
    provider_country=None,
    provider_type=None,
    provider_sector=None,
    region=None,
    funding_type=None,
    fully_funded=None,
    min_award=None,
    max_award=None,
    currency=None,
    application_status=None,
    deadline_before=None,
):
    query = "SELECT * FROM scholarships WHERE 1 = 1"
    if not include_archived:
        query += " AND COALESCE(is_archived, 0) = 0"
    if not include_unpublished:
        query += " AND COALESCE(record_status, 'date_unverified') NOT IN ('draft', 'under_review', 'archived')"

    parameters = []
    if education:
        query += " AND LOWER(education_levels) LIKE ?"
        parameters.append(f'%"{education.lower()}"%')
    if provider_country:
        code = normalize_country_code(provider_country)
        if code:
            query += " AND UPPER(COALESCE(provider_country, 'IN')) = ?"
            parameters.append(code)
    if provider_type:
        pt_clean = provider_type.strip().lower()
        alias_groups = {
            "government": ("government", "national_government", "state_provincial_government", "government_ministry"),
            "university": ("university", "public_university", "private_university"),
            "foundation": ("foundation", "private_foundation", "charitable_trust"),
            "corporate": ("corporate", "corporate_programme"),
        }
        if pt_clean in alias_groups:
            group = alias_groups[pt_clean]
            placeholders = ",".join("?" for _ in group)
            query += f" AND LOWER(COALESCE(provider_type, 'government')) IN ({placeholders})"
            parameters.extend(group)
        else:
            query += " AND LOWER(COALESCE(provider_type, 'government')) = ?"
            parameters.append(pt_clean)
    if provider_sector:
        sec_clean = provider_sector.strip().lower()
        if sec_clean == "government":
            placeholders = ",".join("?" for _ in GOVERNMENT_PROVIDER_TYPES)
            query += f" AND LOWER(COALESCE(provider_type, 'government')) IN ({placeholders})"
            parameters.extend(sorted(GOVERNMENT_PROVIDER_TYPES))
        elif sec_clean == "private":
            placeholders = ",".join("?" for _ in PRIVATE_PROVIDER_TYPES)
            query += f" AND LOWER(COALESCE(provider_type, 'government')) IN ({placeholders})"
            parameters.extend(sorted(PRIVATE_PROVIDER_TYPES))
    if funding_type:
        query += " AND LOWER(COALESCE(funding_type, 'varies')) = ?"
        parameters.append(funding_type.strip().lower())
    if fully_funded == "yes":
        query += " AND LOWER(COALESCE(funding_type, 'varies')) = 'fully_funded'"
    elif fully_funded == "no":
        query += " AND LOWER(COALESCE(funding_type, 'varies')) != 'fully_funded'"
    if min_award is not None:
        query += " AND COALESCE(award_amount_max, award_amount_min) IS NOT NULL AND COALESCE(award_amount_max, award_amount_min) >= ?"
        parameters.append(float(min_award))
    if max_award is not None:
        query += " AND COALESCE(award_amount_min, award_amount_max) IS NOT NULL AND COALESCE(award_amount_min, award_amount_max) <= ?"
        parameters.append(float(max_award))
    if currency:
        query += " AND UPPER(COALESCE(award_currency, 'INR')) = ?"
        parameters.append(currency.strip().upper())
    if application_status:
        query += " AND LOWER(application_status) = ?"
        parameters.append(application_status.strip().lower())
    if deadline_before:
        query += " AND application_deadline IS NOT NULL AND application_deadline <= ? AND application_status IN ('open', 'upcoming')"
        parameters.append(deadline_before.strip())
    if search:
        query += " AND (LOWER(name) LIKE ? OR LOWER(provider) LIKE ? OR LOWER(eligible_courses) LIKE ? OR LOWER(description) LIKE ?)"
        term = f"%{search.lower()}%"
        parameters.extend([term, term, term, term])
    query += " ORDER BY name COLLATE NOCASE"

    connection = get_db_connection()
    try:
        rows = connection.execute(query, parameters).fetchall()
        relations = _load_scholarship_relations(connection, [row["id"] for row in rows])
    finally:
        connection.close()

    records = [_decode(row, relations) for row in rows]
    if region:
        reg_folded = region.strip().casefold()
        records = [
            rec for rec in records
            if rec.get("provider_region", "").casefold() == reg_folded
            or any(COUNTRY_REGION_BY_CODE.get(dc, "").casefold() == reg_folded for dc in (rec.get("study_destinations") or []))
        ]
    if state:
        folded = state.casefold()
        records = [
            record for record in records
            if any(item.casefold() in ("all india", folded) for item in record["eligible_states"])
        ]
    return records


def get_scholarship(identifier, by="auto"):
    connection = get_db_connection()
    try:
        if by == "id":
            if isinstance(identifier, bool) or not str(identifier).isdigit():
                return None
            row = connection.execute(
                "SELECT * FROM scholarships WHERE id = ?",
                (int(identifier),),
            ).fetchone()
        elif by == "scheme_code":
            if not isinstance(identifier, str) or not identifier.strip():
                return None
            row = connection.execute(
                "SELECT * FROM scholarships WHERE LOWER(scheme_code) = LOWER(?)",
                (identifier.strip(),),
            ).fetchone()
        else:
            if not isinstance(identifier, bool) and str(identifier).isdigit():
                row = connection.execute(
                    "SELECT * FROM scholarships WHERE id = ?",
                    (int(identifier),),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM scholarships WHERE LOWER(scheme_code) = LOWER(?)",
                    (str(identifier),),
                ).fetchone()
        if row is None:
            return None
        relations = _load_scholarship_relations(connection, [row["id"]])
        return _decode(row, relations)
    finally:
        connection.close()


def get_scholarships_by_ids(ids):
    clean_ids = []
    for raw in ids:
        try:
            num = int(raw)
        except (TypeError, ValueError):
            continue
        if num > 0 and num not in clean_ids:
            clean_ids.append(num)
    if not clean_ids:
        return []
    placeholders = ",".join("?" for _ in clean_ids)
    connection = get_db_connection()
    try:
        rows = connection.execute(
            f"SELECT * FROM scholarships WHERE id IN ({placeholders}) AND COALESCE(is_archived, 0) = 0 AND COALESCE(record_status, 'date_unverified') NOT IN ('draft', 'under_review', 'archived')",
            clean_ids,
        ).fetchall()
        relations = _load_scholarship_relations(connection, [row["id"] for row in rows])
        by_id = {row["id"]: _decode(row, relations) for row in rows}
        return [by_id[sid] for sid in clean_ids if sid in by_id]
    finally:
        connection.close()
