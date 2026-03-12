"""Competitor tracking and bid history models."""

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class Competitor(Base):
    __tablename__ = "competitors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(300), nullable=False, index=True)
    registration_number = Column(String(100))
    category = Column(String(200))
    avg_bid_amount = Column(Float)
    win_rate = Column(Float)
    total_bids = Column(Integer, default=0)
    total_wins = Column(Integer, default=0)
    known_strengths = Column(Text)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    bids = relationship("CompetitorBid", back_populates="competitor")


class CompetitorBid(Base):
    __tablename__ = "competitor_bids"

    id = Column(Integer, primary_key=True, index=True)
    competitor_id = Column(Integer, ForeignKey("competitors.id"), nullable=False)
    tender_id = Column(Integer, ForeignKey("tenders.id"), nullable=False)
    bid_amount = Column(Float)
    is_winner = Column(Boolean, default=False)
    rank = Column(Integer)
    bid_date = Column(DateTime)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    competitor = relationship("Competitor", back_populates="bids")
    tender = relationship("Tender", back_populates="competitor_bids")


from sqlalchemy import Boolean  # noqa: E402
