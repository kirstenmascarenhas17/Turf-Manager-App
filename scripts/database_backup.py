"""Create atomic PostgreSQL backups and verify an archive in a fresh restore database."""
import argparse
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def backup(folder):
    folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = folder / f"turf-{timestamp}.dump"
    with NamedTemporaryFile(dir=folder, prefix=".turf-", suffix=".partial", delete=False) as staging:
        temporary = Path(staging.name)
    try:
        run("pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(temporary))
        run("pg_restore", "--list", str(temporary), stdout=subprocess.DEVNULL)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    print(target)


def verify(archive, database):
    if not database.startswith("turf_restore_") or not database.replace("_", "").isalnum():
        raise ValueError("Use a new database named turf_restore_<suffix>.")
    # createdb fails if the destination exists. Never restore into a pre-existing database.
    run("createdb", database)
    try:
        run("pg_restore", "--exit-on-error", "--single-transaction", "--no-owner", "--no-acl",
            "--dbname", database, str(archive))
        run("psql", "--no-psqlrc", "--set", "ON_ERROR_STOP=1", "--dbname", database, "--command",
            "SELECT version_num FROM alembic_version; SELECT count(*) FROM bookings;"
            "SELECT count(*) FROM ledger; SELECT count(*) FROM player_sessions;"
            "SELECT count(*) FROM private_matches;")
    finally:
        run("dropdb", database)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    dump = commands.add_parser("backup")
    dump.add_argument("folder", type=Path)
    restore = commands.add_parser("verify")
    restore.add_argument("archive", type=Path)
    restore.add_argument("database")
    args = parser.parse_args()
    if not os.getenv("PGHOST"):
        parser.error("Set PGHOST and the PostgreSQL connection settings.")
    if args.command == "backup":
        backup(args.folder)
    else:
        verify(args.archive, args.database)
