"""Canonical scholarship catalogue validator and idempotent SQLite importer.

Reads the version-controlled JSON catalogue (backend/data/scholarships.json),
validates every record and every structured eligibility rule against matching.py,
creates a timestamped SQLite backup before modifying an existing database, and
upserts records + normalized country/source tables in place using scheme_code
so primary IDs and user foreign keys are preserved.
"""

import argparse
import csv
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import io
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlparse

from countries_data import (
    APPLICATION_STATUS_FROM_RECORD,
    COUNTRY_REGION_BY_CODE,
    FUNDING_TYPES,
    PROVIDER_TYPES,
    RECORD_STATUSES,
    RECORD_STATUS_FROM_APPLICATION,
    VERIFICATION_LEVELS,
    classify_citizenship_eligibility,
    has_recorded_source_date_review,
    infer_provider_type,
    is_valid_https_source_url,
    is_valid_timezone,
    normalize_country_code,
    normalize_currency_code,
)
from db import database_path, get_db_connection
from matching import RULES
from update_database import migrate

DEFAULT_CATALOGUE_PATH = Path(__file__).resolve().parent / "data" / "scholarships.json"

ALLOWED_STATUSES = frozenset({"open", "upcoming", "closed", "date_unverified"})
ALLOWED_EDUCATION_LEVELS = frozenset({"school", "undergraduate", "postgraduate", "diploma"})
ALLOWED_YES_NO_FIELDS = frozenset({
    "indian_citizen",
    "aicte_approved",
    "notified_premier_institution",
    "gap_after_class12",
    "recognised_institution",
    "already_has_pg",
})
ALLOWED_NUMBER_BELOW_FIELDS = frozenset({
    "age_at_admission",
    "current_class",
    "study_year",
    "percentage",
    "renewal_percentage",
    "board_percentile",
    "cgpa",
    "gate_score",
    "family_income",
    "disability_percent",
})

REQUIRED_STRING_FIELDS = (
    "scheme_code",
    "name",
    "provider",
    "description",
    "eligible_courses",
    "amount",
    "income_limit_text",
    "application_status",
    "official_application_url",
    "official_source_url",
    "last_verified",
    "eligibility_rules",
)


def _is_non_empty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _parse_iso_date(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) != 10:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _is_valid_https_url(value):
    if not _is_non_empty_str(value):
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc)


def _to_decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        num = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return num if num.is_finite() else None


def validate_rule(rule, rule_index):
    """Validate a single structured rule object against matching.py invariants."""
    errors = []
    prefix = f"rules[{rule_index}]"

    if not isinstance(rule, dict):
        return [f"{prefix}: rule must be a JSON object."]

    rule_type = rule.get("type")
    if not _is_non_empty_str(rule_type):
        return [f"{prefix}: missing or invalid 'type'."]

    if rule_type not in RULES:
        return [f"{prefix}: unknown rule type '{rule_type}'."]

    if rule_type == "education_level":
        levels = rule.get("levels")
        if not isinstance(levels, list) or not levels or not all(_is_non_empty_str(x) for x in levels):
            errors.append(f"{prefix} (education_level): 'levels' must be a non-empty list of strings.")

    elif rule_type in ("citizenship_in", "residence_in", "destination_in"):
        scope = str(rule.get("scope") or "specific").strip().lower()
        if scope not in ("all", "specific"):
            errors.append(f"{prefix} ({rule_type}): 'scope' must be 'all' or 'specific'.")
        raw_countries = rule.get("countries")
        if raw_countries is not None and not isinstance(raw_countries, list):
            errors.append(f"{prefix} ({rule_type}): 'countries' must be a list when provided.")
        countries = raw_countries if isinstance(raw_countries, list) else []
        if scope == "specific" and not countries and rule_type != "citizenship_in":
            errors.append(f"{prefix} ({rule_type}): 'countries' must be a non-empty list when scope is 'specific'.")
        for c in countries:
            if not normalize_country_code(str(c)):
                errors.append(f"{prefix} ({rule_type}): invalid country code '{c}'.")
        for c in (rule.get("excluded") or []):
            if not normalize_country_code(str(c)):
                errors.append(f"{prefix} ({rule_type}): invalid excluded country code '{c}'.")

    elif rule_type == "state_in":
        states = rule.get("states")
        if not isinstance(states, list) or not states or not all(_is_non_empty_str(x) for x in states):
            errors.append(f"{prefix} (state_in): 'states' must be a non-empty list of strings.")

    elif rule_type == "school_class":
        min_cls = _to_decimal(rule.get("min"))
        max_cls = _to_decimal(rule.get("max"))
        if min_cls is None or max_cls is None or min_cls < 1 or max_cls > 12 or min_cls > max_cls:
            errors.append(f"{prefix} (school_class): 'min' and 'max' must be valid classes (1-12, min <= max).")

    elif rule_type == "study_year_policy":
        has_accept = isinstance(rule.get("accept"), list)
        by_ed = rule.get("by_education")
        has_by_ed = isinstance(by_ed, dict) and bool(by_ed) and all(
            isinstance(policy, dict) and isinstance(policy.get("accept"), list)
            for policy in by_ed.values()
        )
        if not has_accept and not has_by_ed:
            errors.append(f"{prefix} (study_year_policy): must provide 'accept' list or valid 'by_education' map.")

    elif rule_type == "percentage_at_least":
        minimum = _to_decimal(rule.get("minimum"))
        if minimum is None or minimum < 0 or minimum > 100:
            errors.append(f"{prefix} (percentage_at_least): 'minimum' must be a number between 0 and 100.")

    elif rule_type == "percentile_above":
        above = _to_decimal(rule.get("above"))
        if above is None or above < 0 or above > 100:
            errors.append(f"{prefix} (percentile_above): 'above' must be a number between 0 and 100.")

    elif rule_type == "renewal_percentage":
        minimum = _to_decimal(rule.get("minimum"))
        if minimum is None or minimum < 0 or minimum > 100:
            errors.append(f"{prefix} (renewal_percentage): 'minimum' must be a number between 0 and 100.")

    elif rule_type == "gpa_at_least":
        minimum = _to_decimal(rule.get("minimum"))
        if minimum is None or minimum < 0 or minimum > 4:
            errors.append(f"{prefix} (gpa_at_least): 'minimum' must be a number between 0 and 4.0.")

    elif rule_type == "grading_requirement":
        if not _is_non_empty_str(rule.get("detail")):
            errors.append(f"{prefix} (grading_requirement): requires non-empty 'detail'.")

    elif rule_type == "gate_or_cgpa":
        min_cgpa = _to_decimal(rule.get("min_cgpa"))
        min_gate = _to_decimal(rule.get("min_gate"))
        max_gate = _to_decimal(rule.get("max_gate"))
        if min_cgpa is None or not (0 <= min_cgpa <= 10):
            errors.append(f"{prefix} (gate_or_cgpa): 'min_cgpa' must be between 0 and 10.")
        if min_gate is None or max_gate is None or min_gate < 0 or max_gate > 1000 or min_gate > max_gate:
            errors.append(f"{prefix} (gate_or_cgpa): 'min_gate' and 'max_gate' must be valid GATE bounds (0-1000).")

    elif rule_type == "income_max":
        maximum = _to_decimal(rule.get("maximum"))
        if maximum is None or maximum < 0:
            errors.append(f"{prefix} (income_max): 'maximum' must be a non-negative number.")
        if rule.get("currency") and not normalize_currency_code(str(rule.get("currency"))):
            errors.append(f"{prefix} (income_max): invalid ISO currency code.")

    elif rule_type == "category_in":
        categories = rule.get("categories")
        if not isinstance(categories, list) or not categories or not all(_is_non_empty_str(x) for x in categories):
            errors.append(f"{prefix} (category_in): 'categories' must be a non-empty list of strings.")

    elif rule_type == "gender_in":
        genders = rule.get("genders")
        if not isinstance(genders, list) or not genders or not all(_is_non_empty_str(x) for x in genders):
            errors.append(f"{prefix} (gender_in): 'genders' must be a non-empty list of strings.")

    elif rule_type == "disability_min":
        minimum = _to_decimal(rule.get("minimum"))
        if minimum is None or minimum < 0 or minimum > 100:
            errors.append(f"{prefix} (disability_min): 'minimum' must be a number between 0 and 100.")

    elif rule_type == "circumstance_in":
        circumstances = rule.get("circumstances")
        if not isinstance(circumstances, list) or not circumstances or not all(_is_non_empty_str(x) for x in circumstances):
            errors.append(f"{prefix} (circumstance_in): 'circumstances' must be a non-empty list of strings.")

    elif rule_type == "study_mode_in":
        modes = rule.get("modes")
        if not isinstance(modes, list) or not modes or not all(_is_non_empty_str(x) for x in modes):
            errors.append(f"{prefix} (study_mode_in): 'modes' must be a non-empty list of strings.")

    elif rule_type == "yes_no":
        field = rule.get("field")
        if field not in ALLOWED_YES_NO_FIELDS:
            errors.append(f"{prefix} (yes_no): unsupported field '{field}'.")
        for req_key in ("label", "missing_detail", "unknown_detail", "pass_detail", "fail_detail"):
            if not _is_non_empty_str(rule.get(req_key)):
                errors.append(f"{prefix} (yes_no): missing required text '{req_key}'.")

    elif rule_type == "number_below":
        field = rule.get("field")
        if field not in ALLOWED_NUMBER_BELOW_FIELDS:
            errors.append(f"{prefix} (number_below): unsupported field '{field}'.")
        if not _is_non_empty_str(rule.get("label")):
            errors.append(f"{prefix} (number_below): missing required 'label'.")
        if _to_decimal(rule.get("below")) is None:
            errors.append(f"{prefix} (number_below): 'below' must be a valid number.")

    elif rule_type == "age_between":
        min_a = _to_decimal(rule.get("min_age")) if rule.get("min_age") is not None else None
        max_a = _to_decimal(rule.get("max_age")) if rule.get("max_age") is not None else None
        if min_a is None and max_a is None:
            errors.append(f"{prefix} (age_between): requires 'min_age' and/or 'max_age'.")
        if min_a is not None and max_a is not None and min_a > max_a:
            errors.append(f"{prefix} (age_between): 'min_age' cannot exceed 'max_age'.")

    elif rule_type == "other_award":
        on_yes = rule.get("on_yes", "fail")
        if on_yes not in ("fail", "manual"):
            errors.append(f"{prefix} (other_award): 'on_yes' must be 'fail' or 'manual'.")
        required_keys = ["missing_detail", "pass_detail", "unknown_detail"]
        required_keys.append("yes_manual_detail" if on_yes == "manual" else "fail_detail")
        for req_key in required_keys:
            if not _is_non_empty_str(rule.get(req_key)):
                errors.append(f"{prefix} (other_award): missing required text '{req_key}'.")

    elif rule_type == "course_keywords":
        keywords = rule.get("keywords")
        if not isinstance(keywords, list) or not keywords or not all(_is_non_empty_str(x) for x in keywords):
            errors.append(f"{prefix} (course_keywords): 'keywords' must be a non-empty list of strings.")

    elif rule_type == "manual":
        if not _is_non_empty_str(rule.get("label")) or not _is_non_empty_str(rule.get("detail")):
            errors.append(f"{prefix} (manual): requires non-empty 'label' and 'detail'.")

    return errors


def _validate_country_codes(value, field_name, errors):
    if value is None:
        return []
    if not isinstance(value, list):
        errors.append(f"Field '{field_name}' must be a list of ISO country codes.")
        return []
    result = []
    for item in value:
        norm = normalize_country_code(str(item))
        if not norm:
            errors.append(f"Invalid country code '{item}' in '{field_name}'.")
        elif norm not in result:
            result.append(norm)
    return result


def validate_record(record, index, seen_codes, seen_name_providers, reference_date=None):
    """Validate one catalogue record and return (errors, warnings)."""
    errors = []
    warnings = []
    ref_date = reference_date or date.today()

    if not isinstance(record, dict):
        return [f"Record #{index + 1}: expected a JSON object."], warnings

    scheme_code = record.get("scheme_code")
    if not _is_non_empty_str(scheme_code):
        errors.append("Missing or empty 'scheme_code'.")
    else:
        folded_code = scheme_code.strip().casefold()
        if folded_code in seen_codes:
            errors.append(f"Duplicate scheme_code '{scheme_code}' in source catalogue.")
        else:
            seen_codes.add(folded_code)

    for field in REQUIRED_STRING_FIELDS:
        if not _is_non_empty_str(record.get(field)):
            errors.append(f"Missing or empty required string field '{field}'.")

    if "is_archived" in record and record["is_archived"] is not None and not isinstance(record["is_archived"], (bool, int)):
        errors.append("Field 'is_archived' must be a boolean.")

    for optional_text in (
        "exceptions", "verification_notes", "academic_cycle",
        "tuition_coverage", "living_allowance", "travel_allowance", "other_benefits",
    ):
        if optional_text in record and record[optional_text] is not None and not isinstance(record[optional_text], str):
            errors.append(f"Field '{optional_text}' must be a string.")

    funding_type = (record.get("funding_type") or "varies").strip().lower()
    if funding_type not in FUNDING_TYPES:
        errors.append(f"Invalid funding_type '{funding_type}'. Must be one of: {', '.join(sorted(FUNDING_TYPES))}.")

    ver_level = record.get("verification_level")
    if ver_level is not None and str(ver_level).strip().lower() not in VERIFICATION_LEVELS:
        errors.append(f"Invalid verification_level '{ver_level}'. Must be one of: {', '.join(sorted(VERIFICATION_LEVELS))}.")

    min_age = _to_decimal(record.get("min_age")) if record.get("min_age") is not None else None
    max_age = _to_decimal(record.get("max_age")) if record.get("max_age") is not None else None
    if record.get("min_age") is not None and (min_age is None or min_age < 0 or min_age > 100):
        errors.append("Field 'min_age' must be null or a valid age (0-100).")
    if record.get("max_age") is not None and (max_age is None or max_age < 0 or max_age > 100):
        errors.append("Field 'max_age' must be null or a valid age (0-100).")
    if min_age is not None and max_age is not None and min_age > max_age:
        errors.append("Field 'min_age' cannot exceed 'max_age'.")

    name = (record.get("name") or "").strip()
    provider = (record.get("provider") or "").strip()
    if name and provider:
        pair = (name.casefold(), provider.casefold())
        if pair in seen_name_providers:
            errors.append(f"Duplicate (name, provider) pair: ({name}, {provider}).")
        else:
            seen_name_providers.add(pair)

    education_levels = record.get("education_levels")
    if not isinstance(education_levels, list) or not education_levels or not all(
        isinstance(lvl, str) and lvl.strip().casefold() in ALLOWED_EDUCATION_LEVELS
        for lvl in education_levels
    ):
        errors.append(
            "Field 'education_levels' must be a non-empty list of valid levels "
            f"({', '.join(sorted(ALLOWED_EDUCATION_LEVELS))})."
        )

    provider_country_raw = record.get("provider_country") or "IN"
    if not normalize_country_code(str(provider_country_raw)):
        errors.append(f"Invalid provider_country '{provider_country_raw}'. Must be ISO 3166-1 alpha-2.")

    provider_type = (record.get("provider_type") or "government").strip().lower()
    if provider_type not in PROVIDER_TYPES:
        errors.append(f"Invalid provider_type '{provider_type}'. Must be one of: {', '.join(sorted(PROVIDER_TYPES))}.")

    award_currency = record.get("award_currency") or "INR"
    if not normalize_currency_code(str(award_currency)):
        errors.append(f"Invalid award_currency '{award_currency}'. Must be a 3-letter ISO 4217 code.")

    financial_currency = record.get("financial_currency") or award_currency or "INR"
    if not normalize_currency_code(str(financial_currency)):
        errors.append(f"Invalid financial_currency '{financial_currency}'.")

    deadline_tz = record.get("deadline_timezone") or "Asia/Kolkata"
    if not is_valid_timezone(str(deadline_tz)):
        errors.append(f"Invalid deadline_timezone '{deadline_tz}'. Must be a valid IANA timezone.")

    deadline_time = record.get("deadline_time")
    if deadline_time is not None:
        if not isinstance(deadline_time, str):
            errors.append("Field 'deadline_time' must be HH:MM or null.")
        else:
            t_clean = deadline_time.strip()
            try:
                datetime.strptime(t_clean, "%H:%M")
            except ValueError:
                errors.append(f"Invalid deadline_time '{deadline_time}'. Expected HH:MM (24-hour) or null.")

    _validate_country_codes(record.get("eligible_citizenships"), "eligible_citizenships", errors)
    _validate_country_codes(record.get("excluded_citizenships"), "excluded_citizenships", errors)
    _validate_country_codes(record.get("eligible_residences"), "eligible_residences", errors)
    _validate_country_codes(record.get("excluded_residences"), "excluded_residences", errors)
    _validate_country_codes(record.get("study_destinations"), "study_destinations", errors)

    for scope_field in ("citizenship_scope", "residence_scope", "destination_scope"):
        if scope_field in record and record[scope_field] is not None:
            if str(record[scope_field]).strip().lower() not in ("all", "specific"):
                errors.append(f"Field '{scope_field}' must be 'all' or 'specific'.")

    eligible_states = record.get("eligible_states")
    if eligible_states is not None:
        if not isinstance(eligible_states, list) or not eligible_states or not all(
            _is_non_empty_str(state) for state in eligible_states
        ):
            errors.append("Field 'eligible_states' must be a non-empty list of state/region names or 'All India'.")
    else:
        # Allowed only for non-IN global records; require non-empty list if India
        if normalize_country_code(str(provider_country_raw)) == "IN":
            errors.append("Field 'eligible_states' must be a non-empty list of state names or 'All India'.")

    max_income = record.get("max_family_income")
    if max_income is not None:
        income_dec = _to_decimal(max_income)
        if income_dec is None or income_dec < 0:
            errors.append("Field 'max_family_income' must be null or a non-negative number.")

    for amt_field in ("award_amount_min", "award_amount_max"):
        if record.get(amt_field) is not None:
            amt_dec = _to_decimal(record.get(amt_field))
            if amt_dec is None or amt_dec < 0:
                errors.append(f"Field '{amt_field}' must be null or a non-negative number.")

    inclusive = record.get("income_limit_inclusive")
    if inclusive is not None and inclusive not in (0, 1, True, False):
        errors.append("Field 'income_limit_inclusive' must be null, 0, 1, true, or false.")

    if not _is_valid_https_url(record.get("official_application_url")):
        errors.append("Field 'official_application_url' must be a valid https:// URL.")
    if not _is_valid_https_url(record.get("official_source_url")):
        errors.append("Field 'official_source_url' must be a valid https:// URL.")

    sources = record.get("sources")
    if sources is not None:
        if not isinstance(sources, list):
            errors.append("Field 'sources' must be a list of source objects.")
        else:
            for idx, src in enumerate(sources):
                if not isinstance(src, dict) or not _is_valid_https_url(src.get("url")):
                    errors.append(f"sources[{idx}] must be an object with a valid https:// 'url'.")

    status = (record.get("application_status") or "").strip()
    if status not in ALLOWED_STATUSES:
        errors.append(
            f"Invalid application_status '{status}'. Must be one of: {', '.join(sorted(ALLOWED_STATUSES))}."
        )

    rec_status = record.get("record_status")
    if rec_status is not None:
        rec_status_clean = str(rec_status).strip().lower()
        if rec_status_clean not in RECORD_STATUSES:
            errors.append(
                f"Invalid record_status '{rec_status}'. Must be one of: {', '.join(sorted(RECORD_STATUSES))}."
            )
        elif rec_status_clean == "verified_open" and status != "open":
            errors.append("record_status 'verified_open' requires application_status='open'.")

    open_raw = record.get("application_open_date")
    deadline_raw = record.get("application_deadline")
    open_date = None
    deadline_date = None

    if open_raw is not None:
        open_date = _parse_iso_date(open_raw)
        if open_date is None:
            errors.append(f"Invalid application_open_date '{open_raw}'. Expected YYYY-MM-DD or null.")

    if deadline_raw is not None:
        deadline_date = _parse_iso_date(deadline_raw)
        if deadline_date is None:
            errors.append(f"Invalid application_deadline '{deadline_raw}'. Expected YYYY-MM-DD or null.")

    if open_date is not None and deadline_date is not None and open_date > deadline_date:
        errors.append(
            f"Invalid date ordering: application_open_date ({open_date}) is after application_deadline ({deadline_date})."
        )

    last_verified_raw = (record.get("last_verified") or "").strip()
    if last_verified_raw and _parse_iso_date(last_verified_raw) is None:
        if last_verified_raw.casefold() not in {"not verified", "not independently verified"}:
            errors.append(
                f"Invalid last_verified '{last_verified_raw}'. Expected YYYY-MM-DD or 'Not verified'."
            )
        else:
            warnings.append("Record does not have a verified ISO date in last_verified.")

    # Guard against promoting unverified or stale dates to open/upcoming.
    if status == "open":
        if deadline_date is None:
            errors.append("Status 'open' requires a verified application_deadline (YYYY-MM-DD).")
        elif deadline_date < ref_date:
            errors.append(
                f"Stale 'open' status: application_deadline ({deadline_date}) is before {ref_date}."
            )
    elif status == "upcoming":
        if open_date is None and deadline_date is None:
            errors.append("Status 'upcoming' requires a verified application_open_date or application_deadline.")
        elif deadline_date is not None and deadline_date < ref_date:
            errors.append(
                f"Stale 'upcoming' status: application_deadline ({deadline_date}) is before {ref_date}."
            )
    elif status == "date_unverified":
        if deadline_date is not None:
            warnings.append(
                f"Deadline {deadline_date} is present, but status is 'date_unverified' (must not be shown as confirmed open)."
            )

    rules = record.get("rules")
    if not isinstance(rules, list) or not rules:
        errors.append("Field 'rules' must be a non-empty list of structured rule objects.")
    else:
        for idx, rule in enumerate(rules):
            errors.extend(validate_rule(rule, idx))

    return errors, warnings


def validate_catalogue(records, reference_date=None):
    """Validate an entire list of scholarship records."""
    if not isinstance(records, list):
        return {
            "total": 0,
            "valid_records": [],
            "rejected_records": [{"index": 0, "scheme_code": None, "errors": ["Catalogue JSON root must be a list."]}],
            "warnings": [],
        }

    seen_codes = set()
    seen_name_providers = set()
    valid_records = []
    rejected_records = []
    all_warnings = []

    for index, record in enumerate(records):
        code = record.get("scheme_code") if isinstance(record, dict) else None
        errors, warnings = validate_record(
            record, index, seen_codes, seen_name_providers, reference_date=reference_date
        )
        if warnings:
            all_warnings.append({"scheme_code": code, "warnings": warnings})
        if errors:
            rejected_records.append({
                "index": index,
                "scheme_code": code,
                "name": record.get("name") if isinstance(record, dict) else None,
                "errors": errors,
            })
        else:
            valid_records.append(record)

    return {
        "total": len(records),
        "valid_records": valid_records,
        "rejected_records": rejected_records,
        "warnings": all_warnings,
    }


def backup_database(db_path=None, backup_dir=None):
    """Create a timestamped SQLite backup before modifying an existing database."""
    target = Path(db_path) if db_path else database_path()
    if not target.exists() or target.stat().st_size == 0:
        return None

    backups = Path(backup_dir) if backup_dir else target.parent / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_file = backups / f"{target.stem}_{timestamp}.db"
    counter = 1
    while backup_file.exists():
        backup_file = backups / f"{target.stem}_{timestamp}_{counter}.db"
        counter += 1

    source_conn = sqlite3.connect(target)
    dest_conn = sqlite3.connect(backup_file)
    try:
        source_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        source_conn.close()

    return backup_file


def _serialize_record(record):
    """Convert a validated JSON catalogue record into SQLite column values + normalized relation sets."""
    inclusive = record.get("income_limit_inclusive")
    if inclusive is not None:
        inclusive = 1 if bool(inclusive) else 0

    provider_country = normalize_country_code(str(record.get("provider_country") or "IN")) or "IN"
    provider_type = (record.get("provider_type") or infer_provider_type(record.get("provider"))).strip().lower()
    award_currency = normalize_currency_code(str(record.get("award_currency") or "INR")) or "INR"
    financial_currency = normalize_currency_code(str(record.get("financial_currency") or award_currency)) or award_currency
    app_status = record["application_status"].strip().lower()
    is_archived_flag = 1 if (bool(record.get("is_archived")) or str(record.get("record_status") or "").strip().lower() == "archived") else 0
    rec_status = (record.get("record_status") or RECORD_STATUS_FROM_APPLICATION.get(app_status, "date_unverified")).strip().lower()
    if is_archived_flag:
        rec_status = "archived"
        app_status = "date_unverified"
    elif app_status == "open" and rec_status not in ("verified_open", "draft", "under_review", "needs_review"):
        rec_status = "verified_open"

    ver_level = (
        "archived"
        if is_archived_flag
        else (
            str(record.get("verification_level")).strip().lower()
            if record.get("verification_level")
            else (
                "officially_verified"
                if rec_status == "verified_open"
                else ("closed" if app_status == "closed" else "date_unverified")
            )
        )
    )

    eligible_states = record.get("eligible_states") or ["International"]
    study_modes = record.get("study_modes") or ["regular"]

    row_dict = {
        "scheme_code": record["scheme_code"].strip(),
        "name": record["name"].strip(),
        "provider": record["provider"].strip(),
        "provider_country": provider_country,
        "provider_type": provider_type,
        "description": record["description"].strip(),
        "education_levels": json.dumps([lvl.strip().casefold() for lvl in record["education_levels"]], ensure_ascii=False),
        "eligible_states": json.dumps([state.strip() for state in eligible_states], ensure_ascii=False),
        "eligible_courses": record["eligible_courses"].strip(),
        "study_modes": json.dumps([m.strip().casefold() for m in study_modes], ensure_ascii=False),
        "amount": record["amount"].strip(),
        "award_amount_min": record.get("award_amount_min"),
        "award_amount_max": record.get("award_amount_max"),
        "award_currency": award_currency,
        "award_period": (record.get("award_period") or "per_year").strip().lower(),
        "funding_type": (record.get("funding_type") or "varies").strip().lower(),
        "tuition_coverage": (record.get("tuition_coverage") or "").strip(),
        "living_allowance": (record.get("living_allowance") or "").strip(),
        "travel_allowance": (record.get("travel_allowance") or "").strip(),
        "other_benefits": (record.get("other_benefits") or "").strip(),
        "min_age": record.get("min_age"),
        "max_age": record.get("max_age"),
        "verification_level": ver_level,
        "is_archived": is_archived_flag,
        "income_limit_text": record["income_limit_text"].strip(),
        "max_family_income": record.get("max_family_income"),
        "income_limit_inclusive": inclusive,
        "financial_currency": financial_currency,
        "financial_period": (record.get("financial_period") or "per_year").strip().lower(),
        "academic_grading_scale": (record.get("academic_grading_scale") or "percentage_100").strip().lower(),
        "application_open_date": record.get("application_open_date"),
        "application_deadline": record.get("application_deadline"),
        "deadline_time": record.get("deadline_time").strip() if isinstance(record.get("deadline_time"), str) and record.get("deadline_time").strip() else None,
        "deadline_timezone": (record.get("deadline_timezone") or "Asia/Kolkata").strip(),
        "academic_cycle": (record.get("academic_cycle") or "").strip(),
        "application_status": APPLICATION_STATUS_FROM_RECORD.get(rec_status, app_status) if rec_status in ("verified_open", "upcoming", "closed", "expired", "archived") else app_status,
        "record_status": rec_status,
        "citizenship_scope": (record.get("citizenship_scope") or "specific").strip().lower(),
        "residence_scope": (record.get("residence_scope") or "specific").strip().lower(),
        "destination_scope": (record.get("destination_scope") or "specific").strip().lower(),
        "official_application_url": record["official_application_url"].strip(),
        "official_source_url": record["official_source_url"].strip(),
        "last_verified": record["last_verified"].strip(),
        "eligibility_rules": record["eligibility_rules"].strip(),
        "exceptions": (record.get("exceptions") or "").strip(),
        "verification_notes": (record.get("verification_notes") or "").strip(),
        "rules_json": json.dumps(record["rules"], ensure_ascii=False),
        "required_documents_json": json.dumps(record.get("required_documents") or [], ensure_ascii=False),
    }

    citizenships = [normalize_country_code(str(c)) for c in (record.get("eligible_citizenships") or [])]
    excluded_cit = [normalize_country_code(str(c)) for c in (record.get("excluded_citizenships") or [])]
    residences = [normalize_country_code(str(c)) for c in (record.get("eligible_residences") or [])]
    excluded_res = [normalize_country_code(str(c)) for c in (record.get("excluded_residences") or [])]
    destinations = [normalize_country_code(str(c)) for c in (record.get("study_destinations") or ([provider_country] if row_dict["destination_scope"] == "specific" else []))]

    sources = list(record.get("sources") or [])
    if not sources:
        sources = [{
            "url": row_dict["official_source_url"],
            "label": "Official Source",
            "type": "official_guideline",
            "is_primary": True,
        }]

    relations = {
        "eligible_citizenships": [c for c in citizenships if c],
        "excluded_citizenships": [c for c in excluded_cit if c],
        "eligible_residences": [c for c in residences if c],
        "excluded_residences": [c for c in excluded_res if c],
        "study_destinations": [c for c in destinations if c],
        "sources": sources,
    }
    return row_dict, relations


UPSERT_COLUMNS = (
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
    "is_archived",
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
    "official_application_url",
    "official_source_url",
    "last_verified",
    "eligibility_rules",
    "exceptions",
    "verification_notes",
    "rules_json",
    "required_documents_json",
)


def sync_scholarship_relations(connection, scholarship_id, relations):
    """Idempotently replace normalized country and source rows for a scholarship."""
    connection.execute(
        "DELETE FROM scholarship_citizenship_eligibility WHERE scholarship_id = ?",
        (scholarship_id,),
    )
    for code in relations["eligible_citizenships"]:
        connection.execute(
            "INSERT OR IGNORE INTO scholarship_citizenship_eligibility (scholarship_id, country_code, rule_type) VALUES (?, ?, 'include')",
            (scholarship_id, code),
        )
    for code in relations["excluded_citizenships"]:
        connection.execute(
            "INSERT OR REPLACE INTO scholarship_citizenship_eligibility (scholarship_id, country_code, rule_type) VALUES (?, ?, 'exclude')",
            (scholarship_id, code),
        )

    connection.execute(
        "DELETE FROM scholarship_residence_eligibility WHERE scholarship_id = ?",
        (scholarship_id,),
    )
    for code in relations["eligible_residences"]:
        connection.execute(
            "INSERT OR IGNORE INTO scholarship_residence_eligibility (scholarship_id, country_code, rule_type) VALUES (?, ?, 'include')",
            (scholarship_id, code),
        )
    for code in relations["excluded_residences"]:
        connection.execute(
            "INSERT OR REPLACE INTO scholarship_residence_eligibility (scholarship_id, country_code, rule_type) VALUES (?, ?, 'exclude')",
            (scholarship_id, code),
        )

    connection.execute(
        "DELETE FROM scholarship_destination_eligibility WHERE scholarship_id = ?",
        (scholarship_id,),
    )
    for code in relations["study_destinations"]:
        connection.execute(
            "INSERT OR IGNORE INTO scholarship_destination_eligibility (scholarship_id, country_code) VALUES (?, ?)",
            (scholarship_id, code),
        )

    connection.execute(
        "DELETE FROM scholarship_sources WHERE scholarship_id = ?",
        (scholarship_id,),
    )
    for idx, src in enumerate(relations["sources"]):
        url = str(src.get("url") or "").strip()
        if not url:
            continue
        connection.execute(
            """
            INSERT OR IGNORE INTO scholarship_sources (
                scholarship_id, source_url, source_label, source_type, is_primary
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                scholarship_id,
                url,
                str(src.get("label") or "Official Source")[:120],
                str(src.get("type") or "official_guideline")[:60],
                1 if (src.get("is_primary", idx == 0)) else 0,
            ),
        )


def _row_matches_serialized(row, serialized, relations, conn):
    row_keys = set(row.keys())
    for col in UPSERT_COLUMNS:
        if col not in row_keys:
            return False
        existing_val = row[col]
        new_val = serialized[col]
        if col in ("max_family_income", "award_amount_min", "award_amount_max") and existing_val is not None and new_val is not None:
            if float(existing_val) != float(new_val):
                return False
        elif existing_val != new_val:
            return False

    sid = row["id"]
    cur_cit_inc = sorted(
        r[0] for r in conn.execute(
            "SELECT country_code FROM scholarship_citizenship_eligibility WHERE scholarship_id = ? AND rule_type = 'include'",
            (sid,),
        ).fetchall()
    )
    if cur_cit_inc != sorted(relations["eligible_citizenships"]):
        return False
    cur_res_inc = sorted(
        r[0] for r in conn.execute(
            "SELECT country_code FROM scholarship_residence_eligibility WHERE scholarship_id = ? AND rule_type = 'include'",
            (sid,),
        ).fetchall()
    )
    if cur_res_inc != sorted(relations["eligible_residences"]):
        return False
    cur_cit_exc = sorted(
        r[0] for r in conn.execute(
            "SELECT country_code FROM scholarship_citizenship_eligibility WHERE scholarship_id = ? AND rule_type = 'exclude'",
            (sid,),
        ).fetchall()
    )
    if cur_cit_exc != sorted(relations["excluded_citizenships"]):
        return False
    cur_res_exc = sorted(
        r[0] for r in conn.execute(
            "SELECT country_code FROM scholarship_residence_eligibility WHERE scholarship_id = ? AND rule_type = 'exclude'",
            (sid,),
        ).fetchall()
    )
    if cur_res_exc != sorted(relations["excluded_residences"]):
        return False
    cur_dest = sorted(
        r[0] for r in conn.execute(
            "SELECT country_code FROM scholarship_destination_eligibility WHERE scholarship_id = ?",
            (sid,),
        ).fetchall()
    )
    if cur_dest != sorted(relations["study_destinations"]):
        return False
    cur_sources = [
        (r["source_url"], r["source_label"], r["source_type"], bool(r["is_primary"]))
        for r in conn.execute(
            "SELECT source_url, source_label, source_type, is_primary FROM scholarship_sources WHERE scholarship_id = ? ORDER BY is_primary DESC, id ASC",
            (sid,),
        ).fetchall()
    ]
    expected_sources = [
        (
            str(s.get("url") or "").strip(),
            str(s.get("label") or "Official Source")[:120],
            str(s.get("type") or "official_guideline")[:60],
            bool(s.get("is_primary", idx == 0)),
        )
        for idx, s in enumerate(relations["sources"])
        if str(s.get("url") or "").strip()
    ]
    if cur_sources != expected_sources:
        return False
    return True


def _split_csv_list(raw_val):
    if not raw_val or not str(raw_val).strip():
        return []
    text = str(raw_val).strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except ValueError:
            pass
    sep = ";" if ";" in text else ","
    return [part.strip() for part in text.split(sep) if part.strip()]


def _parse_csv_bool(raw_val, default=None):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    cleaned = str(raw_val).strip().lower()
    if cleaned in ("1", "true", "yes"):
        return True
    if cleaned in ("0", "false", "no"):
        return False
    return raw_val


def _parse_csv_json_array(raw_val, col_name, row_num, scheme_code, default=None):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    text = str(raw_val).strip()
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"CSV row {row_num} ({scheme_code or 'unknown'}): malformed JSON in '{col_name}': {exc}") from exc
    if not isinstance(parsed, list):
        raise ValueError(f"CSV row {row_num} ({scheme_code or 'unknown'}): '{col_name}' must be a JSON array.")
    return parsed


CSV_CANONICAL_COLUMNS = [
    "scheme_code", "name", "provider", "provider_country", "provider_type",
    "description", "education_levels", "eligible_states", "eligible_courses",
    "study_modes", "amount", "award_amount_min", "award_amount_max",
    "award_currency", "award_period", "funding_type", "tuition_coverage",
    "living_allowance", "travel_allowance", "other_benefits", "min_age", "max_age",
    "income_limit_text", "max_family_income", "income_limit_inclusive",
    "financial_currency", "financial_period", "academic_grading_scale",
    "application_open_date", "application_deadline", "deadline_time",
    "deadline_timezone", "academic_cycle", "application_status", "record_status",
    "verification_level", "is_archived", "citizenship_scope", "residence_scope",
    "destination_scope", "eligible_citizenships", "excluded_citizenships",
    "eligible_residences", "excluded_residences", "study_destinations",
    "official_application_url", "official_source_url", "last_verified",
    "eligibility_rules", "exceptions", "verification_notes",
    "rules_json", "required_documents_json", "sources_json",
]


def load_records_from_csv(csv_path):
    """Parse a CSV scholarship catalogue file into canonical record dicts without data loss."""
    path = Path(csv_path)
    records = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_num, row in enumerate(reader, start=2):
            if not row or not any((v or "").strip() for v in row.values()):
                continue
            scheme_code = (row.get("scheme_code") or "").strip()

            parsed_rules = _parse_csv_json_array(row.get("rules_json"), "rules_json", row_num, scheme_code, default=None)
            if parsed_rules is not None:
                rules = parsed_rules
            else:
                rules = [{
                    "type": "manual",
                    "label": "Official eligibility review",
                    "detail": (row.get("eligibility_rules") or "Verify eligibility on official portal.").strip(),
                }]

            parsed_docs = _parse_csv_json_array(
                row.get("required_documents_json"), "required_documents_json", row_num, scheme_code, default=None
            )
            parsed_sources = _parse_csv_json_array(
                row.get("sources_json"), "sources_json", row_num, scheme_code, default=None
            )

            def _opt_num(col):
                val = (row.get(col) or "").strip()
                if not val:
                    return None
                try:
                    num = float(val)
                    return int(num) if num.is_integer() and col in ("max_family_income", "award_amount_min", "award_amount_max", "min_age", "max_age") else num
                except ValueError:
                    return val

            award_currency = (row.get("award_currency") or "USD").strip().upper()
            award_period = (row.get("award_period") or "per_year").strip().lower()
            fin_currency = (row.get("financial_currency") or "").strip().upper() or award_currency
            fin_period = (row.get("financial_period") or "").strip().lower() or award_period
            grading_scale = (row.get("academic_grading_scale") or "").strip().lower() or "other"
            official_source_url = (row.get("official_source_url") or "").strip()

            if parsed_sources is not None:
                sources = parsed_sources
            elif official_source_url:
                sources = [{
                    "url": official_source_url,
                    "label": "Official Source",
                    "type": "official_guideline",
                    "is_primary": True,
                }]
            else:
                sources = []

            is_arch = bool(_parse_csv_bool(row.get("is_archived"), default=False))
            rec_status = (row.get("record_status") or ("archived" if is_arch else "date_unverified")).strip().lower()
            ver_level = (row.get("verification_level") or ("archived" if is_arch else "date_unverified")).strip().lower()

            rec = {
                "scheme_code": scheme_code,
                "name": (row.get("name") or "").strip(),
                "provider": (row.get("provider") or "").strip(),
                "provider_country": (row.get("provider_country") or "IN").strip().upper(),
                "provider_type": (row.get("provider_type") or "other").strip().lower(),
                "description": (row.get("description") or "").strip(),
                "education_levels": _split_csv_list(row.get("education_levels") or "undergraduate"),
                "eligible_states": _split_csv_list(row.get("eligible_states") or "International"),
                "eligible_courses": (row.get("eligible_courses") or "All eligible fields").strip(),
                "study_modes": _split_csv_list(row.get("study_modes") or "regular"),
                "amount": (row.get("amount") or "See official guidelines").strip(),
                "award_amount_min": _opt_num("award_amount_min"),
                "award_amount_max": _opt_num("award_amount_max"),
                "award_currency": award_currency,
                "award_period": award_period,
                "funding_type": (row.get("funding_type") or "varies").strip().lower(),
                "tuition_coverage": (row.get("tuition_coverage") or "").strip(),
                "living_allowance": (row.get("living_allowance") or "").strip(),
                "travel_allowance": (row.get("travel_allowance") or "").strip(),
                "other_benefits": (row.get("other_benefits") or "").strip(),
                "min_age": _opt_num("min_age"),
                "max_age": _opt_num("max_age"),
                "income_limit_text": (row.get("income_limit_text") or "See official guidelines").strip(),
                "max_family_income": _opt_num("max_family_income"),
                "income_limit_inclusive": _parse_csv_bool(row.get("income_limit_inclusive"), default=None),
                "financial_currency": fin_currency,
                "financial_period": fin_period,
                "academic_grading_scale": grading_scale,
                "application_open_date": (row.get("application_open_date") or "").strip() or None,
                "application_deadline": (row.get("application_deadline") or "").strip() or None,
                "deadline_time": (row.get("deadline_time") or "").strip() or None,
                "deadline_timezone": (row.get("deadline_timezone") or "UTC").strip(),
                "academic_cycle": (row.get("academic_cycle") or "").strip(),
                "application_status": (row.get("application_status") or "date_unverified").strip().lower(),
                "record_status": rec_status,
                "verification_level": ver_level,
                "is_archived": is_arch,
                "citizenship_scope": (row.get("citizenship_scope") or "all").strip().lower(),
                "residence_scope": (row.get("residence_scope") or "all").strip().lower(),
                "destination_scope": (row.get("destination_scope") or "specific").strip().lower(),
                "eligible_citizenships": _split_csv_list(row.get("eligible_citizenships")),
                "excluded_citizenships": _split_csv_list(row.get("excluded_citizenships")),
                "eligible_residences": _split_csv_list(row.get("eligible_residences")),
                "excluded_residences": _split_csv_list(row.get("excluded_residences")),
                "study_destinations": _split_csv_list(row.get("study_destinations")),
                "official_application_url": (row.get("official_application_url") or "").strip(),
                "official_source_url": official_source_url,
                "last_verified": (row.get("last_verified") or "Not independently verified").strip(),
                "eligibility_rules": (row.get("eligibility_rules") or "").strip(),
                "exceptions": (row.get("exceptions") or "").strip(),
                "verification_notes": (row.get("verification_notes") or "").strip(),
                "rules": rules,
                "sources": sources,
            }
            if parsed_docs is not None:
                rec["required_documents"] = parsed_docs
            records.append(rec)
    return records


def export_catalogue_csv(records):
    """Serialize validated scholarship records into a lossless portable CSV string."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_CANONICAL_COLUMNS)
    writer.writeheader()
    for rec in records:
        inc_val = rec.get("income_limit_inclusive")
        inc_str = "" if inc_val is None else ("true" if bool(inc_val) else "false")
        is_arch = bool(rec.get("is_archived")) or str(rec.get("record_status") or "").strip().lower() == "archived"
        writer.writerow({
            "scheme_code": rec.get("scheme_code", ""),
            "name": rec.get("name", ""),
            "provider": rec.get("provider", ""),
            "provider_country": rec.get("provider_country", "IN"),
            "provider_type": rec.get("provider_type", "other"),
            "description": rec.get("description", ""),
            "education_levels": ";".join(rec.get("education_levels") or []),
            "eligible_states": ";".join(rec.get("eligible_states") or []),
            "eligible_courses": rec.get("eligible_courses", ""),
            "study_modes": ";".join(rec.get("study_modes") or []),
            "amount": rec.get("amount", ""),
            "award_amount_min": "" if rec.get("award_amount_min") is None else rec.get("award_amount_min"),
            "award_amount_max": "" if rec.get("award_amount_max") is None else rec.get("award_amount_max"),
            "award_currency": rec.get("award_currency", "INR"),
            "award_period": rec.get("award_period", "per_year"),
            "funding_type": rec.get("funding_type", "varies"),
            "tuition_coverage": rec.get("tuition_coverage", ""),
            "living_allowance": rec.get("living_allowance", ""),
            "travel_allowance": rec.get("travel_allowance", ""),
            "other_benefits": rec.get("other_benefits", ""),
            "min_age": "" if rec.get("min_age") is None else rec.get("min_age"),
            "max_age": "" if rec.get("max_age") is None else rec.get("max_age"),
            "income_limit_text": rec.get("income_limit_text", ""),
            "max_family_income": "" if rec.get("max_family_income") is None else rec.get("max_family_income"),
            "income_limit_inclusive": inc_str,
            "financial_currency": rec.get("financial_currency") or rec.get("award_currency", "INR"),
            "financial_period": rec.get("financial_period") or rec.get("award_period", "per_year"),
            "academic_grading_scale": rec.get("academic_grading_scale") or "other",
            "application_open_date": rec.get("application_open_date") or "",
            "application_deadline": rec.get("application_deadline") or "",
            "deadline_time": rec.get("deadline_time") or "",
            "deadline_timezone": rec.get("deadline_timezone") or "Asia/Kolkata",
            "academic_cycle": rec.get("academic_cycle") or "",
            "application_status": rec.get("application_status", "date_unverified"),
            "record_status": "archived" if is_arch else rec.get("record_status", "date_unverified"),
            "verification_level": "archived" if is_arch else rec.get("verification_level", "date_unverified"),
            "is_archived": "true" if is_arch else "false",
            "citizenship_scope": rec.get("citizenship_scope", "specific"),
            "residence_scope": rec.get("residence_scope", "specific"),
            "destination_scope": rec.get("destination_scope", "specific"),
            "eligible_citizenships": ";".join(rec.get("eligible_citizenships") or []),
            "excluded_citizenships": ";".join(rec.get("excluded_citizenships") or []),
            "eligible_residences": ";".join(rec.get("eligible_residences") or []),
            "excluded_residences": ";".join(rec.get("excluded_residences") or []),
            "study_destinations": ";".join(rec.get("study_destinations") or []),
            "official_application_url": rec.get("official_application_url", ""),
            "official_source_url": rec.get("official_source_url", ""),
            "last_verified": rec.get("last_verified", ""),
            "eligibility_rules": rec.get("eligibility_rules", ""),
            "exceptions": rec.get("exceptions", ""),
            "verification_notes": rec.get("verification_notes", ""),
            "rules_json": json.dumps(rec.get("rules") or [], ensure_ascii=False),
            "required_documents_json": json.dumps(rec.get("required_documents") or [], ensure_ascii=False),
            "sources_json": json.dumps(rec.get("sources") or [], ensure_ascii=False),
        })
    return buf.getvalue()


def rollback_database(backup_path, db_path=None):
    """Safely restore a SQLite database from a verified backup file."""
    backup_file = Path(backup_path)
    if not backup_file.exists() or backup_file.stat().st_size == 0:
        raise FileNotFoundError(f"Backup file not found or empty: {backup_file}")

    check_conn = sqlite3.connect(backup_file)
    try:
        res = check_conn.execute("PRAGMA integrity_check").fetchone()
        if not res or res[0] != "ok":
            raise sqlite3.DatabaseError(f"Backup file failed integrity check: {res}")
    finally:
        check_conn.close()

    target = Path(db_path) if db_path else database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(backup_file)
    dst_conn = sqlite3.connect(target)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return target


def _summarize_records(records):
    by_category = {}
    by_region = {}
    by_country = {}
    by_status = {}
    currencies = set()
    destinations = set()
    confirmed_cross_border_count = 0
    manual_country_verification_count = 0
    active_count = 0
    archived_count = 0
    https_source_count = 0
    recorded_review_count = 0
    for rec in records:
        is_arch = bool(rec.get("is_archived")) or str(rec.get("record_status") or "").strip().lower() == "archived"
        if is_arch:
            archived_count += 1
            continue
        active_count += 1
        pt = (rec.get("provider_type") or "other").strip().lower()
        cc = (rec.get("provider_country") or "IN").strip().upper()
        reg = COUNTRY_REGION_BY_CODE.get(cc, "Other")
        st = (rec.get("application_status") or "date_unverified").strip().lower()
        by_category[pt] = by_category.get(pt, 0) + 1
        by_region[reg] = by_region.get(reg, 0) + 1
        by_country[cc] = by_country.get(cc, 0) + 1
        by_status[st] = by_status.get(st, 0) + 1
        if rec.get("award_currency"):
            currencies.add(str(rec["award_currency"]).strip().upper())
        for d in (rec.get("study_destinations") or []):
            destinations.add(str(d).strip().upper())
        src_url = (rec.get("official_source_url") or "").strip()
        if is_valid_https_source_url(src_url):
            https_source_count += 1
        if has_recorded_source_date_review(rec):
            recorded_review_count += 1
        cit_cls = classify_citizenship_eligibility(rec)
        if cit_cls["is_confirmed_cross_border"]:
            confirmed_cross_border_count += 1
        if cit_cls["requires_manual_country_verification"]:
            manual_country_verification_count += 1
    return {
        "total_records": len(records),
        "active_records": active_count,
        "archived_records": archived_count,
        "records_with_https_sources": https_source_count,
        "recorded_source_date_review_records": recorded_review_count,
        "independently_verified_records": recorded_review_count,
        "by_provider_category": by_category,
        "by_region": by_region,
        "by_provider_country": by_country,
        "study_destinations": sorted(destinations),
        "currencies_represented": sorted(currencies),
        "by_application_status": by_status,
        "confirmed_cross_border_scholarships": confirmed_cross_border_count,
        "manual_country_verification_scholarships": manual_country_verification_count,
        "accepting_international_students": confirmed_cross_border_count,
    }


def import_catalogue(
    catalogue_path=None,
    db_path=None,
    dry_run=False,
    reference_date=None,
    create_backup=True,
    file_format=None,
):
    """Validate and idempotently upsert the canonical JSON or CSV catalogue into SQLite."""
    source_path = Path(catalogue_path) if catalogue_path else DEFAULT_CATALOGUE_PATH
    fmt = (file_format or source_path.suffix.lstrip(".") or "json").strip().lower()
    if fmt == "csv":
        raw_records = load_records_from_csv(source_path)
    else:
        with source_path.open("r", encoding="utf-8") as handle:
            raw_records = json.load(handle)

    validation = validate_catalogue(raw_records, reference_date=reference_date)
    valid_records = validation["valid_records"]
    rejected = list(validation["rejected_records"])

    target_db = Path(db_path) if db_path else database_path()
    backup_path = None
    inserted = []
    updated = []
    unchanged = []

    if dry_run:
        if target_db.exists() and target_db.stat().st_size > 0:
            conn = sqlite3.connect(target_db)
            conn.row_factory = sqlite3.Row
            try:
                has_table = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'scholarships'"
                ).fetchone()
                has_cit_table = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'scholarship_citizenship_eligibility'"
                ).fetchone()
                for record in valid_records:
                    serialized, relations = _serialize_record(record)
                    if not has_table:
                        inserted.append(serialized["scheme_code"])
                        continue
                    existing = conn.execute(
                        "SELECT * FROM scholarships WHERE LOWER(scheme_code) = LOWER(?)",
                        (serialized["scheme_code"],),
                    ).fetchone()
                    if existing is None:
                        conflict = conn.execute(
                            "SELECT id, scheme_code FROM scholarships WHERE LOWER(name) = LOWER(?) AND LOWER(provider) = LOWER(?)",
                            (serialized["name"], serialized["provider"]),
                        ).fetchone()
                        if conflict is not None:
                            rejected.append({
                                "scheme_code": serialized["scheme_code"],
                                "name": serialized["name"],
                                "errors": [
                                    f"Conflicts with existing row id={conflict['id']} (scheme_code='{conflict['scheme_code']}') on (name, provider)."
                                ],
                            })
                        else:
                            inserted.append(serialized["scheme_code"])
                    elif has_cit_table and _row_matches_serialized(existing, serialized, relations, conn):
                        unchanged.append(serialized["scheme_code"])
                    else:
                        updated.append(serialized["scheme_code"])
            finally:
                conn.close()
        else:
            inserted = [record["scheme_code"].strip() for record in valid_records]

        return {
            "dry_run": True,
            "source_path": str(source_path),
            "database_path": str(target_db),
            "backup_path": None,
            "total_in_source": validation["total"],
            "valid_count": len(valid_records),
            "inserted": inserted,
            "updated": updated,
            "unchanged": unchanged,
            "rejected": rejected,
            "warnings": validation["warnings"],
        }

    # Live import: back up existing DB first, then run additive migration.
    if create_backup and target_db.exists() and target_db.stat().st_size > 0:
        backup_path = backup_database(target_db)

    if db_path is not None:
        import os
        previous = os.environ.get("SCHOLARGO_DATABASE")
        os.environ["SCHOLARGO_DATABASE"] = str(target_db)
        try:
            migrate()
            conn = get_db_connection()
        finally:
            if previous is None:
                os.environ.pop("SCHOLARGO_DATABASE", None)
            else:
                os.environ["SCHOLARGO_DATABASE"] = previous
    else:
        migrate()
        conn = get_db_connection()

    try:
        for record in valid_records:
            serialized, relations = _serialize_record(record)
            existing = conn.execute(
                "SELECT * FROM scholarships WHERE LOWER(scheme_code) = LOWER(?)",
                (serialized["scheme_code"],),
            ).fetchone()

            if existing is not None:
                # Preserve manual admin archival in DB across repeated imports unless canonical JSON explicitly archives
                if existing["is_archived"] == 1 and serialized["is_archived"] == 0:
                    last_arch = conn.execute(
                        """
                        SELECT action FROM scholarship_verification_history
                        WHERE scholarship_id = ? AND action IN ('archive', 'restore')
                        ORDER BY id DESC LIMIT 1
                        """,
                        (existing["id"],),
                    ).fetchone()
                    if last_arch and last_arch["action"] == "archive":
                        serialized["is_archived"] = 1
                        serialized["record_status"] = "archived"
                        serialized["verification_level"] = "archived"
                if _row_matches_serialized(existing, serialized, relations, conn):
                    unchanged.append(serialized["scheme_code"])
                    continue
                assignments = ", ".join(f"{col} = ?" for col in UPSERT_COLUMNS)
                values = [serialized[col] for col in UPSERT_COLUMNS]
                conn.execute(
                    f"UPDATE scholarships SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (*values, existing["id"]),
                )
                sync_scholarship_relations(conn, existing["id"], relations)
                conn.execute(
                    """
                    INSERT INTO scholarship_verification_history (
                        scholarship_id, scheme_code, action, previous_status, new_status,
                        academic_cycle, verification_notes
                    )
                    VALUES (?, ?, 'catalogue_import_update', ?, ?, ?, ?)
                    """,
                    (
                        existing["id"],
                        serialized["scheme_code"],
                        existing["record_status"] if "record_status" in existing.keys() else existing["application_status"],
                        serialized["record_status"],
                        serialized["academic_cycle"],
                        serialized["verification_notes"][:500],
                    ),
                )
                updated.append(serialized["scheme_code"])
            else:
                conflict = conn.execute(
                    "SELECT id, scheme_code FROM scholarships WHERE LOWER(name) = LOWER(?) AND LOWER(provider) = LOWER(?)",
                    (serialized["name"], serialized["provider"]),
                ).fetchone()
                if conflict is not None:
                    rejected.append({
                        "scheme_code": serialized["scheme_code"],
                        "name": serialized["name"],
                        "errors": [
                            f"Conflicts with existing row id={conflict['id']} (scheme_code='{conflict['scheme_code']}') on (name, provider)."
                        ],
                    })
                    continue

                cols_sql = ", ".join(UPSERT_COLUMNS)
                placeholders = ", ".join("?" for _ in UPSERT_COLUMNS)
                values = [serialized[col] for col in UPSERT_COLUMNS]
                cursor = conn.execute(
                    f"INSERT INTO scholarships ({cols_sql}) VALUES ({placeholders})",
                    values,
                )
                new_id = cursor.lastrowid
                sync_scholarship_relations(conn, new_id, relations)
                conn.execute(
                    """
                    INSERT INTO scholarship_verification_history (
                        scholarship_id, scheme_code, action, previous_status, new_status,
                        academic_cycle, verification_notes
                    )
                    VALUES (?, ?, 'catalogue_import_insert', '', ?, ?, ?)
                    """,
                    (
                        new_id,
                        serialized["scheme_code"],
                        serialized["record_status"],
                        serialized["academic_cycle"],
                        serialized["verification_notes"][:500],
                    ),
                )
                inserted.append(serialized["scheme_code"])

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        "dry_run": False,
        "source_path": str(source_path),
        "database_path": str(target_db),
        "backup_path": str(backup_path) if backup_path else None,
        "total_in_source": validation["total"],
        "valid_count": len(valid_records),
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "rejected": rejected,
        "warnings": validation["warnings"],
        "coverage_summary": _summarize_records(valid_records),
    }


def _print_report(report):
    mode = "DRY RUN" if report["dry_run"] else "IMPORT"
    print(f"=== ScholarGo Catalogue {mode} Report ===")
    print(f"Source:   {report['source_path']}")
    print(f"Database: {report['database_path']}")
    if report["backup_path"]:
        print(f"Backup:   {report['backup_path']}")
    print(
        f"Total: {report['total_in_source']} | "
        f"Inserted: {len(report['inserted'])} | "
        f"Updated: {len(report['updated'])} | "
        f"Unchanged: {len(report['unchanged'])} | "
        f"Rejected: {len(report['rejected'])}"
    )
    if report["warnings"]:
        print("\nWarnings:")
        for item in report["warnings"]:
            for warning in item["warnings"]:
                print(f"  - [{item['scheme_code']}] {warning}")
    if report["rejected"]:
        print("\nRejected records:")
        for item in report["rejected"]:
            print(f"  - [{item.get('scheme_code')}] {'; '.join(item['errors'])}")


def main():
    parser = argparse.ArgumentParser(
        description="Validate and idempotently import ScholarGo's canonical JSON scholarship catalogue."
    )
    parser.add_argument(
        "--file",
        default=str(DEFAULT_CATALOGUE_PATH),
        help="Path to the scholarship JSON catalogue (default: backend/data/scholarships.json).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report planned changes without modifying the database.",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Skip creating a pre-import SQLite backup.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "csv"),
        default=None,
        help="Source file format (auto-detected from extension if omitted).",
    )
    parser.add_argument(
        "--rollback",
        default=None,
        help="Restore the database from the specified SQLite backup file and exit.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output the full report as JSON.",
    )
    args = parser.parse_args()

    if args.rollback:
        restored = rollback_database(args.rollback)
        print(f"Database successfully restored from backup to: {restored}")
        return

    report = import_catalogue(
        catalogue_path=args.file,
        dry_run=args.dry_run,
        create_backup=not args.no_backup,
        file_format=args.format,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)

    if report["rejected"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
