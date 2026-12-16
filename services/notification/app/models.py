"""Tables owned by Notification."""
from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("status IN ('SENT', 'FAILED')", name="ck_notifications_status"),
    )

    event_id = mapped_column(Uuid, primary_key=True)
    recipient_id = mapped_column(Uuid, primary_key=True)
    event_type = mapped_column(String(32), nullable=False)
    recipient_role = mapped_column(String(16), nullable=False)
    channel = mapped_column(String(16), nullable=False)
    status = mapped_column(String(16), nullable=False)
    attempts = mapped_column(Integer, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    deleted_at = mapped_column(DateTime(timezone=True), nullable=True)


class DeadLetterEvent(Base):
    __tablename__ = "dead_letter_events"

    stream_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reason: Mapped[str] = mapped_column(Text)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
