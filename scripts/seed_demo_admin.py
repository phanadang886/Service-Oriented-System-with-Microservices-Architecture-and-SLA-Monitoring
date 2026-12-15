"""Provision a password-backed ADMIN account for the local demo."""

import argparse
import json
import secrets
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import bcrypt
import httpx
import psycopg

from seed import ROOT, database_url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-port", type=int, default=18081)
    parser.add_argument("--postgres-port", type=int, default=15433)
    args = parser.parse_args()

    directory = ROOT / ".pytest_cache"
    directory.mkdir(exist_ok=True)
    path = directory / f"medbooking-admin-{args.gateway_port}.json"
    if path.exists():
        account = json.loads(path.read_text(encoding="utf-8"))
    else:
        account = {
            "id": str(uuid4()),
            "email": f"admin-demo-{uuid4().hex[:10]}@example.com",
            "password": secrets.token_urlsafe(24),
        }
        path.write_text(json.dumps(account, indent=2), encoding="utf-8")

    url = urlsplit(database_url("AUTH_DB_URL"))
    auth_db = urlunsplit((
        url.scheme,
        f"{url.netloc.rsplit('@', 1)[0]}@127.0.0.1:{args.postgres_port}",
        url.path,
        url.query,
        url.fragment,
    ))
    with psycopg.connect(auth_db) as conn:
        stored = conn.execute(
            "SELECT email, role::text FROM users WHERE id = %s", (account["id"],)
        ).fetchone()
        if stored is None:
            hashed = bcrypt.hashpw(account["password"].encode(), bcrypt.gensalt()).decode()
            conn.execute(
                "INSERT INTO users (id,email,hashed_password,full_name,role,created_at,updated_at) "
                "VALUES (%s,%s,%s,%s,'ADMIN',now(),now())",
                (account["id"], account["email"], hashed, "Quản trị MedBooking Demo"),
            )
        elif stored != (account["email"], "ADMIN"):
            raise SystemExit("Existing account differs from the demo settings; no account was changed.")

    gateway = f"http://127.0.0.1:{args.gateway_port}"
    with httpx.Client(base_url=gateway, timeout=8, trust_env=False) as api:
        login = api.post("/api/auth/login", json={key: account[key] for key in ("email", "password")})
        login.raise_for_status()
        if login.json()["user"]["id"] != account["id"]:
            raise SystemExit("The gateway and Auth database must belong to the same demo project.")
    print(f"Admin demo account: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
