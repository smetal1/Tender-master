"""User model for authentication and organization profile."""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    company_name = Column(String(300), nullable=False)
    contact_person = Column(String(200))
    phone = Column(String(20))

    # Company profile for eligibility matching
    annual_turnover = Column(Float)
    years_of_experience = Column(Integer)
    certifications = Column(Text)  # JSON list of certs
    categories_of_interest = Column(Text)  # JSON list
    preferred_states = Column(Text)  # JSON list
    include_international = Column(Boolean, default=False)

    # Document templates
    company_stamp_path = Column(String(500))
    signature_path = Column(String(500))
    letterhead_path = Column(String(500))

    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    submissions = relationship("Submission", back_populates="user")
