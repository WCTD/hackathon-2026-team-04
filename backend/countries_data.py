"""Canonical ISO 3166-1 alpha-2 country, ISO 4217 currency, and IANA timezone helpers."""

from datetime import timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Canonical ISO 3166-1 alpha-2 entries: (code, name, region)
COUNTRIES = (
    ("AF", "Afghanistan", "Asia"),
    ("AL", "Albania", "Europe"),
    ("DZ", "Algeria", "Africa"),
    ("AD", "Andorra", "Europe"),
    ("AO", "Angola", "Africa"),
    ("AG", "Antigua and Barbuda", "Americas"),
    ("AR", "Argentina", "Americas"),
    ("AM", "Armenia", "Asia"),
    ("AU", "Australia", "Oceania"),
    ("AT", "Austria", "Europe"),
    ("AZ", "Azerbaijan", "Asia"),
    ("BS", "Bahamas", "Americas"),
    ("BH", "Bahrain", "Asia"),
    ("BD", "Bangladesh", "Asia"),
    ("BB", "Barbados", "Americas"),
    ("BY", "Belarus", "Europe"),
    ("BE", "Belgium", "Europe"),
    ("BZ", "Belize", "Americas"),
    ("BJ", "Benin", "Africa"),
    ("BT", "Bhutan", "Asia"),
    ("BO", "Bolivia", "Americas"),
    ("BA", "Bosnia and Herzegovina", "Europe"),
    ("BW", "Botswana", "Africa"),
    ("BR", "Brazil", "Americas"),
    ("BN", "Brunei", "Asia"),
    ("BG", "Bulgaria", "Europe"),
    ("BF", "Burkina Faso", "Africa"),
    ("BI", "Burundi", "Africa"),
    ("CV", "Cabo Verde", "Africa"),
    ("KH", "Cambodia", "Asia"),
    ("CM", "Cameroon", "Africa"),
    ("CA", "Canada", "Americas"),
    ("CF", "Central African Republic", "Africa"),
    ("TD", "Chad", "Africa"),
    ("CL", "Chile", "Americas"),
    ("CN", "China", "Asia"),
    ("CO", "Colombia", "Americas"),
    ("KM", "Comoros", "Africa"),
    ("CG", "Congo", "Africa"),
    ("CD", "Congo (Democratic Republic)", "Africa"),
    ("CR", "Costa Rica", "Americas"),
    ("CI", "Cote d'Ivoire", "Africa"),
    ("HR", "Croatia", "Europe"),
    ("CU", "Cuba", "Americas"),
    ("CY", "Cyprus", "Europe"),
    ("CZ", "Czechia", "Europe"),
    ("DK", "Denmark", "Europe"),
    ("DJ", "Djibouti", "Africa"),
    ("DM", "Dominica", "Americas"),
    ("DO", "Dominican Republic", "Americas"),
    ("EC", "Ecuador", "Americas"),
    ("EG", "Egypt", "Africa"),
    ("SV", "El Salvador", "Americas"),
    ("GQ", "Equatorial Guinea", "Africa"),
    ("ER", "Eritrea", "Africa"),
    ("EE", "Estonia", "Europe"),
    ("SZ", "Eswatini", "Africa"),
    ("ET", "Ethiopia", "Africa"),
    ("FJ", "Fiji", "Oceania"),
    ("FI", "Finland", "Europe"),
    ("FR", "France", "Europe"),
    ("GA", "Gabon", "Africa"),
    ("GM", "Gambia", "Africa"),
    ("GE", "Georgia", "Asia"),
    ("DE", "Germany", "Europe"),
    ("GH", "Ghana", "Africa"),
    ("GR", "Greece", "Europe"),
    ("GD", "Grenada", "Americas"),
    ("GT", "Guatemala", "Americas"),
    ("GN", "Guinea", "Africa"),
    ("GW", "Guinea-Bissau", "Africa"),
    ("GY", "Guyana", "Americas"),
    ("HT", "Haiti", "Americas"),
    ("HN", "Honduras", "Americas"),
    ("HK", "Hong Kong", "Asia"),
    ("HU", "Hungary", "Europe"),
    ("IS", "Iceland", "Europe"),
    ("IN", "India", "Asia"),
    ("ID", "Indonesia", "Asia"),
    ("IR", "Iran", "Asia"),
    ("IQ", "Iraq", "Asia"),
    ("IE", "Ireland", "Europe"),
    ("IL", "Israel", "Asia"),
    ("IT", "Italy", "Europe"),
    ("JM", "Jamaica", "Americas"),
    ("JP", "Japan", "Asia"),
    ("JO", "Jordan", "Asia"),
    ("KZ", "Kazakhstan", "Asia"),
    ("KE", "Kenya", "Africa"),
    ("KI", "Kiribati", "Oceania"),
    ("KP", "Korea (North)", "Asia"),
    ("KR", "Korea (South)", "Asia"),
    ("KW", "Kuwait", "Asia"),
    ("KG", "Kyrgyzstan", "Asia"),
    ("LA", "Laos", "Asia"),
    ("LV", "Latvia", "Europe"),
    ("LB", "Lebanon", "Asia"),
    ("LS", "Lesotho", "Africa"),
    ("LR", "Liberia", "Africa"),
    ("LY", "Libya", "Africa"),
    ("LI", "Liechtenstein", "Europe"),
    ("LT", "Lithuania", "Europe"),
    ("LU", "Luxembourg", "Europe"),
    ("MG", "Madagascar", "Africa"),
    ("MW", "Malawi", "Africa"),
    ("MY", "Malaysia", "Asia"),
    ("MV", "Maldives", "Asia"),
    ("ML", "Mali", "Africa"),
    ("MT", "Malta", "Europe"),
    ("MH", "Marshall Islands", "Oceania"),
    ("MR", "Mauritania", "Africa"),
    ("MU", "Mauritius", "Africa"),
    ("MX", "Mexico", "Americas"),
    ("FM", "Micronesia", "Oceania"),
    ("MD", "Moldova", "Europe"),
    ("MC", "Monaco", "Europe"),
    ("MN", "Mongolia", "Asia"),
    ("ME", "Montenegro", "Europe"),
    ("MA", "Morocco", "Africa"),
    ("MZ", "Mozambique", "Africa"),
    ("MM", "Myanmar", "Asia"),
    ("NA", "Namibia", "Africa"),
    ("NR", "Nauru", "Oceania"),
    ("NP", "Nepal", "Asia"),
    ("NL", "Netherlands", "Europe"),
    ("NZ", "New Zealand", "Oceania"),
    ("NI", "Nicaragua", "Americas"),
    ("NE", "Niger", "Africa"),
    ("NG", "Nigeria", "Africa"),
    ("MK", "North Macedonia", "Europe"),
    ("NO", "Norway", "Europe"),
    ("OM", "Oman", "Asia"),
    ("PK", "Pakistan", "Asia"),
    ("PW", "Palau", "Oceania"),
    ("PS", "Palestine", "Asia"),
    ("PA", "Panama", "Americas"),
    ("PG", "Papua New Guinea", "Oceania"),
    ("PY", "Paraguay", "Americas"),
    ("PE", "Peru", "Americas"),
    ("PH", "Philippines", "Asia"),
    ("PL", "Poland", "Europe"),
    ("PT", "Portugal", "Europe"),
    ("QA", "Qatar", "Asia"),
    ("RO", "Romania", "Europe"),
    ("RU", "Russia", "Europe"),
    ("RW", "Rwanda", "Africa"),
    ("KN", "Saint Kitts and Nevis", "Americas"),
    ("LC", "Saint Lucia", "Americas"),
    ("VC", "Saint Vincent and the Grenadines", "Americas"),
    ("WS", "Samoa", "Oceania"),
    ("SM", "San Marino", "Europe"),
    ("ST", "Sao Tome and Principe", "Africa"),
    ("SA", "Saudi Arabia", "Asia"),
    ("SN", "Senegal", "Africa"),
    ("RS", "Serbia", "Europe"),
    ("SC", "Seychelles", "Africa"),
    ("SL", "Sierra Leone", "Africa"),
    ("SG", "Singapore", "Asia"),
    ("SK", "Slovakia", "Europe"),
    ("SI", "Slovenia", "Europe"),
    ("SB", "Solomon Islands", "Oceania"),
    ("SO", "Somalia", "Africa"),
    ("ZA", "South Africa", "Africa"),
    ("SS", "South Sudan", "Africa"),
    ("ES", "Spain", "Europe"),
    ("LK", "Sri Lanka", "Asia"),
    ("SD", "Sudan", "Africa"),
    ("SR", "Suriname", "Americas"),
    ("SE", "Sweden", "Europe"),
    ("CH", "Switzerland", "Europe"),
    ("SY", "Syria", "Asia"),
    ("TW", "Taiwan", "Asia"),
    ("TJ", "Tajikistan", "Asia"),
    ("TZ", "Tanzania", "Africa"),
    ("TH", "Thailand", "Asia"),
    ("TL", "Timor-Leste", "Asia"),
    ("TG", "Togo", "Africa"),
    ("TO", "Tonga", "Oceania"),
    ("TT", "Trinidad and Tobago", "Americas"),
    ("TN", "Tunisia", "Africa"),
    ("TR", "Turkey", "Asia"),
    ("TM", "Turkmenistan", "Asia"),
    ("TV", "Tuvalu", "Oceania"),
    ("UG", "Uganda", "Africa"),
    ("UA", "Ukraine", "Europe"),
    ("AE", "United Arab Emirates", "Asia"),
    ("GB", "United Kingdom", "Europe"),
    ("US", "United States", "Americas"),
    ("UY", "Uruguay", "Americas"),
    ("UZ", "Uzbekistan", "Asia"),
    ("VU", "Vanuatu", "Oceania"),
    ("VA", "Vatican City", "Europe"),
    ("VE", "Venezuela", "Americas"),
    ("VN", "Vietnam", "Asia"),
    ("YE", "Yemen", "Asia"),
    ("ZM", "Zambia", "Africa"),
    ("ZW", "Zimbabwe", "Africa"),
)

COUNTRY_BY_CODE = {code: name for code, name, _ in COUNTRIES}
COUNTRY_REGION_BY_CODE = {code: region for code, _, region in COUNTRIES}
COUNTRY_CODE_BY_NAME = {name.casefold(): code for code, name, _ in COUNTRIES}

COUNTRY_ALIASES = {
    "uk": "GB",
    "u.k.": "GB",
    "britain": "GB",
    "great britain": "GB",
    "england": "GB",
    "usa": "US",
    "u.s.a.": "US",
    "u.s.": "US",
    "united states of america": "US",
    "america": "US",
    "uae": "AE",
    "south korea": "KR",
    "republic of korea": "KR",
    "bharat": "IN",
    "deutschland": "DE",
}

CURRENCIES = {
    "INR": ("Indian Rupee", "INR (Rs.)"),
    "USD": ("US Dollar", "USD ($)"),
    "GBP": ("British Pound", "GBP (£)"),
    "EUR": ("Euro", "EUR (€)"),
    "CAD": ("Canadian Dollar", "CAD (CA$)"),
    "AUD": ("Australian Dollar", "AUD (A$)"),
    "JPY": ("Japanese Yen", "JPY (¥)"),
    "SGD": ("Singapore Dollar", "SGD (S$)"),
    "CHF": ("Swiss Franc", "CHF"),
    "SEK": ("Swedish Krona", "SEK"),
    "NOK": ("Norwegian Krone", "NOK"),
    "DKK": ("Danish Krone", "DKK"),
    "NZD": ("New Zealand Dollar", "NZD (NZ$)"),
    "AED": ("UAE Dirham", "AED"),
    "KRW": ("South Korean Won", "KRW (₩)"),
    "CNY": ("Chinese Yuan", "CNY (¥)"),
    "HKD": ("Hong Kong Dollar", "HKD (HK$)"),
    "MYR": ("Malaysian Ringgit", "MYR"),
    "ZAR": ("South African Rand", "ZAR"),
    "BDT": ("Bangladeshi Taka", "BDT"),
    "NPR": ("Nepalese Rupee", "NPR"),
    "LKR": ("Sri Lankan Rupee", "LKR"),
    # Additional 13 global catalogue currencies (Phase 3)
    "BND": ("Brunei Dollar", "BND (B$)"),
    "BRL": ("Brazilian Real", "BRL (R$)"),
    "CLP": ("Chilean Peso", "CLP"),
    "CZK": ("Czech Koruna", "CZK"),
    "HUF": ("Hungarian Forint", "HUF"),
    "IDR": ("Indonesian Rupiah", "IDR"),
    "KZT": ("Kazakhstani Tenge", "KZT"),
    "MXN": ("Mexican Peso", "MXN"),
    "PLN": ("Polish Złoty", "PLN"),
    "QAR": ("Qatari Riyal", "QAR"),
    "THB": ("Thai Baht", "THB"),
    "TRY": ("Turkish Lira", "TRY"),
    "TWD": ("New Taiwan Dollar", "TWD (NT$)"),
}

COMMON_TIMEZONES = (
    "Asia/Kolkata",
    "UTC",
    "Europe/London",
    "Europe/Berlin",
    "Europe/Paris",
    "America/New_York",
    "America/Chicago",
    "America/Los_Angeles",
    "America/Toronto",
    "Asia/Singapore",
    "Asia/Tokyo",
    "Asia/Seoul",
    "Asia/Dubai",
    "Australia/Sydney",
    "Pacific/Auckland",
)

PROVIDER_TYPES = frozenset({
    "national_government",
    "state_provincial_government",
    "government_ministry",
    "public_university",
    "private_university",
    "private_foundation",
    "corporate_programme",
    "nonprofit",
    "international_org",
    "research_institution",
    "charitable_trust",
    "other",
    # Backward-compatible legacy aliases
    "government",
    "university",
    "foundation",
    "corporate",
})

PROVIDER_CATEGORY_LABELS = {
    "national_government": "National Government",
    "state_provincial_government": "State / Provincial Government",
    "government_ministry": "Government Ministry / Department",
    "public_university": "Public University",
    "private_university": "Private University",
    "private_foundation": "Private Foundation",
    "corporate_programme": "Corporate Scholarship Programme",
    "nonprofit": "Non-Profit Organisation",
    "international_org": "International Organisation",
    "research_institution": "Research Institution",
    "charitable_trust": "Charitable Trust",
    "other": "Other Verified Provider",
    "government": "Government",
    "university": "University",
    "foundation": "Foundation",
    "corporate": "Corporate",
}

GOVERNMENT_PROVIDER_TYPES = frozenset({
    "government",
    "national_government",
    "state_provincial_government",
    "government_ministry",
    "public_university",
    "research_institution",
})

PRIVATE_PROVIDER_TYPES = frozenset({
    "private_university",
    "private_foundation",
    "foundation",
    "corporate_programme",
    "corporate",
    "nonprofit",
    "charitable_trust",
})

FUNDING_TYPES = frozenset({
    "fully_funded",
    "partially_funded",
    "tuition_only",
    "stipend_only",
    "grant",
    "varies",
})

VERIFICATION_LEVELS = frozenset({
    "officially_verified",
    "partially_verified",
    "date_unverified",
    "needs_review",
    "closed",
    "archived",
})

WORLD_REGIONS = ("Asia", "Europe", "Americas", "Oceania", "Africa")

RECORD_STATUSES = frozenset({
    "draft",
    "under_review",
    "verified_open",
    "upcoming",
    "closed",
    "date_unverified",
    "expired",
    "archived",
    "needs_review",
})

APPLICATION_STATUS_FROM_RECORD = {
    "verified_open": "open",
    "open": "open",
    "upcoming": "upcoming",
    "closed": "closed",
    "expired": "closed",
    "date_unverified": "date_unverified",
    "draft": "date_unverified",
    "under_review": "date_unverified",
    "needs_review": "date_unverified",
    "archived": "date_unverified",
}

RECORD_STATUS_FROM_APPLICATION = {
    "open": "verified_open",
    "upcoming": "upcoming",
    "closed": "closed",
    "date_unverified": "date_unverified",
}


def normalize_country_code(value):
    """Return canonical ISO 3166-1 alpha-2 code or None if invalid."""
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    upper = cleaned.upper()
    if upper in COUNTRY_BY_CODE:
        return upper
    folded = cleaned.casefold()
    if folded in COUNTRY_CODE_BY_NAME:
        return COUNTRY_CODE_BY_NAME[folded]
    return COUNTRY_ALIASES.get(folded)


def is_valid_country_code(value):
    return normalize_country_code(value) is not None


def country_name(code):
    if not code:
        return None
    norm = normalize_country_code(code)
    return COUNTRY_BY_CODE.get(norm) if norm else None


def normalize_currency_code(value):
    """Return canonical ISO 4217 code if supported in CURRENCIES, else None."""
    if not isinstance(value, str):
        return None
    upper = value.strip().upper()
    if len(upper) == 3 and upper.isalpha() and upper in CURRENCIES:
        return upper
    return None


def infer_provider_type(provider_name):
    text = (provider_name or "").casefold()
    if any(word in text for word in ("unesco", "commonwealth", "european", "united nations", "world bank", "asian development bank", "islamic development bank", "african union", "organization of american states")):
        return "international_org"
    if any(word in text for word in ("ministry", "department")):
        return "government_ministry"
    if any(word in text for word in ("commission", "aicte", "ugc", "government", "agency", "council")):
        return "national_government"
    if any(word in text for word in ("research", "a*star", "csir")):
        return "research_institution"
    if any(word in text for word in ("university", "institute", "college")):
        return "public_university"
    if any(word in text for word in ("trust",)):
        return "charitable_trust"
    if any(word in text for word in ("foundation", "parivartan")):
        return "private_foundation"
    if any(word in text for word in ("bank", "corp", "schlumberger")):
        return "corporate_programme"
    return "other"


_FALLBACK_FIXED_OFFSETS = {
    "UTC": timezone.utc,
    "Etc/UTC": timezone.utc,
    "GMT": timezone.utc,
    "Asia/Kolkata": timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata"),
    "Asia/Calcutta": timezone(timedelta(hours=5, minutes=30), name="Asia/Calcutta"),
    "Asia/Dubai": timezone(timedelta(hours=4), name="Asia/Dubai"),
    "Asia/Singapore": timezone(timedelta(hours=8), name="Asia/Singapore"),
    "Asia/Tokyo": timezone(timedelta(hours=9), name="Asia/Tokyo"),
    "Asia/Seoul": timezone(timedelta(hours=9), name="Asia/Seoul"),
    "Asia/Kathmandu": timezone(timedelta(hours=5, minutes=45), name="Asia/Kathmandu"),
    "Asia/Colombo": timezone(timedelta(hours=5, minutes=30), name="Asia/Colombo"),
    "Asia/Dhaka": timezone(timedelta(hours=6), name="Asia/Dhaka"),
}


def get_zoneinfo(value):
    """Return a ZoneInfo instance, falling back to fixed-offset tzinfo on Windows if tzdata is absent."""
    if not isinstance(value, str):
        raise ValueError("Timezone must be a string.")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 64:
        raise ValueError("Invalid timezone length.")
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError:
        if cleaned in _FALLBACK_FIXED_OFFSETS:
            return _FALLBACK_FIXED_OFFSETS[cleaned]
        raise


def is_valid_timezone(value):
    if not isinstance(value, str):
        return False
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 64:
        return False
    try:
        get_zoneinfo(cleaned)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


RECORDED_REVIEW_VERIFICATION_LEVELS = frozenset({
    "officially_verified",
    "partially_verified",
    "closed",
})


def is_deadline_date_verified(verification_level, application_status, deadline_str):
    """Return True ONLY when deadline_str is a valid ISO date, status is open/upcoming/closed,
    and verification_level confirms the cycle dates (never date_unverified, needs_review, or archived).
    """
    if not is_iso_date_string(deadline_str or ""):
        return False
    norm_status = str(application_status or "").strip().lower()
    if norm_status not in ("open", "upcoming", "closed"):
        return False
    norm_ver = str(verification_level or "date_unverified").strip().lower()
    return norm_ver in RECORDED_REVIEW_VERIFICATION_LEVELS


def deadline_confidence_for(verification_level, application_status, deadline_str):
    """Return 'closed', 'confirmed', or 'unverified' consistently for a scholarship record."""
    norm_status = str(application_status or "").strip().lower()
    if norm_status == "closed":
        return "closed"
    if is_deadline_date_verified(verification_level, application_status, deadline_str):
        return "confirmed"
    return "unverified"

_PLACEHOLDER_NOTES_PREFIXES = (
    "not verified",
    "not independently verified",
    "placeholder",
    "tbd",
    "todo",
    "n/a",
    "none",
)


def is_iso_date_string(value):
    """Return True only when value is a strict YYYY-MM-DD calendar date."""
    if not isinstance(value, str):
        return False
    raw = value.strip()
    if len(raw) != 10:
        return False
    try:
        from datetime import date as _date
        _date.fromisoformat(raw)
        return True
    except ValueError:
        return False


def is_valid_https_source_url(value):
    """Return True only when value is a syntactically valid https:// URL with a host."""
    if not isinstance(value, str):
        return False
    raw = value.strip()
    if not raw.startswith("https://"):
        return False
    from urllib.parse import urlparse
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc)


def classify_citizenship_eligibility(record):
    """Canonical classification of cross-border citizenship eligibility vs manual country verification.

    Returns a dict with:
      - is_confirmed_cross_border (bool)
      - requires_manual_country_verification (bool)
    """
    provider_country = normalize_country_code(str(record.get("provider_country") or "IN")) or "IN"
    scope = str(record.get("citizenship_scope") or "specific").strip().lower()
    eligible = [
        normalize_country_code(str(c))
        for c in (record.get("eligible_citizenships") or [])
        if normalize_country_code(str(c))
    ]
    excluded = {
        normalize_country_code(str(c))
        for c in (record.get("excluded_citizenships") or [])
        if normalize_country_code(str(c))
    }

    if scope == "all":
        all_codes = set(COUNTRY_BY_CODE.keys())
        remaining_non_provider = (all_codes - {provider_country}) - excluded
        return {
            "is_confirmed_cross_border": len(remaining_non_provider) > 0,
            "requires_manual_country_verification": False,
        }

    if scope == "specific":
        if not eligible:
            return {
                "is_confirmed_cross_border": False,
                "requires_manual_country_verification": True,
            }
        non_provider_eligible = [c for c in eligible if c != provider_country and c not in excluded]
        return {
            "is_confirmed_cross_border": len(non_provider_eligible) > 0,
            "requires_manual_country_verification": False,
        }

    return {
        "is_confirmed_cross_border": False,
        "requires_manual_country_verification": False,
    }


def has_recorded_source_date_review(record):
    """Canonical predicate for records with recorded source/date review metadata.

    Requires:
      1. Valid https:// official_source_url
      2. Real ISO YYYY-MM-DD last_verified check date (rejecting placeholders)
      3. Allowed non-placeholder verification_level (officially_verified, partially_verified, closed)
      4. Substantive, non-placeholder verification_notes (>= 20 chars)
    """
    src_url = (record.get("official_source_url") or "").strip()
    if not is_valid_https_source_url(src_url):
        return False
    if not is_iso_date_string(record.get("last_verified") or ""):
        return False
    ver_lvl = str(record.get("verification_level") or "date_unverified").strip().lower()
    if ver_lvl not in RECORDED_REVIEW_VERIFICATION_LEVELS:
        return False
    notes = " ".join(str(record.get("verification_notes") or "").strip().split())
    if len(notes) < 20:
        return False
    folded = notes.casefold()
    if any(folded.startswith(prefix) for prefix in _PLACEHOLDER_NOTES_PREFIXES):
        return False
    return True
