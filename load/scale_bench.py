"""Scale booking-service for the Week 4 replica comparison.

The comparison changes one thing between runs: the number of Booking
replicas. Everything else (commit, load profile, gateway config, data set)
must stay the same. This module only builds and runs the scale command so a
mistyped project name cannot scale the demo stack by accident.

    python load/scale_bench.py --project slo-week4-meas --replicas 3
    python load/scale_bench.py --project slo-week4-meas --replicas 1
"""
from __future__ import annotations

import argparse
import subprocess
import sys

DEMO_PROJECT = "serviceorientedsystemwithmicroservicesarchitecture-andslamonitoring"
COMPOSE_FILES = ("-f", "docker-compose.yml", "-f", "load/docker-compose.load.yml")


def replicas_to_restore(_applied: int) -> int:
    """After a measurement the stack always returns to the demo shape."""
    return 1


def scale_command(project: str, replicas: int) -> list[str]:
    if project == DEMO_PROJECT:
        raise ValueError("refusing to scale the demo stack; use a measurement Compose project")
    if replicas < 1:
        raise ValueError("replicas must be at least 1")
    return [
        "docker", "compose", "-p", project, *COMPOSE_FILES,
        "up", "-d", "--no-deps", "--no-build",
        "--scale", f"booking-service={replicas}", "booking-service",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Scale booking-service on a measurement stack.")
    parser.add_argument("--project", required=True)
    parser.add_argument("--replicas", type=int, required=True)
    args = parser.parse_args()
    command = scale_command(args.project, args.replicas)
    print(" ".join(command), flush=True)
    return subprocess.call(command)


if __name__ == "__main__":
    sys.exit(main())
