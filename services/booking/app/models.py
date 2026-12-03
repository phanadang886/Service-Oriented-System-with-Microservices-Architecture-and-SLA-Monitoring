from sqlalchemy import BigInteger, Column, DateTime, Identity, MetaData, String, Table, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

appointments = Table(
    "appointments", metadata,
    Column("id", Uuid, primary_key=True),
    Column("patient_id", Uuid, nullable=False),
    Column("doctor_id", Uuid, nullable=False),
    Column("slot_id", Uuid, nullable=False),
    Column("status", String(16), nullable=False),
    Column("note", Text),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("snapshot", JSONB),
    Column("cancel_reason", Text),
)

outbox = Table(
    "booking_outbox", metadata,
    Column("sequence", BigInteger, Identity(), primary_key=True),
    Column("event", JSONB, nullable=False),
)
