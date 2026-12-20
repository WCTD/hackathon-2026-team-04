
import json
from db import get_db_connection

# Only use details already present in the project.
# Dates and scheme-specific application pages remain unverified.

PORTALS = [
    {
        "name": "National Scholarship Portal",
        "description": "Government portal for discovering and applying for eligible scholarship schemes.",
        "official_url": "https://scholarships.gov.in/",
        "last_verified": "Not verified",
        "note": "Discovery portal, not an individual scholarship."
    },
    {
        "name": "myScheme",
        "description": "Government portal for discovering schemes and checking eligibility.",
        "official_url": "https://www.myscheme.gov.in/",
        "last_verified": "Not verified",
        "note": "Discovery portal, not an individual scholarship."
    }
]

SCHOLARSHIPS = [
    {
        "scheme_code": "PM-USP-CSSS",
        "name": "PM-USP Central Sector Scholarship",
        "provider": "Ministry of Education, Government of India",
        "description": (
            "For eligible students entering regular undergraduate "
            "degree courses after Class XII. The supplied project "
            "record describes a board percentile requirement, "
            "an income ceiling and additional scheme conditions."
        ),
        "education_levels": "undergraduate",
        "eligible_states": "All India",
        "eligible_courses": "Regular undergraduate degree courses",
        "amount": "Rs. 12,000 per year (first 3 UG years)",
        "income_limit_text": "Up to Rs. 4.5 lakh per year",
        "max_family_income": 450000,
        "income_limit_inclusive": 1,
        "application_open_date": None,
        "application_deadline": None,
        "application_status": "date_unverified",
        "official_application_url": "https://scholarships.gov.in/",
        "official_source_url": "https://scholarships.gov.in/All-Scholarships",
        "last_verified": "Not verified",
        "eligibility_rules": (
            "Supplied record states above the 80th percentile "
            "of successful candidates in the relevant board; "
            "regular undergraduate study; income ceiling; "
            "and restrictions on receiving other scholarships "
            "or fee reimbursement."
        ),
        "exceptions": "Other scheme-specific conditions may apply.",
        "verification_notes": (
            "Details carried over from the existing project seed. "
            "Verify current criteria, award and application dates "
            "against the official scheme guidelines before treating "
            "this record as confirmed."
        ),
        "rules_json": {
            "academic_requirement": {
                "type": "percentile",
                "minimum": 80,
                "comparison": "above",
                "source_field_required": "board_percentile"
            },
            "income": {
                "maximum": 450000,
                "inclusive": True
            },
            "regular_undergraduate_course": True,
            "other_scholarship_restriction": True,
            "manual_verification": True
        }
    },
    {
        "scheme_code": "AICTE-SWANATH-DIPLOMA",
        "name": "AICTE Swanath Scholarship - Technical Diploma",
        "provider": "AICTE, Government of India",
        "description": (
            "For eligible diploma students in AICTE-approved "
            "institutions who satisfy the special circumstances "
            "and other conditions specified in the scheme."
        ),
        "education_levels": "diploma",
        "eligible_states": "All India",
        "eligible_courses": "AICTE-approved technical diploma",
        "amount": "Rs. 50,000 per year",
        "income_limit_text": "Up to Rs. 8 lakh per year",
        "max_family_income": 800000,
        "income_limit_inclusive": 1,
        "application_open_date": None,
        "application_deadline": None,
        "application_status": "date_unverified",
        "official_application_url": "https://scholarships.gov.in/",
        "official_source_url": "https://scholarships.gov.in/All-Scholarships",
        "last_verified": "Not verified",
        "eligibility_rules": (
            "Supplied record states AICTE-approved diploma institution, "
            "eligible special circumstances, income ceiling, and "
            "restrictions on receiving other government-sponsored "
            "scholarships."
        ),
        "exceptions": "Special circumstance categories must be checked against current AICTE guidelines.",
        "verification_notes": (
            "Details carried over from the existing project seed. "
            "Verify the current diploma-specific scheme guidelines, "
            "award and application dates before treating this record "
            "as confirmed."
        ),
        "rules_json": {
            "income": {
                "maximum": 800000,
                "inclusive": True
            },
            "institution_requirement": "AICTE-approved",
            "special_circumstances_required": True,
            "other_government_scholarship_restriction": True,
            "manual_verification": True
        }
    }
]


def seed_database():
    connection = get_db_connection()
    try:

        # Insert or update discovery portals.
        for portal in PORTALS:
            connection.execute(
                """
                INSERT INTO discovery_portals (
                    name, description, official_url,
                    last_verified, note
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    description = excluded.description,
                    official_url = excluded.official_url,
                    last_verified = excluded.last_verified,
                    note = excluded.note
                """,
                (
                    portal["name"],
                    portal["description"],
                    portal["official_url"],
                    portal["last_verified"],
                    portal["note"]
                )
            )

        # Insert or update actual scholarships.
        for item in SCHOLARSHIPS:
            values = (
                item["scheme_code"],
                item["name"],
                item["provider"],
                item["description"],
                item["education_levels"],
                item["eligible_states"],
                item["eligible_courses"],
                item["amount"],
                item["income_limit_text"],
                item["max_family_income"],
                item["income_limit_inclusive"],
                item["application_open_date"],
                item["application_deadline"],
                item["application_status"],
                item["official_application_url"],
                item["official_source_url"],
                item["last_verified"],
                item["eligibility_rules"],
                item["exceptions"],
                item["verification_notes"],
                json.dumps(item["rules_json"])
            )

            connection.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, max_family_income,
                    income_limit_inclusive, application_open_date,
                    application_deadline, application_status,
                    official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions,
                    verification_notes, rules_json
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?
                )
                ON CONFLICT(scheme_code) DO UPDATE SET
                    name = excluded.name,
                    provider = excluded.provider,
                    description = excluded.description,
                    education_levels = excluded.education_levels,
                    eligible_states = excluded.eligible_states,
                    eligible_courses = excluded.eligible_courses,
                    amount = excluded.amount,
                    income_limit_text = excluded.income_limit_text,
                    max_family_income = excluded.max_family_income,
                    income_limit_inclusive = excluded.income_limit_inclusive,
                    application_open_date = excluded.application_open_date,
                    application_deadline = excluded.application_deadline,
                    application_status = excluded.application_status,
                    official_application_url = excluded.official_application_url,
                    official_source_url = excluded.official_source_url,
                    last_verified = excluded.last_verified,
                    eligibility_rules = excluded.eligibility_rules,
                    exceptions = excluded.exceptions,
                    verification_notes = excluded.verification_notes,
                    rules_json = excluded.rules_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                values
            )

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    print("ScholarGo database seed completed.")
    print(f"Scholarship records: {len(SCHOLARSHIPS)}")
    print(f"Discovery portals: {len(PORTALS)}")


if __name__ == "__main__":
    seed_database()
