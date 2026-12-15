"""Create a static doctor snapshot from the public UMC doctor directory.

The snapshot is intentionally not a live dependency of the application. Run this
script when the team wants to refresh data/doctors.csv, review the diff, and then
seed the database. It only stores public name, title, department and profile URL.
"""
from __future__ import annotations

import argparse
import csv
import re
import ssl
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://bvdaihoc.com.vn/tim-kiem"
FIELDS = ["full_name", "title", "department_name", "price", "source_url"]


def clean(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unescape(value)).strip()


def fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "MedBooking data snapshot/1.0"})
    context = ssl._create_unverified_context()
    with urlopen(request, timeout=30, context=context) as response:
        return response.read().decode("utf-8", errors="replace")


def crawl(html: str, existing: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    pattern = re.compile(
        r'<div[^>]*class="[^"]*label-3[^"]*"[^>]*>(?P<title>[^<]+)</div>\s*'
        r'<a[^>]+href="(?P<href>/bac-si/[^"#]+)"[^>]*>(?P<name>[^<]+)</a>\s*'
        r'<div[^>]*class="[^"]*label-3[^"]*"[^>]*>(?P<department>[^<]+)</div>',
        re.I | re.S,
    )
    for match in pattern.finditer(html):
        source_url = "https://bvdaihoc.com.vn" + match.group("href")
        title, full_name, department = (clean(match.group(key)) for key in ("title", "name", "department"))
        if not full_name or source_url in found:
            continue
        old = existing.get(source_url, {})
        found[source_url] = {
            "full_name": full_name,
            "title": title,
            "department_name": department or old.get("department_name", "Khoa Khám bệnh"),
            "price": old.get("price", "300000"),
            "source_url": source_url,
        }
    return sorted(found.values(), key=lambda row: row["full_name"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=SOURCE)
    parser.add_argument("--out", default=str(ROOT / "data" / "doctors.csv"))
    args = parser.parse_args()

    existing: dict[str, dict[str, str]] = {}
    output = Path(args.out)
    if output.exists():
        with output.open(encoding="utf-8-sig", newline="") as handle:
            existing = {row.get("source_url", ""): row for row in csv.DictReader(handle)}

    crawled = crawl(fetch(args.url), existing)
    merged = {**existing, **{row["source_url"]: row for row in crawled}}
    rows = sorted(merged.values(), key=lambda row: row["full_name"])
    if not rows:
        raise SystemExit("Không tìm thấy hồ sơ bác sĩ. Không ghi đè snapshot hiện tại.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} doctors to {output}")


if __name__ == "__main__":
    main()
