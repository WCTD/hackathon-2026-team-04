"""Deterministic scholarship matching (India + Global).

A percentage is never treated as a percentile, a rank, a 10-point CGPA, or a 4.0 GPA.
Different currencies are never auto-converted without an explicit rule.
Missing information is never silently treated as satisfying a requirement.
A failed recorded rule makes the result Not Eligible even when other facts are missing.
"""

from decimal import Decimal

from countries_data import COUNTRY_BY_CODE, normalize_country_code, normalize_currency_code

RESULT_LABELS = {
    "likely_match": "Likely Match",
    "potential_match": "Potential Match",
    "more_information_required": "More Information Required",
    "not_eligible": "Not Eligible",
}

RESULT_ORDER = {
    "likely_match": 0,
    "potential_match": 1,
    "more_information_required": 2,
    "not_eligible": 3,
}

STATUS_ORDER = {
    "open": 0,
    "verified_open": 0,
    "upcoming": 1,
    "date_unverified": 2,
    "needs_review": 2,
    "closed": 3,
    "expired": 3,
}

GUARANTEE_LINE = (
    "This is an eligibility check, not a selection decision. "
    "ScholarGo cannot guarantee that a scholarship will be awarded."
)


class Check:
    def __init__(self, state, label, detail):
        self.state = state
        self.label = label
        self.detail = detail

    def as_text(self):
        return f"{self.label}: {self.detail}"


def _satisfied(label, detail):
    return Check("satisfied", label, detail)


def _failed(label, detail):
    return Check("not_satisfied", label, detail)


def _missing(label, detail):
    return Check("missing", label, detail)


def _manual(label, detail):
    return Check("manual", label, detail)


def _money(value, currency="INR"):
    amount = Decimal(str(value))
    cur = normalize_currency_code(currency or "INR") or "INR"
    prefix = "Rs." if cur == "INR" else cur
    if amount == amount.to_integral_value():
        return f"{prefix} {int(amount):,}"
    return f"{prefix} {amount:,.2f}"


def _normalise_education(value):
    if value is None:
        return None
    text = " ".join(str(value).strip().casefold().replace("-", " ").split())
    aliases = {
        "ug": "undergraduate",
        "btech": "undergraduate",
        "b tech": "undergraduate",
        "b.tech": "undergraduate",
        "be": "undergraduate",
        "b.e.": "undergraduate",
        "pg": "postgraduate",
        "mtech": "postgraduate",
        "m tech": "postgraduate",
        "m.tech": "postgraduate",
        "class 9": "school",
        "class 10": "school",
        "class 11": "school",
        "class 12": "school",
    }
    return aliases.get(text, text)


def _normalise_state(value):
    if value is None:
        return None
    text = " ".join(str(value).strip().casefold().replace(".", "").split())
    aliases = {
        "up": "uttar pradesh",
        "uttar pradesh": "uttar pradesh",
        "orissa": "odisha",
        "nct of delhi": "delhi",
        "new delhi": "delhi",
        "jammu & kashmir": "jammu and kashmir",
    }
    return aliases.get(text, text)


def _decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except Exception:
        return None
    return result if result.is_finite() else None


def _profile_citizenships(profile):
    raw_list = profile.get("citizenship_countries")
    codes = []
    if isinstance(raw_list, (list, tuple)):
        for item in raw_list:
            code = normalize_country_code(str(item))
            if code and code not in codes:
                codes.append(code)
    if not codes and profile.get("indian_citizen") == "yes":
        codes.append("IN")
    return codes


def _profile_residence(profile):
    res = normalize_country_code(str(profile.get("residence_country") or ""))
    if res:
        return res
    if profile.get("state") and _normalise_state(profile.get("state")) != "other":
        # Existing India-only profile flows set an Indian state/UT without explicit residence_country
        if profile.get("residence_country") is None:
            return "IN"
    return None


def _profile_destinations(profile):
    raw_list = profile.get("destination_countries")
    codes = []
    if isinstance(raw_list, (list, tuple)):
        for item in raw_list:
            code = normalize_country_code(str(item))
            if code and code not in codes:
                codes.append(code)
    return codes


def _format_country_list(codes):
    names = []
    for c in codes:
        norm = normalize_country_code(str(c))
        if norm and norm in COUNTRY_BY_CODE:
            names.append(f"{COUNTRY_BY_CODE[norm]} ({norm})")
        else:
            names.append(str(c))
    return ", ".join(names)


def _rule_citizen(rule, profile):
    label = "Indian citizenship"
    value = profile.get("indian_citizen")
    if value is None or value == "unknown":
        cits = _profile_citizenships(profile)
        if cits:
            value = "yes" if "IN" in cits else "no"
    if value is None or value == "unknown":
        return _missing(label, "Confirm whether you are an Indian citizen so this requirement can be checked.")
    if value == "yes":
        return _satisfied(label, "You confirmed that you are an Indian citizen.")
    return _failed(label, "You indicated that you are not an Indian citizen; this scheme is recorded for Indian citizens.")


def _rule_citizenship_in(rule, profile):
    label = "Eligible citizenship"
    scope = str(rule.get("scope") or "specific").strip().lower()
    allowed = [normalize_country_code(str(c)) for c in (rule.get("countries") or []) if normalize_country_code(str(c))]
    excluded = [normalize_country_code(str(c)) for c in (rule.get("excluded") or []) if normalize_country_code(str(c))]
    student_cits = _profile_citizenships(profile)
    explicit_non_indian = profile.get("indian_citizen") == "no"

    if not student_cits:
        if explicit_non_indian and allowed == ["IN"]:
            return _failed(label, "You indicated you are not an Indian citizen; this scheme requires citizenship of India (IN).")
        if scope == "all" and not excluded:
            return _satisfied(label, "Open to all citizenships.")
        return _missing(label, "Provide your citizenship country so international citizenship eligibility can be checked.")

    if any(c in excluded for c in student_cits):
        return _failed(label, f"Your citizenship ({_format_country_list(student_cits)}) is excluded by this scheme.")

    if scope == "all":
        return _satisfied(label, f"Your citizenship ({_format_country_list(student_cits)}) is eligible (open globally).")

    if not allowed:
        return _manual(label, "Eligible citizenship countries are not recorded in machine-readable form.")

    matched = [c for c in student_cits if c in allowed]
    if matched:
        return _satisfied(label, f"Your citizenship ({_format_country_list(matched)}) is in the eligible list.")
    return _failed(label, f"Requires citizenship of {_format_country_list(allowed)}; your profile lists {_format_country_list(student_cits)}.")


def _rule_residence_in(rule, profile):
    label = "Country of residence"
    scope = str(rule.get("scope") or "specific").strip().lower()
    allowed = [normalize_country_code(str(c)) for c in (rule.get("countries") or []) if normalize_country_code(str(c))]
    excluded = [normalize_country_code(str(c)) for c in (rule.get("excluded") or []) if normalize_country_code(str(c))]
    res = _profile_residence(profile)

    if not res:
        if scope == "all" and not excluded:
            return _satisfied(label, "No country of residence restriction is recorded.")
        return _missing(label, "Provide your current country of residence so residence eligibility can be checked.")

    if res in excluded:
        return _failed(label, f"Residence in {_format_country_list([res])} is excluded for this scheme.")

    if scope == "all":
        return _satisfied(label, f"Your residence ({_format_country_list([res])}) is eligible.")

    if not allowed:
        return _manual(label, "Eligible residence countries are not recorded in machine-readable form.")

    if res in allowed:
        return _satisfied(label, f"Your country of residence ({_format_country_list([res])}) is eligible.")
    return _failed(label, f"Requires residence in {_format_country_list(allowed)}; your profile lists {_format_country_list([res])}.")


def _rule_destination_in(rule, profile):
    label = "Study destination"
    scope = str(rule.get("scope") or "specific").strip().lower()
    allowed = [normalize_country_code(str(c)) for c in (rule.get("countries") or []) if normalize_country_code(str(c))]
    dests = _profile_destinations(profile)

    if not dests:
        if scope == "all":
            return _satisfied(label, "Valid across all recorded study destinations.")
        return _missing(label, "Select your intended study destination country to confirm destination eligibility.")

    if scope == "all":
        return _satisfied(label, f"Intended destination ({_format_country_list(dests)}) is covered.")

    if not allowed:
        return _manual(label, "Eligible study destinations are not recorded in machine-readable form.")

    matched = [c for c in dests if c in allowed]
    if matched:
        return _satisfied(label, f"Study destination {_format_country_list(matched)} matches this scholarship.")
    return _failed(label, f"This scholarship supports study in {_format_country_list(allowed)}, which does not match your destinations ({_format_country_list(dests)}).")


def _rule_education(rule, profile):
    label = "Education level"
    level = _normalise_education(profile.get("education_level"))
    levels = [_normalise_education(item) for item in rule.get("levels", [])]
    if not levels:
        return _manual(label, "The catalogue record does not list machine-readable education levels.")
    if not level:
        return _missing(label, "Enter your current education level. This scheme records: " + ", ".join(map(str, rule["levels"])) + ".")
    if level in levels:
        return _satisfied(label, f"Your education level ({level}) is recorded for this scheme.")
    return _failed(label, "Your education level is not one of the levels recorded for this scheme: " + ", ".join(map(str, rule["levels"])) + ".")


def _rule_state(rule, profile):
    label = "State of residence"
    states = rule.get("states", [])
    student_state = _normalise_state(profile.get("state"))
    res_country = _profile_residence(profile)
    # If student explicitly lives outside India, don't ask for an Indian state; residence check handles non-IN
    if res_country and res_country != "IN":
        normalised_states = [_normalise_state(item) for item in states]
        if "all india" in normalised_states:
            return _failed(label, f"This scheme requires residence in India; your residence is {_format_country_list([res_country])}.")
        return _failed(label, f"This scheme is restricted to Indian states ({', '.join(map(str, states))}).")
    if not states:
        return _manual(label, "The catalogue record does not list machine-readable eligible states.")
    if not student_state:
        return _missing(label, "Enter your state or Union Territory so the state requirement can be checked.")
    normalised_states = [_normalise_state(item) for item in states]
    if "all india" in normalised_states:
        return _satisfied(label, f"This scheme is recorded for All India, so {profile.get('state')} is covered.")
    if student_state in normalised_states:
        return _satisfied(label, f"{profile.get('state')} is recorded as an eligible state.")
    return _failed(label, f"{profile.get('state')} is not in the eligible states recorded for this scheme ({', '.join(map(str, states))}).")


def _rule_school_class(rule, profile):
    if profile.get("education_level") != "school":
        return None
    label = "Current class"
    current = profile.get("current_class")
    if current is None:
        return _missing(label, f"Enter your class. This scheme records classes {rule['min']} to {rule['max']}.")
    if rule["min"] <= current <= rule["max"]:
        return _satisfied(label, f"Class {current} is inside the recorded range of {rule['min']} to {rule['max']}.")
    return _failed(
        label,
        f"Class {current} is outside the recorded range of {rule['min']} to {rule['max']}.",
    )


def _rule_study_year(rule, profile):
    level = profile.get("education_level")
    policy = rule.get("by_education", {}).get(level, rule)
    if "accept" not in policy:
        return None
    label = "Year of study"
    year = profile.get("study_year")
    if year is None:
        return _missing(label, "Enter your year of study so this rule can be checked.")
    if year in policy.get("accept", []):
        return _satisfied(label, f"Year {year} is recorded as eligible.")
    if year in policy.get("manual", []):
        return _manual(label, policy.get("manual_detail", "This year of study needs a manual check."))
    return _failed(label, policy.get("fail_detail", f"Year {year} is not recorded as eligible."))


def _rule_percentage(rule, profile):
    label = rule.get("label", "Academic percentage")
    score = _decimal(profile.get("percentage"))
    minimum = _decimal(rule.get("minimum"))
    if minimum is None:
        return _manual(label, "The catalogue's percentage threshold is missing or invalid.")
    if score is None:
        if any(profile.get(alt) is not None for alt in ("cgpa", "gpa_value", "board_percentile", "grade_text")):
            return _manual(
                label,
                f"You provided grades on another scale, while this scheme specifies at least {minimum}%. "
                "ScholarGo does not automatically convert GPA, CGPA, percentile, or letter grades into a percentage."
            )
        return _missing(label, rule.get("missing_detail", f"Enter a percentage. The recorded minimum is {minimum}%."))
    if score < 0 or score > 100:
        return _manual(label, "The supplied percentage is outside the valid 0–100 range.")
    if score < minimum:
        return _failed(label, f"{score}% is below the recorded minimum of {minimum}%.")
    return _satisfied(label, f"{score}% meets the recorded minimum of {minimum}%.")


def _rule_percentile_above(rule, profile):
    years = rule.get("study_years")
    if years is not None and (profile.get("study_year") is None or profile.get("study_year") not in years):
        return None
    label = "Board percentile"
    threshold = _decimal(rule.get("above"))
    percentile = _decimal(profile.get("board_percentile"))
    if threshold is None:
        return _manual(label, "The catalogue's percentile threshold is missing or invalid.")
    if percentile is None:
        if profile.get("percentage") is not None:
            return _manual(label, "You entered a percentage, but this scheme asks for a board percentile. A percentage is not treated as a percentile.")
        return _missing(label, f"Enter your Class 12 board percentile. The recorded rule is above the {threshold}th percentile. A percentage cannot be used in its place.")
    if percentile < 0 or percentile > 100:
        return _manual(label, "The supplied percentile is outside the valid 0–100 range.")
    if percentile > threshold:
        return _satisfied(label, f"The percentile {percentile} is above the recorded {threshold}th-percentile line.")
    return _failed(label, f"The percentile {percentile} is not above the recorded {threshold}th-percentile line.")


def _rule_renewal_percentage(rule, profile):
    if profile.get("study_year") is None or profile.get("study_year") < rule.get("from_year", 2):
        return None
    label = "Renewal marks"
    score = _decimal(profile.get("renewal_percentage"))
    minimum = Decimal(str(rule["minimum"]))
    if score is None:
        return _missing(label, f"Enter the percentage in your latest annual examination. Renewal records a minimum of {minimum}%.")
    if score < minimum:
        return _failed(label, f"{score}% is below the recorded renewal minimum of {minimum}%.")
    return _manual(
        label,
        f"{score}% meets the recorded renewal minimum of {minimum}%. "
        + rule.get("manual_detail", "Other renewal conditions still need a manual check."),
    )


def _rule_gate_or_cgpa(rule, profile):
    label = "GATE score or undergraduate CGPA"
    cgpa = _decimal(profile.get("cgpa"))
    gate = _decimal(profile.get("gate_score"))
    min_cgpa = _decimal(rule.get("min_cgpa"))
    min_gate = _decimal(rule.get("min_gate"))
    max_gate = _decimal(rule.get("max_gate"))
    if min_cgpa is None or min_gate is None or max_gate is None:
        return _manual(label, "The catalogue's CGPA or GATE score thresholds are missing or invalid.")
    if cgpa is None and gate is None:
        if profile.get("percentage") is not None or profile.get("gpa_value") is not None:
            return _manual(
                label,
                "You entered marks on another scale. This scheme asks for a GATE score of "
                f"{min_gate} to {max_gate}, or an undergraduate CGPA (10-point) of {min_cgpa} or above. "
                "Other scales are not converted automatically.",
            )
        return _missing(
            label,
            f"Enter a GATE score ({min_gate} to {max_gate}) or an undergraduate CGPA of at least {min_cgpa}.",
        )
    if cgpa is not None and (cgpa < 0 or cgpa > 10):
        return _manual(label, "The supplied CGPA is outside the valid 0–10 range.")
    if gate is not None and (gate < 0 or gate > 1000):
        return _manual(label, "The supplied GATE score is outside the valid 0–1000 range.")
    cgpa_ok = cgpa is not None and cgpa >= min_cgpa
    gate_ok = gate is not None and min_gate <= gate <= max_gate
    if cgpa_ok or gate_ok:
        return _satisfied(label, "The GATE score or CGPA you entered meets a recorded academic path.")
    return _failed(label, f"Neither the CGPA nor the GATE score meets the recorded line of CGPA {min_cgpa}+ or GATE {min_gate}-{max_gate}.")


def _rule_gpa_at_least(rule, profile):
    label = rule.get("label", "GPA (4.0 scale)")
    minimum = _decimal(rule.get("minimum"))
    gpa = _decimal(profile.get("gpa_value"))
    if minimum is None:
        return _manual(label, "The catalogue's GPA threshold is missing or invalid.")
    if gpa is None:
        if any(profile.get(alt) is not None for alt in ("percentage", "cgpa", "board_percentile", "grade_text")):
            return _manual(
                label,
                f"This scheme requires a GPA of at least {minimum} on a 4.0 scale. "
                "ScholarGo does not automatically convert percentages, 10-point CGPA, or national exam scores into a 4.0 GPA."
            )
        return _missing(label, f"Enter your GPA on a 4.0 scale (recorded minimum: {minimum}).")
    if gpa < 0 or gpa > 4:
        return _manual(label, "The supplied GPA is outside the valid 0–4.0 range.")
    if gpa < minimum:
        return _failed(label, f"GPA {gpa}/4.0 is below the recorded minimum of {minimum}/4.0.")
    return _satisfied(label, f"GPA {gpa}/4.0 meets the recorded minimum of {minimum}/4.0.")


def _rule_grading_requirement(rule, profile):
    label = rule.get("label", "Academic grading requirement")
    required_scale = str(rule.get("scale") or "other").strip().lower()
    detail = str(rule.get("detail") or "Check the official grading equivalency guidelines with the provider.")
    student_scale = str(profile.get("grading_scale") or "").strip().lower()
    if student_scale and student_scale != required_scale:
        return _manual(
            label,
            f"This scheme specifies grades in '{required_scale}', while your profile uses '{student_scale}'. "
            f"Equivalency conversion is unavailable automatically: {detail}"
        )
    if not profile.get("grade_text") and not student_scale:
        return _missing(label, f"Provide your academic grade details ({detail}).")
    return _manual(label, detail)


def _rule_income(rule, profile):
    label = "Family income"
    rule_currency = normalize_currency_code(rule.get("currency") or "INR") or "INR"
    rule_period = str(rule.get("period") or "per_year").strip().lower()

    # Support either global income_amount + income_currency or legacy family_income (assumed INR per_year)
    income = _decimal(profile.get("income_amount"))
    student_currency = normalize_currency_code(profile.get("income_currency") or "")
    student_period = str(profile.get("income_period") or "per_year").strip().lower()

    if income is None:
        income = _decimal(profile.get("family_income"))
        if income is not None and not student_currency:
            student_currency = "INR"
    elif not student_currency:
        student_currency = "INR"

    limit = _decimal(rule.get("maximum"))
    if limit is None or limit < 0:
        return _manual(label, "The catalogue's income ceiling is missing or invalid.")
    inclusive = bool(rule.get("inclusive", True))
    shown = _money(limit, rule_currency)

    if income is None:
        relation = "up to" if inclusive else "below"
        return _missing(label, f"Enter annual family income ({rule_currency}). The recorded ceiling is {relation} {shown}.")
    if income < 0:
        return _manual(label, "The supplied family income is invalid.")

    if student_currency and student_currency != rule_currency:
        return _manual(
            label,
            f"You entered family income in {student_currency}, whereas this scheme defines its ceiling in {rule_currency} ({shown}). "
            "ScholarGo does not auto-convert currencies for eligibility checks."
        )

    effective_income = income
    if student_period == "per_month" and rule_period == "per_year":
        effective_income = income * Decimal("12")
    elif student_period == "per_year" and rule_period == "per_month":
        effective_income = income / Decimal("12")

    too_high = effective_income > limit if inclusive else effective_income >= limit
    if too_high:
        relation = "above" if inclusive else "not below"
        return _failed(label, f"{_money(effective_income, rule_currency)} is {relation} the recorded ceiling of {shown}.")
    relation = "within" if inclusive else "below"
    return _satisfied(label, f"{_money(effective_income, rule_currency)} is {relation} the recorded ceiling of {shown}.")


def _rule_category(rule, profile):
    label = "Category"
    category = profile.get("category")
    allowed = rule["categories"]
    if category is None:
        return _missing(label, "Select a category. This scheme records: " + ", ".join(allowed) + ".")
    if category in allowed:
        return _satisfied(label, f"The category you selected ({category}) is recorded for this scheme.")
    return _failed(label, f"The category you selected ({category}) is not in the recorded list: {', '.join(allowed)}.")


def _rule_gender(rule, profile):
    label = "Gender"
    gender = profile.get("gender")
    allowed = rule["genders"]
    if gender is None or gender == "prefer_not_to_say":
        return _missing(label, "This scheme records a gender condition (" + ", ".join(allowed) + ") and it was not confirmed.")
    if gender in allowed:
        return _satisfied(label, f"The gender you selected ({gender}) matches the recorded condition.")
    return _failed(label, f"The gender you selected ({gender}) does not match the recorded condition: {', '.join(allowed)}.")


def _rule_disability(rule, profile):
    label = "Disability"
    value = profile.get("disability_percent")
    minimum = Decimal(str(rule["minimum"]))
    if value is None:
        return _missing(label, f"Enter a disability percentage. The recorded minimum is {minimum}%.")
    if value < minimum:
        return _failed(label, f"{value}% is below the recorded minimum of {minimum}%.")
    return _satisfied(label, f"{value}% meets the recorded minimum of {minimum}%.")


def _rule_circumstance(rule, profile):
    label = "Special circumstance"
    value = profile.get("special_circumstance")
    allowed = rule["circumstances"]
    if value is None:
        return _missing(label, "Select a special circumstance. This scheme records: " + ", ".join(allowed) + ".")
    if value in allowed:
        return _satisfied(label, "The circumstance you selected is one of the recorded categories.")
    return _failed(label, "The circumstance you selected is not one of the recorded categories.")


def _rule_study_mode(rule, profile):
    label = "Mode of study"
    mode = profile.get("study_mode")
    allowed = rule["modes"]
    if mode is None:
        return _missing(label, "Say whether your course is regular or distance. Recorded mode: " + ", ".join(allowed) + ".")
    if mode in allowed:
        return _satisfied(label, f"The mode you selected ({mode}) is recorded as eligible.")
    return _failed(label, f"The mode you selected ({mode}) is not recorded as eligible.")


def _rule_yes_no(rule, profile):
    years = rule.get("study_years")
    if years is not None and (profile.get("study_year") is None or profile.get("study_year") not in years):
        return None
    levels = rule.get("education_levels")
    if levels is not None and profile.get("education_level") not in levels:
        return None
    label = rule["label"]
    value = profile.get(rule["field"])
    if value is None:
        return _missing(label, rule["missing_detail"])
    if value == "unknown":
        return _manual(label, rule["unknown_detail"])
    passing_value = rule.get("passing_value", "yes")
    if value == passing_value:
        return _satisfied(label, rule["pass_detail"])
    return _failed(label, rule["fail_detail"])


def _rule_number_below(rule, profile):
    label = rule["label"]
    value = profile.get(rule["field"])
    limit = Decimal(str(rule["below"]))
    if value is None:
        return _missing(label, f"Enter {label.lower()}. The recorded rule is below {limit}.")
    if value < limit:
        return _satisfied(label, f"{value} is below the recorded limit of {limit}.")
    return _failed(label, f"{value} is not below the recorded limit of {limit}.")


def _rule_age_between(rule, profile):
    label = rule.get("label", "Age requirement")
    age = _decimal(profile.get("age_at_admission"))
    min_age = _decimal(rule.get("min_age"))
    max_age = _decimal(rule.get("max_age"))
    if min_age is None and max_age is None:
        return _manual(label, "The catalogue's age bounds are missing or invalid.")
    if age is None:
        bounds = []
        if min_age is not None:
            bounds.append(f"at least {min_age}")
        if max_age is not None:
            bounds.append(f"at most {max_age}")
        return _missing(label, f"Enter your age ({' and '.join(bounds)} years recorded).")
    if min_age is not None and age < min_age:
        return _failed(label, f"Age {age} is below the recorded minimum age of {min_age}.")
    if max_age is not None and age > max_age:
        return _failed(label, f"Age {age} exceeds the recorded maximum age of {max_age}.")
    return _satisfied(label, f"Age {age} satisfies the recorded age requirement.")


def _rule_other_award(rule, profile):
    label = "Another scholarship or fee reimbursement"
    value = profile.get("other_scholarship")
    if value is None:
        return _missing(label, rule["missing_detail"])
    if value == "no":
        return _satisfied(label, rule["pass_detail"])
    if value == "unknown" or rule.get("on_yes") == "manual":
        return _manual(label, rule["unknown_detail"] if value == "unknown" else rule["yes_manual_detail"])
    return _failed(label, rule["fail_detail"])


def _rule_course_keywords(rule, profile):
    label = "Course or stream"
    course = profile.get("course")
    keywords = rule["keywords"]
    if not course:
        return _missing(label, "Enter your course. It is compared with the course areas recorded for this scheme.")
    folded = course.casefold()
    if any(keyword.casefold() in folded for keyword in keywords):
        return _satisfied(label, f"'{course}' matches a recorded course area.")
    return _failed(label, f"'{course}' does not match the course areas recorded for this scheme.")


def _rule_course_open(rule, profile):
    return _satisfied(
        "Course or stream",
        rule.get("detail", "No specific course restriction is recorded, so your course was not used to reject you."),
    )


def _rule_manual(rule, profile):
    years = rule.get("study_years")
    if years is not None and (profile.get("study_year") is None or profile.get("study_year") not in years):
        return None
    levels = rule.get("education_levels")
    if levels is not None and profile.get("education_level") not in levels:
        return None
    return _manual(rule["label"], rule["detail"])


RULES = {
    "indian_citizen": _rule_citizen,
    "citizenship_in": _rule_citizenship_in,
    "residence_in": _rule_residence_in,
    "destination_in": _rule_destination_in,
    "education_level": _rule_education,
    "state_in": _rule_state,
    "school_class": _rule_school_class,
    "study_year_policy": _rule_study_year,
    "percentage_at_least": _rule_percentage,
    "percentile_above": _rule_percentile_above,
    "renewal_percentage": _rule_renewal_percentage,
    "gate_or_cgpa": _rule_gate_or_cgpa,
    "gpa_at_least": _rule_gpa_at_least,
    "grading_requirement": _rule_grading_requirement,
    "income_max": _rule_income,
    "category_in": _rule_category,
    "gender_in": _rule_gender,
    "disability_min": _rule_disability,
    "circumstance_in": _rule_circumstance,
    "study_mode_in": _rule_study_mode,
    "yes_no": _rule_yes_no,
    "number_below": _rule_number_below,
    "age_between": _rule_age_between,
    "other_award": _rule_other_award,
    "course_keywords": _rule_course_keywords,
    "course_open": _rule_course_open,
    "manual": _rule_manual,
}


def evaluate_rules(rules, profile):
    checks = []
    if not isinstance(rules, list):
        return [_manual("Eligibility rules", "The catalogue record's rules are not in the expected structured format.")]
    for rule in rules:
        if not isinstance(rule, dict):
            checks.append(_manual("Unrecognised rule", "A catalogue rule is malformed and needs manual review."))
            continue
        rule_type = rule.get("type")
        if not isinstance(rule_type, str):
            checks.append(_manual("Unrecognised rule", "This catalogue rule has no valid rule type and needs manual review."))
            continue
        checker = RULES.get(rule_type)
        if checker is None:
            checks.append(_manual("Unrecognised rule", "This catalogue rule cannot be checked automatically."))
            continue
        try:
            result = checker(rule, profile)
        except (KeyError, TypeError, ValueError, ArithmeticError):
            result = _manual(
                str(rule.get("label") or rule.get("type") or "Eligibility rule"),
                "This catalogue rule is incomplete or invalid and needs manual verification.",
            )
        if result is not None:
            checks.append(result)
    return checks


def _evaluate_global_country_dimensions(scholarship, rules, profile, checks):
    """Independently check normalized citizenship, residence, and destination dimensions if populated."""
    rule_types = {r.get("type") for r in (rules or []) if isinstance(r, dict)}

    has_global_cit = bool(scholarship.get("eligible_citizenships")) or bool(scholarship.get("excluded_citizenships")) or scholarship.get("citizenship_scope") == "all"
    if has_global_cit and "citizenship_in" not in rule_types and "indian_citizen" not in rule_types:
        checks.append(_rule_citizenship_in({
            "scope": scholarship.get("citizenship_scope") or "specific",
            "countries": scholarship.get("eligible_citizenships") or [],
            "excluded": scholarship.get("excluded_citizenships") or [],
        }, profile))
    elif has_global_cit and "indian_citizen" in rule_types:
        # Also verify international citizenship exclusions/non-IN if global list is broader
        cits = _profile_citizenships(profile)
        excl = [normalize_country_code(str(c)) for c in (scholarship.get("excluded_citizenships") or [])]
        if cits and any(c in excl for c in cits):
            checks.append(_failed("Eligible citizenship", f"Your citizenship ({_format_country_list(cits)}) is excluded."))

    has_global_res = bool(scholarship.get("eligible_residences")) or bool(scholarship.get("excluded_residences")) or scholarship.get("residence_scope") == "all"
    if has_global_res and "residence_in" not in rule_types and profile.get("residence_country"):
        checks.append(_rule_residence_in({
            "scope": scholarship.get("residence_scope") or "specific",
            "countries": scholarship.get("eligible_residences") or [],
            "excluded": scholarship.get("excluded_residences") or [],
        }, profile))

    has_global_dest = bool(scholarship.get("study_destinations")) or scholarship.get("destination_scope") == "all"
    if has_global_dest and "destination_in" not in rule_types and _profile_destinations(profile):
        checks.append(_rule_destination_in({
            "scope": scholarship.get("destination_scope") or "specific",
            "countries": scholarship.get("study_destinations") or [],
        }, profile))


def decide(checks):
    if any(check.state == "not_satisfied" for check in checks):
        return "not_eligible"
    if any(check.state == "missing" for check in checks):
        return "more_information_required"
    if any(check.state == "manual" for check in checks):
        return "potential_match"
    if checks:
        return "likely_match"
    return "potential_match"


def _explanation(code, scholarship_name, checks):
    failed = [check.detail for check in checks if check.state == "not_satisfied"]
    missing = [check.detail for check in checks if check.state == "missing"]
    manual = [check.detail for check in checks if check.state == "manual"]
    if code == "not_eligible":
        lead = f"{scholarship_name} does not match this profile because a recorded requirement is not met. {failed[0]}"
    elif code == "more_information_required":
        lead = f"More information is required before {scholarship_name} can be checked. {missing[0]}"
    elif code == "potential_match":
        detail = manual[0] if manual else "The catalogue has no complete set of rules for an automatic decision."
        lead = f"The details entered do not break a recorded rule for {scholarship_name}, but something still needs manual verification. {detail}"
    else:
        lead = (
            f"Every eligibility rule ScholarGo can check for {scholarship_name} is met by the details entered. "
            "Seats, documents and the official review can still decide the outcome."
        )
    return f"{lead} {GUARANTEE_LINE}"


def match_scholarships(profile, scholarships):
    results = []
    for scholarship in scholarships:
        if not isinstance(scholarship, dict) or scholarship.get("record_type") == "portal":
            continue
        rules = scholarship.get("rules")
        checks = evaluate_rules(rules, profile)
        _evaluate_global_country_dimensions(scholarship, rules, profile, checks)

        verification_note = str(scholarship.get("verification_notes") or "").strip()
        verification_date = str(scholarship.get("last_verified") or "").strip().casefold()
        application_status = str(scholarship.get("application_status") or "").strip().casefold()
        record_status = str(scholarship.get("record_status") or "").strip().casefold()
        if (
            verification_note
            or verification_date in {"", "not verified", "unknown", "not independently verified"}
            or application_status == "date_unverified"
            or (record_status == "needs_review")
        ):
            checks.append(_manual(
                "Catalogue verification",
                verification_note
                or (
                    "Application dates for this scheme are not yet verified against an official announcement."
                    if application_status == "date_unverified"
                    else "This catalogue record has no recorded independent verification date."
                )
            ))
        code = decide(checks)
        name = str(scholarship.get("name") or "Unnamed scholarship")
        results.append({
            "result_code": code,
            "eligibility_result": RESULT_LABELS[code],
            "criteria_satisfied": [check.as_text() for check in checks if check.state == "satisfied"],
            "criteria_not_satisfied": [check.as_text() for check in checks if check.state == "not_satisfied"],
            "missing_information": [check.as_text() for check in checks if check.state == "missing"],
            "manual_verification": [check.as_text() for check in checks if check.state == "manual"],
            "explanation": _explanation(code, name, checks),
            "scholarship": scholarship,
        })
    results.sort(key=lambda item: (
        RESULT_ORDER[item["result_code"]],
        STATUS_ORDER.get(str(item["scholarship"].get("application_status") or "").casefold(), 9),
        -len(item["criteria_satisfied"]),
        len(item["missing_information"]),
        len(item["manual_verification"]),
        str(item["scholarship"].get("name") or "").casefold(),
    ))
    return results
