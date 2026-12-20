
from db import get_db_connection

connection = get_db_connection()

query = """
SELECT name
FROM sqlite_master
WHERE type = 'table'
ORDER BY name
"""

tables = connection.execute(query).fetchall()

print("\nSCHOLARGO DATABASE TABLES:")

for table in tables:
    print("-", table["name"])

connection.close()
