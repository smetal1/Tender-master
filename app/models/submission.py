"""Tender submission tracking model."""

import enum
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class SubmissionStatus(str, enum.Enum):
    DRAFT = "draft"
    PREPARING = "preparing"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    AWARDED = "awarded"


class Submission(Base):
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(Integer, ForeignKey("tenders.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(Enum(SubmissionStatus), default=SubmissionStatus.DRAFT)
    bid_amount = Column(Float)
    technical_score = Column(Float)
    financial_score = Column(Float)
    overall_rank = Column(Integer)
    submission_date = Column(DateTime)
    result_date = Column(DateTime)
    result_notes = Column(Text)
    auto_response_text = Column(Text)
    reference_number = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tender = relationship("Tender", back_populates="submissions")
    user = relationship("User", back_populates="submissions")
