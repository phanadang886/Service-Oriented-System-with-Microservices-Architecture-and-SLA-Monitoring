"""Create a static service-price snapshot from the public UMC services page."""
from __future__ import annotations

import argparse
import json
import ssl
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://bvdaihoc.com.vn/dich-vu"


def fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "MedBooking data snapshot/1.0"})
    with urlopen(request, timeout=30, context=ssl._create_unverified_context()) as response:
        return response.read().decode("utf-8", errors="replace")


def extract_prices(html: str) -> list[dict]:
    # Next.js serializes the table as initialPrices in the server-rendered page.
    marker = r'\"initialPrices\":'
    start = html.find(marker)
    if start < 0:
        raise ValueError("Không tìm thấy initialPrices trong trang dịch vụ")
    payload = html[start + len(marker):].replace(r'\"', '"')
    values, _ = json.JSONDecoder().raw_decode(payload)
    if not isinstance(values, list):
        raise ValueError("initialPrices không phải danh sách")
    for item in values:
        item["category"] = category_for(item.get("title", ""))
    return values


def category_for(title: str) -> str:
    value = title.lower()
    if any(word in value for word in ("phòng", "giường", "nội trú", "chăm sóc người bệnh")):
        return "Điều trị nội trú"
    if any(word in value for word in ("xét nghiệm", "định lượng", "định tính", "sinh hóa", "huyết học", "vi sinh", "pcr")):
        return "Xét nghiệm"
    if any(word in value for word in ("chụp", "ct", "clvt", "mri", "siêu âm", "x-quang", "x quang")):
        return "Chẩn đoán hình ảnh"
    if any(word in value for word in ("phẫu thuật", "phẫu", "thủ thuật", "nội soi")):
        return "Phẫu thuật và thủ thuật"
    if any(word in value for word in ("khám", "tư vấn", "hội chẩn")):
        return "Khám bệnh"
    return "Dịch vụ khác"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=SOURCE)
    parser.add_argument("--out", default=str(ROOT / "data" / "service_prices.json"))
    args = parser.parse_args()
    prices = extract_prices(fetch(args.url))
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "source_url": args.url,
        "crawled_at": datetime.now(timezone.utc).isoformat(),
        "currency": "VND",
        "items": prices,
    }
    output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(prices)} service prices to {output}")


if __name__ == "__main__":
    main()
