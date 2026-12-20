"""Source-backed document readiness checklist generator.

Never invents country-specific issuing procedures without a recorded source,
and never asks users to upload sensitive identity or financial documents.
"""

import json


COMMON_GUIDANCE = {
    "identity_citizenship": (
        "Official government-issued identity or citizenship proof accepted by the provider. "
        "Confirm accepted documents on the official scheme page; do not upload sensitive IDs to ScholarGo."
    ),
    "academic_transcript": (
        "Official marksheet, transcript, or grade certificate from your school, board, or university."
    ),
    "enrollment_proof": (
        "Admission letter, fee receipt, or institution enrollment / bonafide verification from your registrar or college office."
    ),
    "income_proof": (
        "Official family income certificate or household income proof as defined in the scheme guidelines."
    ),
    "category_proof": (
        "Official category or community certificate issued under the rules referenced by the scholarship provider."
    ),
    "disability_proof": (
        "Official benchmark disability certificate meeting the provider's percentage requirement."
    ),
    "special_circumstance_proof": (
        "Official supporting documentation matching the scheme's recorded eligibility circumstance."
    ),
    "institution_approval": (
        "Confirmation of institution recognition, accreditation, or statutory approval (such as AICTE/UGC/regulator listing)."
    ),
    "bank_account": (
        "Student bank account details if requested directly on the official scholarship portal during submission."
    ),
    "provider_specific": (
        "Confirm exact template, attestation, deadline, and translation requirements directly on the official portal."
    ),
}


def _add_item(bucket, seen, title, category, guidance, source_basis):
    key = (category, title.casefold())
    if key in seen:
        return
    seen.add(key)
    bucket.append({
        "title": title,
        "category": category,
        "guidance": guidance,
        "source_basis": source_basis,
    })


def build_document_readiness(scholarship):
    """Return structured document readiness checklist grounded in scholarship metadata & rules."""
    if not isinstance(scholarship, dict):
        return {
            "scholarship_id": None,
            "scholarship_name": "Scholarship",
            "privacy_notice": (
                "ScholarGo never collects or stores uploaded identity or financial documents. "
                "Always check the official portal for authoritative document formats."
            ),
            "required": [],
            "optional": [],
            "check_with_provider": [],
        }

    required = []
    optional = []
    check_with_provider = []
    seen = set()

    # 1. Include explicit source-backed document list if stored on the record
    raw_docs = scholarship.get("required_documents")
    if raw_docs is None and scholarship.get("required_documents_json"):
        try:
            raw_docs = json.loads(scholarship["required_documents_json"])
        except (TypeError, ValueError):
            raw_docs = []

    if isinstance(raw_docs, list):
        for doc in raw_docs:
            if not isinstance(doc, dict):
                continue
            title = str(doc.get("title") or doc.get("label") or "").strip()
            if not title:
                continue
            cat = str(doc.get("category") or "check_with_provider").strip().lower()
            guidance = str(doc.get("guidance") or doc.get("notes") or COMMON_GUIDANCE["provider_specific"]).strip()
            basis = str(doc.get("source_basis") or "Recorded in catalogue document list").strip()
            if cat == "required":
                _add_item(required, seen, title, "required", guidance, basis)
            elif cat == "optional":
                _add_item(optional, seen, title, "optional", guidance, basis)
            else:
                _add_item(check_with_provider, seen, title, "check_with_provider", guidance, basis)

    # 2. Derive source-backed documents from structured rules
    rules = scholarship.get("rules")
    if isinstance(rules, str):
        try:
            rules = json.loads(rules)
        except (TypeError, ValueError):
            rules = []
    if not isinstance(rules, list):
        rules = []

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rtype = rule.get("type")
        if rtype in ("indian_citizen", "citizenship_in"):
            _add_item(
                required,
                seen,
                "Identity and citizenship / nationality proof",
                "required",
                COMMON_GUIDANCE["identity_citizenship"],
                "Citizenship eligibility rule",
            )
        elif rtype == "residence_in":
            _add_item(
                required,
                seen,
                "Proof of residence / domicile (as accepted by provider)",
                "required",
                "Keep valid proof of residence or domicile matching the eligible region.",
                "Residence eligibility rule",
            )
        elif rtype == "state_in":
            states = rule.get("states") or []
            if any(str(s).strip().casefold() != "all india" for s in states):
                _add_item(
                    required,
                    seen,
                    "State domicile / residence certificate",
                    "required",
                    "Confirm state domicile format required by the state or central portal.",
                    "State eligibility rule",
                )
        elif rtype in ("percentage_at_least", "percentile_above", "renewal_percentage", "gate_or_cgpa", "gpa_at_least", "grading_requirement"):
            label = "Academic marksheets / official transcripts"
            if rtype == "percentile_above":
                label = "Class 12 marksheet and board percentile proof"
            elif rtype == "gate_or_cgpa":
                label = "Undergraduate CGPA transcript or GATE scorecard"
            elif rtype == "renewal_percentage":
                label = "Latest annual examination marksheet (for renewal)"
            _add_item(
                required,
                seen,
                label,
                "required",
                COMMON_GUIDANCE["academic_transcript"],
                f"Academic requirement ({rtype})",
            )
        elif rtype == "income_max":
            _add_item(
                required,
                seen,
                "Annual family / household income proof",
                "required",
                COMMON_GUIDANCE["income_proof"],
                "Financial eligibility ceiling",
            )
        elif rtype == "category_in":
            cats = ", ".join(str(c).upper() for c in rule.get("categories", []))
            _add_item(
                required,
                seen,
                f"Category certificate ({cats})" if cats else "Category certificate",
                "required",
                COMMON_GUIDANCE["category_proof"],
                "Category eligibility rule",
            )
        elif rtype == "disability_min":
            _add_item(
                required,
                seen,
                f"Disability certificate (>= {rule.get('minimum', '')}%)",
                "required",
                COMMON_GUIDANCE["disability_proof"],
                "Disability threshold rule",
            )
        elif rtype == "circumstance_in":
            _add_item(
                required,
                seen,
                "Supporting documentation for special family circumstance",
                "required",
                COMMON_GUIDANCE["special_circumstance_proof"],
                "Special circumstance rule",
            )
        elif rtype == "yes_no":
            field = rule.get("field")
            if field in ("aicte_approved", "recognised_institution", "notified_premier_institution"):
                _add_item(
                    required,
                    seen,
                    "Admission proof / bonafide enrollment and institution recognition verification",
                    "required",
                    COMMON_GUIDANCE["enrollment_proof"] + " " + COMMON_GUIDANCE["institution_approval"],
                    f"Institution verification ({field})",
                )
        elif rtype == "other_award":
            _add_item(
                check_with_provider,
                seen,
                "Non-overlapping scholarship declaration (if requested by portal)",
                "check_with_provider",
                "Check whether the portal requires a signed self-declaration or institution undertaking.",
                "Other scholarship restriction",
            )
        elif rtype == "manual":
            _add_item(
                check_with_provider,
                seen,
                f"Verify provider requirement: {rule.get('label', 'Scheme-specific check')}",
                "check_with_provider",
                str(rule.get("detail") or COMMON_GUIDANCE["provider_specific"]),
                "Manual verification note in catalogue",
            )

    # 3. Grounded text signals from recorded rules/exceptions
    combined_text = " ".join([
        str(scholarship.get("eligibility_rules") or ""),
        str(scholarship.get("exceptions") or ""),
        str(scholarship.get("income_limit_text") or ""),
        str(scholarship.get("description") or ""),
    ]).casefold()

    if "admission letter" in combined_text or "fee receipt" in combined_text or "enrolled" in combined_text:
        _add_item(
            required,
            seen,
            "Current admission letter or fee receipt",
            "required",
            COMMON_GUIDANCE["enrollment_proof"],
            "Mentioned in official guidelines summary",
        )

    if "crisis" in combined_text and "preference" in combined_text:
        _add_item(
            optional,
            seen,
            "Supporting proof of personal or family crisis (if applicable)",
            "optional",
            "Recorded as a preference rather than mandatory; submit only if applicable.",
            "Recorded exception / preference note",
        )

    if "aptitude test" in combined_text:
        _add_item(
            check_with_provider,
            seen,
            "Mandatory aptitude test registration / admit schedule",
            "check_with_provider",
            "Check official portal dates and instructions for the mandatory aptitude assessment.",
            "Mentioned in recorded scheme description",
        )

    if "attendance" in combined_text:
        _add_item(
            check_with_provider,
            seen,
            "Attendance / satisfactory progress certification from institution",
            "check_with_provider",
            "Confirm attendance verification process required by the provider for renewal or disbursement.",
            "Mentioned in recorded eligibility rules",
        )

    # Always advise confirming portal-specific items before submission
    _add_item(
        check_with_provider,
        seen,
        "Confirm exact document formats, bank details, and portal deadlines on the official website",
        "check_with_provider",
        COMMON_GUIDANCE["provider_specific"],
        "Official portal verification",
    )

    return {
        "scholarship_id": scholarship.get("id"),
        "scheme_code": scholarship.get("scheme_code"),
        "scholarship_name": scholarship.get("name") or "Scholarship",
        "official_application_url": scholarship.get("official_application_url"),
        "official_source_url": scholarship.get("official_source_url"),
        "privacy_notice": (
            "ScholarGo never collects or stores uploaded identity or financial documents. "
            "Always confirm exact document rules and country-specific procedures on the official provider page."
        ),
        "required": required,
        "optional": optional,
        "check_with_provider": check_with_provider,
    }
