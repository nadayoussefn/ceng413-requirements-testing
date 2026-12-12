"""Small schema upgrades for tables that already exist in a deployed database.

`db.create_all()` creates missing tables but never adds columns to a table that
already exists. The first deploy created `test_case` with only `id` and `title`,
so the columns Member 2 added for FR-09 are added here. Safe to run on every
start: it only adds columns that are missing.

Each statement is a fixed string written below (no string building, no user
input), run as DDL, so nothing from outside can change the SQL.
"""
from sqlalchemy import DDL, inspect

ADDED_COLUMNS = {
    "test_case": {
        "project_id": "ALTER TABLE test_case ADD COLUMN project_id INTEGER REFERENCES project(id)",
        "description": "ALTER TABLE test_case ADD COLUMN description TEXT DEFAULT ''",
        "preconditions": "ALTER TABLE test_case ADD COLUMN preconditions TEXT DEFAULT ''",
        "created_at": "ALTER TABLE test_case ADD COLUMN created_at TIMESTAMP WITH TIME ZONE",
    },
}


def add_missing_columns(engine):
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, statement in columns.items():
                if name not in existing:
                    conn.execute(DDL(statement))
