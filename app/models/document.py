"""Document management model."""

import enum
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class DocumentType(str, enum.Enum):
    PQC = "PQC"
    EMD = "EMD"
    BG = "Bank Guarantee"
    TECHNICAL_BID = "Technical Bid"
    FINANCIAL_BID = "Financial Bid"
    COVER_LETTER = "Cover Letter"
    EXPERIENCE_CERT = "Experience Certificate"
    TURNOVER_CERT = "Turnover Certificate"
    AUTHORIZATION = "Authorization Letter"
    OTHER = "Other"


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(Integer, ForeignKey("tenders.id"), nullable=False)
    doc_type = Column(Enum(DocumentType), nullable=False)
    filename = Column(String(500), nullable=False)
    file_path = Column(String(500), nullable=False)
    is_signed = Column(Integer, default=0)  # 0=unsigned, 1=signed, 2=stamped
    signed_path = Column(String(500))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    tender = relationship("Tender", back_populates="documents")
