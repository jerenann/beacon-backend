import sqlite3
from contextlib import closing
from pathlib import Path

from app.database import engine


def columns(connection, table):
    return {
        row[1]
        for row in connection.execute(
            f'PRAGMA table_info("{table}")'
        )
    }


def add_column(connection, table, name, definition):
    if name not in columns(connection, table):
        connection.execute(
            f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'
        )
        print(f"Added {table}.{name}")
    else:
        print(f"Already present: {table}.{name}")


def main():
    if engine.dialect.name != "sqlite":
        raise SystemExit("Stopped: this migration is for SQLite only.")

    database_name = engine.url.database

    if not database_name or database_name == ":memory:":
        raise SystemExit("Stopped: a file-based database is required.")

    path = Path(database_name).resolve()

    if not path.is_file():
        raise SystemExit(f"Stopped: database not found: {path}")

    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")

        required_tables = {
            "users",
            "students",
            "teaching_classes",
            "risk_thresholds",
        }

        existing_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if not required_tables.issubset(existing_tables):
            raise RuntimeError(
                "Database differs from the inspected database. Stop here."
            )

        required_class_columns = {
            "id", "department", "program", "batch",
            "semester", "section", "advisor_id",
        }

        if not required_class_columns.issubset(
            columns(connection, "teaching_classes")
        ):
            raise RuntimeError(
                "Unexpected teaching_classes schema. Stop here."
            )

        users_before = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        thresholds_before = connection.execute(
            "SELECT COUNT(*) FROM risk_thresholds"
        ).fetchone()[0]

        try:
            connection.execute("BEGIN IMMEDIATE")

            add_column(
                connection, "users", "department",
                "VARCHAR(100)"
            )

            add_column(
                connection, "students", "class_id",
                "INTEGER REFERENCES teaching_classes(id)"
            )

            # Match fields already present in the current Python model.
            add_column(
                connection, "students", "batch",
                "VARCHAR(20)"
            )
            add_column(
                connection, "students", "class_name",
                "VARCHAR(20)"
            )

            add_column(
                connection, "teaching_classes", "is_active",
                "BOOLEAN NOT NULL DEFAULT 1"
            )

            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS
                uq_teaching_class_identity
                ON teaching_classes (
                    department, program, batch, semester, section
                )
                """
            )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS ix_students_class_id
                ON students (class_id)
                """
            )

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:
                raise RuntimeError(
                    f"Foreign-key violations found: {violations}"
                )

            users_after = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

            thresholds_after = connection.execute(
                "SELECT COUNT(*) FROM risk_thresholds"
            ).fetchone()[0]

            if (
                users_before != users_after
                or thresholds_before != thresholds_after
            ):
                raise RuntimeError("Unexpected record-count change.")

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        print(f"\nDatabase: {path}")
        print(f"User accounts preserved: {users_after}")
        print(f"Threshold configurations preserved: {thresholds_after}")
        print("Foreign-key violations: 0")
        print("Class-structure migration complete.")
        print("No tables or existing records were deleted.")


if __name__ == "__main__":
    main()