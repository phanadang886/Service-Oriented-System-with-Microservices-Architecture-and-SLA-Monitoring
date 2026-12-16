import os

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from services.common.database import postgres_pool_options

url = os.getenv("BOOKING_DATABASE_URL") or os.getenv("BOOKING_DB_URL") or "postgresql+asyncpg:///booking_db"
if url.startswith("postgresql://"):
    url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

engine = create_async_engine(url, pool_pre_ping=True, **postgres_pool_options(url, "booking"))
sessions = async_sessionmaker(engine, expire_on_commit=False)


async def get_db():
    async with sessions() as session:
        yield session
