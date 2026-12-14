"""Provision a branch-scoped receptionist in the local demo environment."""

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
    parser.add_argument("--gateway-port", type=int, default=8080)
    parser.add_argument("--postgres-port", type=int, default=5432)
    parser.add_argument("--branch-id", default="00000000-0000-4000-8000-000000000001")
    args = parser.parse_args()
    directory = ROOT / ".pytest_cache"
    directory.mkdir(exist_ok=True)
    path = directory / f"medbooking-reception-{args.gateway_port}.json"

    gateway = f"http://127.0.0.1:{args.gateway_port}"
    with httpx.Client(base_url=gateway, timeout=8, trust_env=False) as api:
        branch = api.get(f"/api/catalog/branches/{args.branch_id}").raise_for_status().json()
        if path.exists():
            account = json.loads(path.read_text(encoding="utf-8"))
            if account["branch_id"] != branch["id"]:
                raise SystemExit("This demo account is already assigned to another branch.")
        else:
            nonce = uuid4().hex
            account = {"id": str(uuid4()), "email": f"reception-demo-{nonce[:10]}@example.com",
                       "password": secrets.token_urlsafe(24), "branch_id": branch["id"]}
            with path.open("x", encoding="utf-8") as fp:
                json.dump(account, fp, indent=2)

        url = urlsplit(database_url("AUTH_DB_URL"))
        auth_db = urlunsplit((url.scheme, f"{url.netloc.rsplit('@', 1)[0]}@127.0.0.1:{args.postgres_port}",
                              url.path, url.query, url.fragment))
        with psycopg.connect(auth_db) as conn:
            stored = conn.execute("SELECT email, role::text, branch_id FROM users WHERE id = %s", (account["id"],)).fetchone()
            if stored is None:
                hashed = bcrypt.hashpw(account["password"].encode(), bcrypt.gensalt()).decode()
                conn.execute(
                    "INSERT INTO users (id,email,hashed_password,full_name,role,branch_id,created_at,updated_at) "
                    "VALUES (%s,%s,%s,%s,'RECEPTIONIST',%s,now(),now())",
                    (account["id"], account["email"], hashed, "Lễ tân MedBooking Demo", branch["id"]),
                )
            elif stored != (account["email"], "RECEPTIONIST", branch["id"]):
                raise SystemExit("Existing account differs from the demo settings; no account was changed.")

        login = api.post("/api/auth/login", json={key: account[key] for key in ("email", "password")}).raise_for_status().json()
        if login["user"]["id"] != account["id"] or login["user"]["branch_id"] != branch["id"]:
            raise SystemExit("The gateway and Auth database must belong to the same demo project.")
    print(f"{branch['name']}: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
