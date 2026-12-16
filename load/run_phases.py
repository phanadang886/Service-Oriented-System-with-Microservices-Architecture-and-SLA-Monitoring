"""Drive Locust through the three phases from README §7.1.

    python load/run_phases.py --users 200

Phase 1 ramps from 1 user to the base load, phase 2 holds it for five
minutes, phase 3 ramps to the peak. Locust's own --autostart cannot express
a hold followed by a second ramp, so this runner calls the Locust REST API.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from load.shape import PhaseConfig, target_at

ROOT = Path(__file__).resolve().parents[1]


def call(locust_url: str, path: str, fields: dict | None = None, method: str | None = None) -> dict:
    """Call the Locust web API.

    Locust reads /swarm and /stop from form-encoded bodies, not JSON: a JSON
    body is accepted with HTTP 200 and the message "Missing or invalid
    user_count or spawn_rate", which silently leaves the swarm stopped.
    """
    data = urlencode(fields).encode() if fields is not None else None
    request = Request(
        locust_url.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method=method or ("POST" if data is not None else "GET"),
    )
    with urlopen(request, timeout=20) as response:
        body = response.read() or b"{}"
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {"raw": body.decode(errors="replace")}


PERCENTILE_KEYS = ("response_time_percentile_0.95", "response_time_percentile_95")


def percentile(row: dict) -> float:
    """Locust changed this key name between releases; accept both."""
    for key in PERCENTILE_KEYS:
        if key in row:
            return round(row[key] or 0, 3)
    return 0.0


def stats_snapshot(locust_url: str) -> dict:
    payload = call(locust_url, "/stats/requests")
    overall = next((row for row in payload.get("stats", []) if row["name"] == "Aggregated"), {})
    return {
        "users": payload.get("user_count"),
        "rps": payload.get("total_rps"),
        "fail_ratio": payload.get("fail_ratio"),
        "p95": percentile(overall),
        "rows": [
            {
                "name": row["name"],
                "requests": row["num_requests"],
                "failures": row["num_failures"],
                "p95": percentile(row),
            }
            for row in payload.get("stats", [])
            if row["name"] != "Aggregated"
        ],
    }


def phase_row(second: int, users: int, spawn: float, config: PhaseConfig) -> str:
    if second <= config.ramp_seconds:
        phase = "ramp"
    elif second <= config.ramp_seconds + config.hold_seconds:
        phase = "hold"
    else:
        phase = "ramp2"
    return f"{second:>4}s {phase:<6} users={users:<4} spawn={spawn:>5.1f}"


def swarm_fields(users: int, spawn: float, host: str | None = None) -> dict:
    """Build the /swarm form body.

    An empty ``host`` is not "keep the current host": Locust stores it and
    then every task fails with "You must specify the base host". So the field
    is only sent when a host is really configured.
    """
    fields = {"user_count": users, "spawn_rate": spawn}
    if host:
        fields["host"] = host
    return fields


def run(locust_url: str, config: PhaseConfig, sample_seconds: int) -> dict:
    call(locust_url, "/swarm", swarm_fields(1, 1))
    started = time.monotonic()
    samples = []
    last_sample = -sample_seconds
    while True:
        elapsed = int(time.monotonic() - started)
        step = target_at(elapsed, config)
        if step is None:
            break
        users, spawn = step
        call(locust_url, "/swarm", swarm_fields(users, spawn))
        print(phase_row(elapsed, users, spawn, config), flush=True)
        if elapsed - last_sample >= sample_seconds:
            last_sample = elapsed
            snapshot = stats_snapshot(locust_url)
            samples.append({"second": elapsed, **snapshot})
            print(f"     rps={snapshot['rps']} p95={snapshot['p95']} fail%={snapshot['fail_ratio']}", flush=True)
        time.sleep(1)
    summary = stats_snapshot(locust_url)
    call(locust_url, "/stop", {}, method="POST")
    return {"config": config.__dict__, "summary": summary, "samples": samples}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the three-phase Locust profile.")
    parser.add_argument("--locust-url", default="http://127.0.0.1:8089")
    parser.add_argument("--users", type=int, default=None, help="Overrides LOAD_BASE_USERS")
    parser.add_argument("--peak-users", type=int, default=None, help="Overrides LOAD_PEAK_USERS")
    parser.add_argument("--sample-seconds", type=int, default=10)
    parser.add_argument("--out", default=str(ROOT / "load" / ".result.json"))
    args = parser.parse_args()

    config = PhaseConfig.from_env()
    if args.users is not None:
        config = PhaseConfig(**{**config.__dict__, "base_users": args.users})
    if args.peak_users is not None:
        config = PhaseConfig(**{**config.__dict__, "peak_users": args.peak_users})
    if config.peak_users < config.base_users:
        print("peak must be >= base", file=sys.stderr)
        return 2

    try:
        result = run(args.locust_url, config, args.sample_seconds)
    except URLError as error:
        print(f"Locust is not reachable at {args.locust_url}: {error}", file=sys.stderr)
        return 1
    result["finished_at"] = datetime.now(timezone.utc).isoformat()
    Path(args.out).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"summary: rps={result['summary']['rps']} p95={result['summary']['p95']} fail%={result['summary']['fail_ratio']}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
