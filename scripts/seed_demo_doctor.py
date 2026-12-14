"""Create a separate fictional doctor for the local Docker Compose demo."""

import argparse
import json
from pathlib import Path
import secrets
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx
import psycopg

from seed import ROOT, clear_catalog_cache, database_url
from demo_profile import demo_profile


def demo_url(key: str, port: int) -> str:
    url = urlsplit(database_url(key))
    userinfo = url.netloc.rsplit("@", 1)[0]
    return urlunsplit((url.scheme, f"{userinfo}@127.0.0.1:{port}", url.path, url.query, url.fragment))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-port", type=int, default=8080)
    parser.add_argument("--postgres-port", type=int, default=5432)
    args = parser.parse_args()
    credentials_path = ROOT / ".pytest_cache" / f"medbooking-doctor-{args.gateway_port}.json"
    credentials_path.parent.mkdir(exist_ok=True)
    with (
        httpx.Client(base_url=f"http://127.0.0.1:{args.gateway_port}", timeout=10, trust_env=False) as gateway,
        psycopg.connect(demo_url("CATALOG_DB_URL", args.postgres_port)) as catalog,
    ):
        department = catalog.execute("SELECT id FROM departments ORDER BY name, id LIMIT 1").fetchone()
        if department is None:
            raise SystemExit("Run scripts/seed.py on the demo catalog first.")
        if credentials_path.exists():
            credentials = json.loads(credentials_path.read_text(encoding="utf-8"))
        else:
            credentials = {
                "email": f"medbooking-doctor-demo-{uuid4().hex[:10]}@example.com",
                "password": secrets.token_urlsafe(20),
                "full_name": "Bác sĩ MedBooking Demo",
                "doctor_id": str(uuid4()),
            }
            credentials_path.write_text(json.dumps(credentials, ensure_ascii=False, indent=2), encoding="utf-8")
        body = {key: credentials[key] for key in ("email", "password")}
        login = gateway.post("/api/auth/login", json=body)
        if login.status_code == 401:
            gateway.post("/api/auth/register", json={**body, "role": "DOCTOR", "full_name": credentials["full_name"]}).raise_for_status()
            login = gateway.post("/api/auth/login", json=body)
        session = login.raise_for_status().json()
        account = session["user"]
        if account["role"] != "DOCTOR":
            raise SystemExit("The saved account does not have the DOCTOR role.")
        if not account["profile_complete"]:
            gateway.put("/api/auth/me/profile", json=demo_profile(credentials["full_name"]),
                        headers={"Authorization": "Bearer " + session["access_token"]}).raise_for_status()
        catalog.execute(
            "INSERT INTO doctors (id, user_id, department_id, full_name, title, price, is_active) "
            "VALUES (%s, %s, %s, %s, 'Hồ sơ thử nghiệm', 200000, true) ON CONFLICT (id) DO NOTHING",
            (credentials["doctor_id"], account["id"], department[0], credentials["full_name"]),
        )
        actual = catalog.execute("SELECT user_id FROM doctors WHERE id = %s", (credentials["doctor_id"],)).fetchone()
        if actual != (account["id"],):
            raise SystemExit("The demo profile is linked to another account. No profile was changed.")
    clear_catalog_cache()
    print(f"Demo doctor: {credentials['full_name']}. Login details: {credentials_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
