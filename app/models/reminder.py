"""Reminder and alert model."""

import enum
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class ReminderType(str, enum.Enum):
    DEADLINE_1DAY = "1_day_before_closing"
    PRE_BID_MEETING = "pre_bid_meeting"
    MISSED_TENDER = "missed_tender"
    RESULT_AVAILABLE = "result_available"
    CUSTOM = "custom"


class Reminder(Base):
    __tablename__ = "reminders"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(Integer, ForeignKey("tenders.id"), nullable=False)
    reminder_type = Column(Enum(ReminderType), nullable=False)
    message = Column(Text, nullable=False)
    remind_at = Column(DateTime, nullable=False)
    is_sent = Column(Boolean, default=False)
    is_dismissed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    tender = relationship("Tender", back_populates="reminders")
