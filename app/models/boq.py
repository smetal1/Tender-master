"""Bill of Quantities (BOQ) item extraction model."""

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class BOQItem(Base):
    __tablename__ = "boq_items"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(Integer, ForeignKey("tenders.id"), nullable=False)
    item_number = Column(String(50))
    description = Column(Text, nullable=False)
    unit = Column(String(50))
    quantity = Column(Float)
    estimated_unit_rate = Column(Float)
    estimated_total = Column(Float)
    our_unit_rate = Column(Float)
    our_total = Column(Float)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    tender = relationship("Tender", back_populates="boq_items")
