"""Shared PostgreSQL pool settings for service processes."""

import os
from socket import gethostname

from sqlalchemy.engine import make_url


def postgres_pool_options(url: str, service: str) -> dict:
    if make_url(url).drivername != "postgresql+asyncpg":
        return {}
    size = int(os.getenv("DB_POOL_SIZE", "10"))
    overflow = int(os.getenv("DB_MAX_OVERFLOW", "20"))
    if size < 1 or overflow < 0:
        raise ValueError("DB_POOL_SIZE must be positive and DB_MAX_OVERFLOW nonnegative")
    return {
        "pool_size": size,
        "max_overflow": overflow,
        "pool_timeout": 5,
        "connect_args": {
            "timeout": 3,
            "command_timeout": 8,
            "server_settings": {"application_name": f"{service}:{gethostname()}"},
        },
    }
