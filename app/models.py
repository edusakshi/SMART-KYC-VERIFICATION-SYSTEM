import enum
from datetime import datetime

from sqlalchemy import Column, Integer, String, DateTime, Enum, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship

from app.database import Base


class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class DocumentType(str, enum.Enum):
    pan = "pan"
    aadhaar = "aadhaar"
    passport = "passport"


class VerificationVerdict(str, enum.Enum):
    verified = "verified"
    needs_review = "needs_review"
    rejected = "rejected"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(Enum(UserRole), default=UserRole.user, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    verifications = relationship(
        "VerificationRecord", foreign_keys="VerificationRecord.owner_id", back_populates="owner"
    )


class VerificationRecord(Base):
    """
    One row per document verification attempt - this table IS the audit
    trail. Nothing here is ever deleted; a resubmission creates a new row.
    """
    __tablename__ = "verification_records"

    id = Column(Integer, primary_key=True, index=True)

    document_type = Column(Enum(DocumentType), nullable=False)
    claimed_name = Column(String, nullable=False)

    extracted_text = Column(Text, nullable=True)
    extracted_name_guess = Column(String, nullable=True)
    extracted_id_number = Column(String, nullable=True)

    format_valid = Column(String, nullable=True)   # "true" / "false" (kept as string for SQLite compatibility)
    name_match_score = Column(Integer, nullable=True)  # 0-100

    ai_reasoning = Column(Text, nullable=True)
    flags = Column(JSON, nullable=True)  # list of human-readable reason strings

    verdict = Column(Enum(VerificationVerdict), default=VerificationVerdict.needs_review, nullable=False)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", foreign_keys=[owner_id], back_populates="verifications")
