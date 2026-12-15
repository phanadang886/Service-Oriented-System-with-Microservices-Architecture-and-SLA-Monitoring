from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, ForeignKey, Identity, Integer, MetaData, String, Table, Text, Uuid, func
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
    Column("branch_id", Uuid),
    Column("scheduled_at", DateTime(timezone=True)),
    Column("appointment_type", String(16), server_default="REQUESTED", nullable=False),
    Column("checked_in_at", DateTime(timezone=True)),
    Column("checked_in_by", Uuid),
)

outbox = Table(
    "booking_outbox", metadata,
    Column("sequence", BigInteger, Identity(), primary_key=True),
    Column("event", JSONB, nullable=False),
)

ratings = Table(
    "appointment_ratings", metadata,
    Column("appointment_id", Uuid, ForeignKey("appointments.id", ondelete="CASCADE"), primary_key=True),
    Column("doctor_id", Uuid, nullable=False, index=True),
    Column("score", Integer, nullable=False),
    CheckConstraint("score BETWEEN 1 AND 5", name="ck_appointment_rating_score"),
)

reviews = Table(
    "service_reviews", metadata,
    Column("id", Uuid, primary_key=True),
    Column("patient_id", Uuid, nullable=False, index=True),
    Column("department_id", Uuid, nullable=False, index=True),
    Column("doctor_id", Uuid, nullable=True, index=True),
    Column("score", Integer, nullable=False),
    Column("review", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    CheckConstraint("score BETWEEN 1 AND 5", name="ck_service_review_score"),
)
