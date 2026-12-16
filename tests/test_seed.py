"""Test the seed CLI with isolated, in-memory tables (no Docker or project DB)."""

import sqlite3
import sys
from datetime import datetime, timezone

import pytest

from scripts import seed


class SeedCursor(sqlite3.Cursor):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def execute(self, sql, parameters=()):
        # Translate PostgreSQL syntax to run the seed against disposable tables.
        if sql == "SELECT to_regclass(%s)":
            return super().execute(
                "SELECT (SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?)",
                (parameters[0].removeprefix("public."),),
            )
        if sql.startswith("TRUNCATE "):
            tables = sql.split(" RESTART IDENTITY", 1)[0].removeprefix("TRUNCATE ")
            for table in tables.split(", "):
                super().execute(f"DELETE FROM {table}")
            return self
        values = tuple(value.isoformat() if isinstance(value, datetime) else value for value in parameters)
        return super().execute(sql.replace("%s", "?"), values)


class SeedConnection(sqlite3.Connection):
    def cursor(self):
        return super().cursor(factory=SeedCursor)

    def commit(self):
        if getattr(self, "fail_commit", False):
            raise seed.psycopg.OperationalError("test commit failure")
        return super().commit()


@pytest.fixture
def seed_cli(monkeypatch):
    schemas = {
        "auth": "CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT UNIQUE, "
        "hashed_password TEXT, full_name TEXT, role TEXT, created_at TEXT, updated_at TEXT);",
        "catalog": "CREATE TABLE departments (id TEXT PRIMARY KEY, name TEXT UNIQUE, description TEXT);"
        "CREATE TABLE doctors (id TEXT PRIMARY KEY, user_id TEXT, department_id TEXT, "
        "full_name TEXT, title TEXT, price INTEGER, is_active BOOLEAN, is_general_practice BOOLEAN DEFAULT FALSE);"
        "CREATE TABLE time_slots (id TEXT PRIMARY KEY, doctor_id TEXT, start_time TIMESTAMPTZ, "
        "end_time TIMESTAMPTZ, is_available BOOLEAN NOT NULL DEFAULT TRUE, created_at TEXT);",
        "booking": "CREATE TABLE appointments (id TEXT PRIMARY KEY, patient_id TEXT, "
        "doctor_id TEXT, slot_id TEXT, status TEXT, note TEXT);"
        "CREATE UNIQUE INDEX uniq_active_slot ON appointments (slot_id) WHERE status = 'CONFIRMED';",
    }

    def connect(name):
        return sqlite3.connect(
            f"file:{tmp_name}_{name}?mode=memory&cache=shared",
            uri=True,
            factory=SeedConnection,
            detect_types=sqlite3.PARSE_DECLTYPES,
        )

    sqlite3.register_converter("TIMESTAMPTZ", lambda value: datetime.fromisoformat(value.decode()))
    tmp_name = str(id(schemas))
    conns = {name: connect(name) for name in schemas}
    for name, schema in schemas.items():
        conns[name].executescript(schema)
        conns[name].commit()

    for name in schemas:
        monkeypatch.setenv(f"{name.upper()}_DB_URL", f"postgresql://localhost/{name}")

    def connect_from_url(url, *, autocommit):
        assert autocommit is False
        name = url.rsplit("/", 1)[1]
        conn = connect(name)
        conn.fail_commit = getattr(conns[name], "fail_commit", False)
        return conn

    monkeypatch.setattr(seed.psycopg, "connect", connect_from_url)
    monkeypatch.delenv("REDIS_URL", raising=False)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["seed.py", *args])
        return seed.main()

    yield run, conns

    for conn in conns.values():
        conn.close()


def test_seed_reset_then_rerun_keeps_expected_totals(seed_cli, capsys):
    run, conns = seed_cli
    conns["auth"].execute("INSERT INTO users (id, email) VALUES ('stale', 'stale@example.com')")
    conns["auth"].commit()

    assert run("--reset", "--check-idempotent") == 0
    assert conns["auth"].execute("SELECT id FROM users WHERE id = 'stale'").fetchone() is None
    assert seed.verify(conns) == {
        "departments": 8, "doctors": 60, "time_slots": 7200,
        "users": 12, "appointments": 20, "confirmed": 16,
    }
    assert "DAT:" in capsys.readouterr().out


def test_idempotency_check_reports_and_rolls_back_second_pass_additions(seed_cli, monkeypatch, capsys):
    run, conns = seed_cli
    original_seed_users = seed.seed_users

    def seed_users_with_regression(conn):
        prev_count = conn.execute("SELECT count(*) FROM users").fetchone()[0]
        users = original_seed_users(conn)
        if prev_count:
            conn.execute("INSERT INTO users (id, email) VALUES ('extra', 'extra@example.com')")
        return users

    monkeypatch.setattr(seed, "seed_users", seed_users_with_regression)

    assert run("--check-idempotent") == 1
    assert conns["auth"].execute("SELECT count(*) FROM users").fetchone()[0] == 12
    assert "users: 12 -> 13" in capsys.readouterr().err


def test_seed_slots_fills_missing_slot_without_recreating_existing_slot(seed_cli, monkeypatch):
    _, conns = seed_cli
    catalog = conns["catalog"]
    start = datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc)
    middle = datetime(2026, 12, 1, 1, 30, tzinfo=timezone.utc)
    end = datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc)
    catalog.execute(
        "INSERT INTO time_slots (id, doctor_id, start_time, end_time) VALUES (?, ?, ?, ?)",
        ("existing", "doctor", start.isoformat(), middle.isoformat()),
    )
    monkeypatch.setattr(seed, "build_slot_times", lambda: [(start, middle), (middle, end)])

    first = seed.seed_slots(catalog, ["doctor"])
    second = seed.seed_slots(catalog, ["doctor"])

    assert len(first) == 2
    assert first[0] == ("existing", "doctor")
    assert second == first
    assert catalog.execute("SELECT count(*) FROM time_slots").fetchone()[0] == 2


def test_seed_does_not_insert_overlapping_slots(seed_cli, monkeypatch):
    _, conns = seed_cli
    catalog = conns["catalog"]
    catalog.execute(
        "INSERT INTO time_slots (id, doctor_id, start_time, end_time) VALUES (?, ?, ?, ?)",
        ("existing", "doctor", "2026-12-01T01:15:00+00:00", "2026-12-01T01:45:00+00:00"),
    )
    monkeypatch.setattr(seed, "build_slot_times", lambda: [
        (datetime(2026, 12, 1, 8, 0, tzinfo=seed.VN_TZ), datetime(2026, 12, 1, 8, 30, tzinfo=seed.VN_TZ)),
        (datetime(2026, 12, 1, 9, 0, tzinfo=seed.VN_TZ), datetime(2026, 12, 1, 9, 30, tzinfo=seed.VN_TZ)),
    ])

    seeded = seed.seed_slots(catalog, ["doctor"])

    assert len(seeded) == 1
    assert catalog.execute("SELECT count(*) FROM time_slots").fetchone()[0] == 2


def test_failed_reset_preserves_original_rows(seed_cli, monkeypatch):
    run, conns = seed_cli
    conns["auth"].execute("INSERT INTO users (id, email) VALUES ('original', 'original@example.com')")
    conns["auth"].commit()

    def fail_booking(*_):
        raise RuntimeError("booking write failed")

    monkeypatch.setattr(seed, "seed_appointments", fail_booking)

    with pytest.raises(RuntimeError, match="booking write failed"):
        run("--reset")

    assert conns["auth"].execute("SELECT id FROM users").fetchall() == [("original",)]
    assert conns["catalog"].execute("SELECT count(*) FROM departments").fetchone()[0] == 0


def test_reset_reports_missing_migration_before_deleting(seed_cli, capsys):
    run, conns = seed_cli
    conns["booking"].execute("DROP TABLE appointments")
    conns["auth"].execute("INSERT INTO users (id, email) VALUES ('original', 'original@example.com')")
    for conn in conns.values():
        conn.commit()

    assert run("--reset") == 1
    err = capsys.readouterr().err
    assert "appointments" in err
    assert "alembic upgrade head" in err
    assert conns["auth"].execute("SELECT id FROM users").fetchall() == [("original",)]


def test_seed_keeps_same_window_on_later_day(seed_cli, monkeypatch):
    run, conns = seed_cli

    class SeedClock(datetime):
        day = 30
        month = 11

        @classmethod
        def now(cls, tz=None):
            return datetime(2026, cls.month, cls.day, 12, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(seed, "datetime", SeedClock)
    assert run() == 0
    SeedClock.day = 2
    SeedClock.month = 12
    assert run() == 0
    counts = seed.verify(conns)
    assert counts["time_slots"] == 7200
    assert counts["appointments"] == 20


def test_seed_excludes_unavailable_slot_from_appointments(seed_cli):
    _, conns = seed_cli
    start = datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc)
    end = datetime(2026, 12, 1, 1, 30, tzinfo=timezone.utc)
    conns["catalog"].execute(
        "INSERT INTO time_slots (id, doctor_id, start_time, end_time, is_available) VALUES (?, ?, ?, ?, FALSE)",
        ("unavailable", "doctor", start.isoformat(), end.isoformat()),
    )

    slots = seed.seed_slots(conns["catalog"], ["doctor"], [(start, end)])
    assert seed.seed_appointments(conns["booking"], slots, ["patient"]) == 0
    assert conns["catalog"].execute("SELECT id FROM time_slots").fetchall() == [("unavailable",)]


def test_commit_failure_reports_partial_seed_and_leaves_booking_uncommitted(seed_cli, capsys):
    run, conns = seed_cli
    conns["catalog"].fail_commit = True

    assert run() == 1
    assert "Da commit: auth" in capsys.readouterr().err
    assert conns["auth"].execute("SELECT count(*) FROM users").fetchone()[0] == 12
    assert conns["booking"].execute("SELECT count(*) FROM appointments").fetchone()[0] == 0
