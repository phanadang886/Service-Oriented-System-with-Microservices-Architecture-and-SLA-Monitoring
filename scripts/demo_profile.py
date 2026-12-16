"""Synthetic profile data for demo scripts and integration tests only."""


def demo_profile(full_name: str) -> dict[str, str]:
    return {
        "full_name": full_name,
        "date_of_birth": "1990-01-01",
        "phone": "0900000000",
        "gender": "PREFER_NOT_TO_SAY",
        "province": "Hà Nội",
        "ward": "Cầu Giấy",
        "address": "Địa chỉ hư cấu dùng cho kiểm thử",
    }
