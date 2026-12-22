def _seed_if_empty():
    from db import get_db_connection

    conn = get_db_connection()
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM scholarships"
        ).fetchone()[0]
    finally:
        conn.close()

    if count == 0:
        seed_path = BACKEND_DIR / "seed.py"
        if seed_path.exists():
            runpy.run_path(str(seed_path), run_name="__main__")

        from seed_reviewer_demo import seed_reviewer_demo_database

        seed_reviewer_demo_database(
            db_path=os.environ["SCHOLARGO_DATABASE"]
        )


try:
    _seed_if_empty()
except Exception:
    logging.exception("ScholarGO automatic database seeding failed.")
