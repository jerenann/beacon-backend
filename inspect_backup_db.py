import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from app.database import engine


def quote_identifier(value):
    return '"' + value.replace('"', '""') + '"'


def main():
    if engine.dialect.name != "sqlite":
        raise SystemExit(
            "Stopped: the configured database is not SQLite. "
            "No backup or database changes were made."
        )

    database_name = engine.url.database

    if not database_name or database_name == ":memory:":
        raise SystemExit(
            "Stopped: no file-based SQLite database is configured."
        )

    database_path = Path(database_name).expanduser().resolve()

    if not database_path.is_file():
        raise SystemExit(
            f"Stopped: database file does not exist:\n{database_path}\n"
            "No empty database was created."
        )

    backup_dir = Path(__file__).resolve().parent / "backups"
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / f"beacon_before_class_{timestamp}.sqlite3"
    report_path = backup_dir / f"database_report_{timestamp}.json"

    source_uri = database_path.as_uri() + "?mode=ro"

    with closing(
        sqlite3.connect(source_uri, uri=True)
    ) as source:
        with closing(sqlite3.connect(backup_path)) as destination:
            source.backup(destination)

            integrity = [
                row[0]
                for row in destination.execute(
                    "PRAGMA integrity_check"
                ).fetchall()
            ]

            if integrity != ["ok"]:
                raise RuntimeError(
                    f"Backup integrity check failed: {integrity}"
                )

            tables = [
                row[0]
                for row in destination.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                      AND name NOT LIKE 'sqlite_%'
                    ORDER BY name
                    """
                ).fetchall()
            ]

            report = {
                "database_path": str(database_path),
                "backup_path": str(backup_path),
                "backup_size_bytes": backup_path.stat().st_size,
                "backup_integrity": integrity,
                "foreign_key_violations": [
                    list(row)
                    for row in destination.execute(
                        "PRAGMA foreign_key_check"
                    ).fetchall()
                ],
                "tables": {},
            }

            for table in tables:
                quoted = quote_identifier(table)

                columns = [
                    {
                        "name": row[1],
                        "type": row[2],
                        "not_null": bool(row[3]),
                        "default": row[4],
                        "primary_key_position": row[5],
                    }
                    for row in destination.execute(
                        f"PRAGMA table_info({quoted})"
                    ).fetchall()
                ]

                row_count = destination.execute(
                    f"SELECT COUNT(*) FROM {quoted}"
                ).fetchone()[0]

                schema_row = destination.execute(
                    """
                    SELECT sql FROM sqlite_master
                    WHERE type = 'table' AND name = ?
                    """,
                    (table,),
                ).fetchone()

                report["tables"][table] = {
                    "row_count": row_count,
                    "columns": columns,
                    "create_sql": schema_row[0] if schema_row else None,
                    "indexes": [
                        list(row)
                        for row in destination.execute(
                            f"PRAGMA index_list({quoted})"
                        ).fetchall()
                    ],
                }

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"Database inspected: {database_path}")
    print(f"Verified backup: {backup_path}")
    print(f"Report saved: {report_path}")
    print(f"Backup integrity: {report['backup_integrity']}")
    print(
        "Foreign-key violations:",
        len(report["foreign_key_violations"]),
    )

    print("\nTABLE SUMMARY")
    for table, details in report["tables"].items():
        names = ", ".join(
            column["name"] for column in details["columns"]
        )
        print(f"\n{table}: {details['row_count']} rows")
        print(f"Columns: {names}")

    print("\nInspection and backup complete.")
    print("The original database was opened read-only.")


if __name__ == "__main__":
    main()