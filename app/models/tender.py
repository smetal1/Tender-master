"""Tender model for storing aggregated tender data."""

import enum
from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


class TenderStatus(str, enum.Enum):
    OPEN = "open"
    CLOSING_SOON = "closing_soon"
    CLOSED = "closed"
    AWARDED = "awarded"
    CANCELLED = "cancelled"


class TenderSource(str, enum.Enum):
    GEM = "GeM"
    CPPP = "CPPP"
    IREPS = "IREPS"
    STATE_PORTAL = "State Portal"
    TED_EUROPA = "TED Europa"
    UNGM = "UNGM"
    WORLD_BANK = "World Bank"
    ADB = "ADB"
    MANUAL = "Manual"


class Tender(Base):
    __tablename__ = "tenders"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(String(100), unique=True, index=True, nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text)
    organization = Column(String(300))
    department = Column(String(300))
    category = Column(String(200))
    sub_category = Column(String(200))

    # Location
    country = Column(String(100), default="India")
    state = Column(String(100))
    city = Column(String(100))
    is_international = Column(Boolean, default=False)

    # Financial
    estimated_value = Column(Float)
    currency = Column(String(10), default="INR")
    emd_amount = Column(Float)
    tender_fee = Column(Float)
    bg_percentage = Column(Float)

    # Dates
    published_date = Column(DateTime)
    submission_deadline = Column(DateTime, nullable=False)
    opening_date = Column(DateTime)
    pre_bid_meeting_date = Column(DateTime)

    # Status & source
    status = Column(Enum(TenderStatus), default=TenderStatus.OPEN)
    source = Column(Enum(TenderSource), default=TenderSource.MANUAL)
    source_url = Column(String(500))

    # Eligibility
    eligibility_criteria = Column(Text)
    required_documents = Column(Text)
    minimum_turnover = Column(Float)
    minimum_experience_years = Column(Integer)
    required_certifications = Column(Text)

    # AI fields
    ai_eligibility_score = Column(Float)
    ai_eligibility_report = Column(Text)
    ai_is_disqualified = Column(Boolean, default=False)
    ai_disqualification_reason = Column(Text)
    ai_recommended_l1_low = Column(Float)
    ai_recommended_l1_high = Column(Float)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_bookmarked = Column(Boolean, default=False)

    # Relationships
    submissions = relationship("Submission", back_populates="tender")
    documents = relationship("Document", back_populates="tender")
    competitor_bids = relationship("CompetitorBid", back_populates="tender")
    boq_items = relationship("BOQItem", back_populates="tender")
    reminders = relationship("Reminder", back_populates="tender")
