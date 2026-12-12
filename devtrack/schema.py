"""Small schema upgrades for tables that already exist in a deployed database.

`db.create_all()` creates missing tables but never adds columns to a table that
already exists. The first deploy created `test_case` with only `id` and `title`,
so the columns Member 2 added for FR-09 are added here. Safe to run on every
start: it only adds columns that are missing.
"""
from sqlalchemy import inspect, text

ADDED_COLUMNS = {
    "test_case": {
        "project_id": "INTEGER REFERENCES project(id)",
        "description": "TEXT DEFAULT ''",
        "preconditions": "TEXT DEFAULT ''",
        "created_at": "TIMESTAMP WITH TIME ZONE",
    },
}


def add_missing_columns(engine):
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    # Table and column names come from the constant above, never from users.
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
