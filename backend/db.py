import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
if not SCHEMA_PATH.exists():
    # Compatibility with the uploaded project archive, where schema.sql
    # was placed at the project root.
    SCHEMA_PATH = BASE_DIR / "schema.sql"


def database_path():
    override = os.environ.get("SCHOLARGO_DATABASE")
    if override:
        return Path(override)
    return BASE_DIR / "database" / "scholargo.db"


def get_db_connection():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 15000")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    from update_database import migrate

    migrate()


if __name__ == "__main__":
    initialize_database()
    print("ScholarGo database initialized successfully!")
