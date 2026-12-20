from decimal import Decimal, InvalidOperation

from countries_data import (
    is_valid_timezone,
    normalize_country_code,
    normalize_currency_code,
)

EDUCATION_LEVELS = ("school", "undergraduate", "postgraduate", "diploma")
CATEGORIES = ("general", "sc", "st", "obc", "ebc", "dnt", "ews", "minority", "other")
GENDERS = ("female", "male", "other", "prefer_not_to_say")
CIRCUMSTANCES = (
    "orphan",
    "covid_bereaved",
    "martyr_ward",
    "critical_parental_condition",
    "none",
)
YES_NO_UNKNOWN = ("yes", "no", "unknown")
STUDY_MODES = ("regular", "distance")
GRADING_SCALES = (
    "percentage_100",
    "percentile_100",
    "cgpa_10",
    "gpa_4",
    "gate_1000",
    "letter_grade",
    "national_exam",
    "other",
)
INCOME_PERIODS = ("per_year", "per_month")
LANGUAGES = ("en", "hi")
STATES = (
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
)


class ValidationError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def _blank(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def _choice(data, field, allowed, label):
    value = data.get(field)
    if _blank(value):
        return None
    if not isinstance(value, str):
        raise ValidationError(f"Enter a valid {label}.")
    cleaned = value.strip().lower()
    if cleaned not in allowed:
        raise ValidationError(f"Enter a valid {label}.")
    return cleaned


def _number(data, field, label, minimum=None, maximum=None):
    value = data.get(field)
    if _blank(value):
        return None
    if isinstance(value, bool):
        raise ValidationError(f"Enter a valid {label}.")
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError):
        raise ValidationError(f"Enter a valid {label}.")
    if not number.is_finite():
        raise ValidationError(f"Enter a valid {label}.")
    if minimum is not None and number < minimum:
        raise ValidationError(f"Enter a valid {label}.")
    if maximum is not None and number > maximum:
        raise ValidationError(f"Enter a valid {label}.")
    return number


def _text(data, field, label, max_length):
    value = data.get(field)
    if _blank(value):
        return None
    if not isinstance(value, str):
        raise ValidationError(f"Enter a valid {label}.")
    cleaned = " ".join(value.split())
    if len(cleaned) > max_length:
        raise ValidationError(f"{label} is too long.")
    return cleaned


def _country_list(data, field, label, max_items=10):
    raw = data.get(field)
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, list):
        items = [str(item).strip() for item in raw if str(item).strip()]
    else:
        raise ValidationError(f"Enter valid {label}.")
    if len(items) > max_items:
        raise ValidationError(f"Too many countries listed for {label}.")
    codes = []
    for item in items:
        code = normalize_country_code(item)
        if not code:
            raise ValidationError(f"Invalid country code or name '{item}' in {label}.")
        if code not in codes:
            codes.append(code)
    return codes


def validate_profile(data):
    if not isinstance(data, dict):
        raise ValidationError("Send the student profile as JSON.")

    citizenship_countries = _country_list(data, "citizenship_countries", "citizenship countries")
    residence_raw = data.get("residence_country")
    residence_country = None
    if not _blank(residence_raw):
        residence_country = normalize_country_code(str(residence_raw))
        if not residence_country:
            raise ValidationError("Select a valid country of residence.")

    destination_countries = _country_list(data, "destination_countries", "study destination countries")

    citizen = _choice(data, "indian_citizen", ("yes", "no"), "citizenship answer")
    if citizen is None and citizenship_countries:
        citizen = "yes" if "IN" in citizenship_countries else "no"
    elif citizen is None and not citizenship_countries:
        raise ValidationError("Say whether you are an Indian citizen or select citizenship countries.")
    elif citizen == "yes" and not citizenship_countries:
        citizenship_countries = ["IN"]

    education = _choice(data, "education_level", EDUCATION_LEVELS, "education level")
    if education is None:
        raise ValidationError("Select an education level.")

    state_raw = _text(data, "state", "State", 80)
    state = None
    if residence_country and residence_country != "IN":
        state = state_raw
    else:
        if state_raw is None or state_raw.casefold() not in {item.casefold() for item in STATES}:
            raise ValidationError("Select a state or Union Territory.")
        state = next(item for item in STATES if item.casefold() == state_raw.casefold())

    current_class = _number(data, "current_class", "current class", 1, 12)
    if current_class is not None and current_class != current_class.to_integral_value():
        raise ValidationError("Enter a valid current class.")
    study_year = _number(data, "study_year", "year of study", 1, 8)
    if study_year is not None and study_year != study_year.to_integral_value():
        raise ValidationError("Enter a valid year of study.")

    income_currency = None
    if not _blank(data.get("income_currency")):
        income_currency = normalize_currency_code(str(data.get("income_currency")))
        if not income_currency:
            raise ValidationError("Select a valid ISO currency code.")

    tz_raw = data.get("timezone")
    tz_clean = None
    if not _blank(tz_raw):
        if not is_valid_timezone(str(tz_raw)):
            raise ValidationError("Select a valid IANA timezone.")
        tz_clean = str(tz_raw).strip()

    return {
        "indian_citizen": citizen,
        "citizenship_countries": citizenship_countries,
        "residence_country": residence_country or ("IN" if state else None),
        "destination_countries": destination_countries,
        "education_level": education,
        "state": state,
        "current_class": int(current_class) if current_class is not None else None,
        "study_year": int(study_year) if study_year is not None else None,
        "course": _text(data, "course", "Course", 120),
        "grading_scale": _choice(data, "grading_scale", GRADING_SCALES, "grading scale"),
        "percentage": _number(data, "percentage", "academic percentage", 0, 100),
        "board_percentile": _number(data, "board_percentile", "board percentile", 0, 100),
        "cgpa": _number(data, "cgpa", "CGPA", 0, 10),
        "gpa_value": _number(data, "gpa_value", "GPA (4.0 scale)", 0, 4),
        "grade_text": _text(data, "grade_text", "grade or exam result", 120),
        "gate_score": _number(data, "gate_score", "GATE score", 0, 1000),
        "family_income": _number(data, "family_income", "family income", 0, Decimal("100000000")),
        "income_amount": _number(data, "income_amount", "family income amount", 0, Decimal("1000000000")),
        "income_currency": income_currency,
        "income_period": _choice(data, "income_period", INCOME_PERIODS, "income period"),
        "category": _choice(data, "category", CATEGORIES, "category"),
        "gender": _choice(data, "gender", GENDERS, "gender"),
        "disability_percent": _number(data, "disability_percent", "disability percentage", 0, 100),
        "special_circumstance": _choice(data, "special_circumstance", CIRCUMSTANCES, "special circumstance"),
        "study_mode": _choice(data, "study_mode", STUDY_MODES, "mode of study"),
        "aicte_approved": _choice(data, "aicte_approved", YES_NO_UNKNOWN, "AICTE approval answer"),
        "notified_premier_institution": _choice(
            data, "notified_premier_institution", YES_NO_UNKNOWN, "institution answer"
        ),
        "other_scholarship": _choice(data, "other_scholarship", YES_NO_UNKNOWN, "other scholarship answer"),
        "gap_after_class12": _choice(data, "gap_after_class12", YES_NO_UNKNOWN, "gap year answer"),
        "age_at_admission": _number(data, "age_at_admission", "age at admission", 5, 80),
        "recognised_institution": _choice(
            data, "recognised_institution", YES_NO_UNKNOWN, "institution recognition answer"
        ),
        "already_has_pg": _choice(data, "already_has_pg", YES_NO_UNKNOWN, "previous degree answer"),
        "preferred_language": _choice(data, "preferred_language", LANGUAGES, "preferred language"),
        "timezone": tz_clean,
    }
