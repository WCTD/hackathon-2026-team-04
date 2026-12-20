
from db import get_db_connection

# These are discovery portals, not individual scholarships.
# They are stored separately from the scholarship catalogue.

portals = [
    {
        "name": "National Scholarship Portal",
        "description": (
            "Official Government of India portal for discovering "
            "and accessing scholarship schemes. Individual scheme "
            "eligibility and awards vary."
        ),
        "official_url": "https://scholarships.gov.in/",
        "last_verified": "Not independently verified",
        "note": (
            "Students should check individual scheme guidelines "
            "and application dates on the official portal."
        )
    },
    {
        "name": "myScheme",
        "description": (
            "Government of India platform for discovering "
            "government schemes and checking eligibility."
        ),
        "official_url": "https://www.myscheme.gov.in/",
        "last_verified": "Not independently verified",
        "note": (
            "Check the official scheme information before applying."
        )
    }
]

connection = get_db_connection()

try:
    for portal in portals:
        connection.execute(
            """
            INSERT INTO discovery_portals (
                name,
                description,
                official_url,
                last_verified,
                note
            )
            VALUES (
                :name,
                :description,
                :official_url,
                :last_verified,
                :note
            )
            ON CONFLICT(name) DO UPDATE SET
                description = excluded.description,
                official_url = excluded.official_url,
                note = excluded.note
            """,
            portal
        )

    connection.commit()
    print("Discovery portals added successfully!")

except Exception:
    connection.rollback()
    raise

finally:
    connection.close()
