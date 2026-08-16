from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, ConfigDict

from app.models import UserRole, DocumentType, VerificationVerdict


# ---------- Auth ----------

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: UserRole = UserRole.user


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    role: UserRole
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Verification ----------

class VerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    document_type: DocumentType
    claimed_name: str
    extracted_text: Optional[str]
    extracted_name_guess: Optional[str]
    extracted_id_number: Optional[str]
    format_valid: Optional[str]
    name_match_score: Optional[int]
    ai_reasoning: Optional[str]
    flags: Optional[List[str]]
    verdict: VerificationVerdict
    owner_id: int
    reviewed_by_id: Optional[int]
    created_at: datetime
    updated_at: datetime


class VerificationReviewUpdate(BaseModel):
    verdict: VerificationVerdict


class VerificationAnalytics(BaseModel):
    total_verifications: int
    by_verdict: dict
    by_document_type: dict
