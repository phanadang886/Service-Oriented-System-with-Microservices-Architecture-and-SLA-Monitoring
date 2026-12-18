"""Nap du lieu mau cho he thong dat lich kham.

Chay tu thu muc goc du an:
    python scripts/seed.py              # nap them, bo qua ban ghi da co
    python scripts/seed.py --reset      # xoa du lieu cu roi nap lai
    python scripts/seed.py --check-idempotent  # chay them mot luot de kiem tra

Du lieu that: khoa va bac si trong data/*.csv (nguon ghi o data/SOURCES.md).
Du lieu mo phong: gia kham, khung gio, tai khoan thu nghiem, lich hen thu.

Script chay tren may lap trinh vien, ngoai mang Docker, nen host mac dinh la
localhost. Trong container phai dat ALEMBIC_DB_HOST=postgres.
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import sys
import uuid
from contextlib import ExitStack, closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"

# Gio lam viec mo phong: sang 8:00-11:00, chieu 14:00-17:00, moi khung 30 phut.
MORNING_HOURS = (8, 9, 10)
AFTERNOON_HOURS = (14, 15, 16)
SLOT_MINUTES = 30
SLOT_DAYS = 10

TEST_PATIENTS = 10
TEST_APPOINTMENTS = 20

VN_TZ = timezone(timedelta(hours=7))
SEED_TABLES = {
    "booking": ("appointments",),
    "catalog": ("time_slots", "doctors", "departments"),
    "auth": ("users",),
}


def database_url(env_name: str) -> str:
    """Doc chuoi ket noi cua mot service, bo phan driver cua SQLAlchemy.

    psycopg nhan thang "postgresql://", khong hieu hau to "+asyncpg"/"+psycopg".
    """
    url = os.getenv(env_name)
    if not url:
        raise RuntimeError(f"{env_name} chua duoc dat trong .env")

    url = url.replace("postgresql+asyncpg://", "postgresql://")
    url = url.replace("postgresql+psycopg://", "postgresql://")

    in_container = Path("/.dockerenv").exists()
    host = os.getenv("ALEMBIC_DB_HOST") or ("postgres" if in_container else "localhost")

    parts = urlsplit(url)
    port = parts.port or 5432
    userinfo = parts.netloc.rsplit("@", 1)[0] if "@" in parts.netloc else ""
    netloc = f"{userinfo}@{host}:{port}" if userinfo else f"{host}:{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def read_csv(name: str) -> list[dict[str, str]]:
    path = DATA_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Khong thay {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def fake_password_hash() -> str:
    """Hash gia de tai khoan thu khong dang nhap duoc bang mat khau that.

    Khong import bcrypt: script chi can mot chuoi hop le, va tai khoan benh nhan
    duoc tao cho muc dich do tai, khong phai de dang nhap thu cong.
    """
    return "$2b$12$" + uuid.uuid4().hex[:53]


def reset(conns: dict[str, psycopg.Connection]) -> None:
    """Xoa du lieu theo thu tu phu thuoc khoa ngoai."""
    for service, tables in SEED_TABLES.items():
        with conns[service].cursor() as cur:
            # Chi dung ten bang co dinh ben tren; khong xoa lan sang bang khac.
            cur.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY")
    with conns["booking"].cursor() as cur:
        cur.execute("SELECT to_regclass(%s)", ("public.booking_outbox",))
        if cur.fetchone()[0] is not None:
            cur.execute("TRUNCATE booking_outbox RESTART IDENTITY")


def missing_seed_tables(conns: dict[str, psycopg.Connection]) -> list[str]:
    missing = []
    for service, tables in SEED_TABLES.items():
        with conns[service].cursor() as cur:
            for table in tables:
                cur.execute("SELECT to_regclass(%s)", (f"public.{table}",))
                if cur.fetchone()[0] is None:
                    missing.append(f"{service}: {table}")
    return missing


def seed_departments(conn: psycopg.Connection) -> dict[str, str]:
    """Tra ve map ten khoa -> id."""
    rows = read_csv("departments.csv")
    mapping: dict[str, str] = {}

    with conn.cursor() as cur:
        for row in rows:
            department_id = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO departments (id, name, description)
                VALUES (%s, %s, %s)
                ON CONFLICT (name) DO UPDATE SET description = EXCLUDED.description
                RETURNING id
                """,
                (department_id, row["name"], row.get("description") or None),
            )
            mapping[row["name"]] = cur.fetchone()[0]

    return mapping


def seed_doctors(conn: psycopg.Connection, departments: dict[str, str]) -> list[str]:
    rows = read_csv("doctors.csv")
    doctor_ids: list[str] = []

    with conn.cursor() as cur:
        for row in rows:
            dept_id = departments.get(row["department_name"])
            if dept_id is None:
                raise ValueError(f"Khoa khong ton tai: {row['department_name']}")

            # Khoa nay chua co rang buoc unique tren (full_name, department_id),
            # nen phai tu tra cuu de chay lai khong sinh ban ghi trung.
            cur.execute(
                """
                SELECT id FROM doctors
                WHERE full_name = %s AND department_id = %s
                LIMIT 1
                """,
                (row["full_name"], dept_id),
            )
            existing = cur.fetchone()
            if existing:
                doctor_ids.append(existing[0])
                continue

            cur.execute(
                """
                INSERT INTO doctors
                    (id, user_id, department_id, full_name, title, price, is_active)
                VALUES (%s, NULL, %s, %s, %s, %s, TRUE)
                RETURNING id
                """,
                (
                    str(uuid.uuid4()),
                    dept_id,
                    row["full_name"],
                    row["title"],
                    int(row["price"]),
                ),
            )
            doctor_ids.append(cur.fetchone()[0])

    return doctor_ids


def build_slot_times(first_day: date | None = None) -> list[tuple[datetime, datetime]]:
    """Sinh khung giờ cho 10 ngày liên tiếp để dễ demo, kể cả cuối tuần.

    Lịch nghỉ/thứ Bảy, Chủ nhật là quy tắc vận hành có thể cấu hình ở tầng
    bệnh viện. Bộ seed dùng cho demo không tự loại ngày cuối tuần; ngày nào có
    khung giờ được mở trong Catalog thì ngày đó được phép đặt.
    """
    if first_day is None:
        first_day = datetime.now(VN_TZ).date() + timedelta(days=1)
    result: list[tuple[datetime, datetime]] = []
    day = datetime.combine(first_day, datetime.min.time(), tzinfo=VN_TZ) - timedelta(days=1)
    days = 0

    while days < SLOT_DAYS:
        day += timedelta(days=1)
        days += 1
        for hour in MORNING_HOURS + AFTERNOON_HOURS:
            for minute in (0, SLOT_MINUTES):
                start = day.replace(hour=hour, minute=minute)
                end = start + timedelta(minutes=SLOT_MINUTES)
                result.append((start, end))

    return result


def seed_window_start(conn: psycopg.Connection, doctor_ids: list[str]) -> date | None:
    """Giu moc lich da co cua cac bac si trong CSV khi chay lai khong reset."""
    if not doctor_ids:
        return None
    placeholders = ", ".join(["%s"] * len(doctor_ids))
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT start_time FROM time_slots WHERE doctor_id IN ({placeholders}) "
            "ORDER BY start_time LIMIT 1",
            tuple(doctor_ids),
        )
        earliest = cur.fetchone()
    return earliest[0].astimezone(VN_TZ).date() if earliest else None


def seed_general_practice(conn: psycopg.Connection) -> int:
    """Chi mot nhom bac si Khoa Kham benh nhan lich kham dinh ky."""
    with conn.cursor() as cur:
        cur.execute("UPDATE doctors SET is_general_practice = FALSE WHERE is_general_practice")
        cur.execute(
            """
            UPDATE doctors SET is_general_practice = TRUE
            WHERE id IN (
                SELECT d.id FROM doctors d
                JOIN departments dep ON dep.id = d.department_id
                WHERE dep.name = 'Khoa Khám bệnh' AND d.is_active
                ORDER BY d.full_name, d.id LIMIT 6
            )
            """
        )
        return cur.rowcount

def seed_slots(
    conn: psycopg.Connection,
    doctor_ids: list[str],
    times: list[tuple[datetime, datetime]] | None = None,
) -> list[tuple[str, str]]:
    """Tra ve danh sach (slot_id, doctor_id) de dung cho lich hen thu.

    Khung gio chua co rang buoc unique, nen kiem tra tung khung theo bac si.
    Dung lai khung trung khop, bo qua khung chong lan va them khung con thieu.
    """
    if times is None:
        times = build_slot_times()
    slots: list[tuple[str, str]] = []
    now = datetime.now(timezone.utc)

    with conn.cursor() as cur:
        for doctor_id in doctor_ids:
            cur.execute(
                "SELECT id, start_time, end_time, is_available FROM time_slots "
                "WHERE doctor_id = %s ORDER BY id",
                (doctor_id,),
            )
            existing = {
                (start, end): (slot_id, available)
                for slot_id, start, end, available in cur.fetchall()
            }

            for start, end in times:
                if (start, end) in existing:
                    slot_id, available = existing[start, end]
                    if available:
                        slots.append((slot_id, doctor_id))
                    continue
                if any(old_start < end and old_end > start for old_start, old_end in existing):
                    continue
                slot_id = str(uuid.uuid4())
                cur.execute(
                    """
                    INSERT INTO time_slots
                        (id, doctor_id, start_time, end_time, is_available, created_at)
                    VALUES (%s, %s, %s, %s, TRUE, %s)
                    """,
                    (slot_id, doctor_id, start, end, now),
                )
                existing[start, end] = (slot_id, True)
                slots.append((slot_id, doctor_id))

    return slots


def seed_users(conn: psycopg.Connection) -> tuple[list[str], dict[str, str]]:
    """Tao 1 ADMIN, 1 DOCTOR mau va mot so benh nhan thu.

    Tra ve (danh sach patient_id, map email -> id).
    """
    now = datetime.now(timezone.utc)
    patients: list[str] = []
    by_email: dict[str, str] = {}

    accounts = [
        ("admin@example.com", "Quan Tri Vien", "ADMIN"),
        ("doctor@example.com", "Bac Si Mau", "DOCTOR"),
    ]
    accounts += [
        (f"patient{i:02d}@example.com", f"Benh Nhan Thu {i:02d}", "PATIENT")
        for i in range(1, TEST_PATIENTS + 1)
    ]

    with conn.cursor() as cur:
        for email, full_name, role in accounts:
            user_id = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO users
                    (id, email, hashed_password, full_name, role, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (email) DO NOTHING
                RETURNING id
                """,
                (user_id, email, fake_password_hash(), full_name, role, now, now),
            )
            created = cur.fetchone()
            if created is None:
                cur.execute("SELECT id FROM users WHERE email = %s", (email,))
                user_id = cur.fetchone()[0]
            else:
                user_id = created[0]

            by_email[email] = user_id
            if role == "PATIENT":
                patients.append(user_id)

    return patients, by_email


def seed_appointments(
    conn: psycopg.Connection,
    slots: list[tuple[str, str]],
    patients: list[str],
) -> int:
    """Tao lich hen thu tren cac khung gio con trong.

    Database la thu quyet dinh: unique partial index se tu choi neu mot khung
    gio da co lich CONFIRMED, va script bo qua dong do.
    """
    if not slots or not patients:
        return 0

    rng = random.Random(20261124)  # cung cach chon khi danh sach khung gio khong doi
    chosen = rng.sample(slots, k=min(TEST_APPOINTMENTS, len(slots)))
    created = 0

    with conn.cursor() as cur:
        for index, (slot_id, doctor_id) in enumerate(chosen):
            patient_id = rng.choice(patients)
            # Khung da co lich (CONFIRMED hoac CANCELLED) thi bo qua de chay
            # lai khong sinh ban ghi trung.
            cur.execute(
                "SELECT 1 FROM appointments WHERE slot_id = %s LIMIT 1",
                (slot_id,),
            )
            if cur.fetchone():
                continue

            # Gia lap mot phan lich da huy de du lieu co ca hai trang thai.
            status = "CANCELLED" if index % 5 == 0 else "CONFIRMED"
            cur.execute(
                """
                INSERT INTO appointments
                    (id, patient_id, doctor_id, slot_id, status, note)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    str(uuid.uuid4()),
                    patient_id,
                    doctor_id,
                    slot_id,
                    status,
                    "Lich hen thu nghiem",
                ),
            )
            if cur.rowcount:
                created += 1

    return created


def clear_catalog_cache() -> None:
    """Xoa cache danh muc de giao dien thay du lieu vua nap.

    Catalog cache ket qua 5 phut; neu khong xoa, API van tra danh sach rong.
    Loi Redis khong lam hong viec nap du lieu, chi canh bao.
    """
    try:
        import redis
    except ImportError:
        print("  (bo qua: chua cai thu vien redis)")
        return

    url = os.getenv("REDIS_URL")
    if not url:
        return

    in_container = Path("/.dockerenv").exists()
    if not in_container:
        # .env dat host "redis" (ten service trong Compose); chay tren may
        # Windows phai doi sang localhost vi ten do chi phan giai trong mang Docker.
        parts = urlsplit(url)
        port = parts.port or 6379
        netloc = f"localhost:{port}"
        if parts.username:
            userinfo = parts.username + (f":{parts.password}" if parts.password else "")
            netloc = f"{userinfo}@{netloc}"
        url = urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))

    try:
        client = redis.from_url(url, socket_connect_timeout=2)
        keys = list(client.scan_iter("catalog:*"))
        if keys:
            client.delete(*keys)
        print(f"  da xoa {len(keys)} key cache")
    except Exception as exc:  # noqa: BLE001 - cache khong phai dieu kien bat buoc
        print(f"  (khong xoa duoc cache: {exc})")


def verify(conns: dict[str, psycopg.Connection]) -> dict[str, int]:
    result: dict[str, int] = {}
    queries = {
        "catalog": [
            ("departments", "SELECT count(*) FROM departments"),
            ("doctors", "SELECT count(*) FROM doctors"),
            ("time_slots", "SELECT count(*) FROM time_slots"),
        ],
        "auth": [("users", "SELECT count(*) FROM users")],
        "booking": [
            ("appointments", "SELECT count(*) FROM appointments"),
            ("confirmed", "SELECT count(*) FROM appointments WHERE status = 'CONFIRMED'"),
        ],
    }

    for name, statements in queries.items():
        with conns[name].cursor() as cur:
            for label, sql in statements:
                cur.execute(sql)
                result[label] = cur.fetchone()[0]

    return result


def seed_all(
    conns: dict[str, psycopg.Connection],
    times: list[tuple[datetime, datetime]] | None = None,
    start: date | None = None,
) -> list[tuple[datetime, datetime]]:
    print("Nap khoa...")
    departments = seed_departments(conns["catalog"])
    print(f"  {len(departments)} khoa")

    print("Nap bac si...")
    doctor_ids = seed_doctors(conns["catalog"], departments)
    print(f"  {len(doctor_ids)} bac si")

    print("Danh dau bac si kham dinh ky...")
    print(f"  {seed_general_practice(conns['catalog'])} bac si")

    print("Nap khung gio...")
    if times is None:
        if start is not None:
            times = build_slot_times(start)
        else:
            # Giu moc lich da co khi nap lai khong reset, de chay lai khong sinh them khung.
            times = build_slot_times(seed_window_start(conns["catalog"], doctor_ids))
    slots = seed_slots(conns["catalog"], doctor_ids, times)
    print(f"  {len(slots)} khung gio kha dung cho lich hen thu")

    print("Nap tai khoan thu nghiem...")
    patients, _ = seed_users(conns["auth"])
    print(f"  {len(patients)} benh nhan + 1 bac si + 1 quan tri")

    print("Nap lich hen thu...")
    created = seed_appointments(conns["booking"], slots, patients)
    print(f"  {created} lich hen moi")
    return times


def main() -> int:
    parser = argparse.ArgumentParser(description="Nap du lieu mau cho he thong.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Xoa toan bo du lieu trong cac bang seed truoc khi nap. Chi dung voi DB thu nghiem.",
    )
    parser.add_argument(
        "--check-idempotent",
        action="store_true",
        help="Nap lai khong reset, so sanh so dong va hoan tac luot kiem tra.",
    )
    parser.add_argument(
        "--start-date",
        type=date.fromisoformat,
        default=None,
        metavar="YYYY-MM-DD",
        help="Ngay dau tien khi nap khung gio (mac dinh: ngay mai; khong tu loai cuoi tuan).",
    )
    args = parser.parse_args()

    with ExitStack() as stack:
        conns = {
            service: stack.enter_context(closing(psycopg.connect(
                database_url(f"{service.upper()}_DB_URL"), autocommit=False,
            )))
            for service in SEED_TABLES
        }
        missing = missing_seed_tables(conns)
        if missing:
            print(f"Thieu bang: {', '.join(missing)}. Chay alembic upgrade head cho service tuong ung.",
                  file=sys.stderr)
            return 1

        if args.reset:
            print("Xoa du lieu cu...")
            reset(conns)

        times = seed_all(conns, start=args.start_date)
        counts = verify(conns)
        # Luu du lieu duoc tham chieu truoc, lich hen sau. Moi DB co transaction rieng.
        committed = []
        for service in ("auth", "catalog", "booking"):
            try:
                conns[service].commit()
            except psycopg.Error as exc:
                print(
                    f"Loi commit {service}: {exc}. Da commit: {', '.join(committed) or '(khong)'}. "
                    "Kiem tra lai du lieu truoc khi chay tiep.",
                    file=sys.stderr,
                )
                return 1
            committed.append(service)

        print("Xoa cache danh muc...")
        clear_catalog_cache()

        print("\nKet qua trong database:")
        for label, count in counts.items():
            print(f"  {label:12} {count}")

        if args.check_idempotent:
            print("\nKiem tra luot 2 (khong reset)...")
            seed_all(conns, times, start=args.start_date)
            checked = verify(conns)
            for conn in conns.values():
                conn.rollback()
            changed = [
                f"{label}: {count} -> {checked[label]}"
                for label, count in counts.items() if checked[label] != count
            ]
            if changed:
                print(f"KHONG DAT: {', '.join(changed)}. Da hoan tac luot 2.", file=sys.stderr)
                return 1
            print("DAT: luot 2 khong doi so ban ghi.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
