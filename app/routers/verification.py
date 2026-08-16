from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app import models, schemas, auth
from app.config import settings
from app.services import ocr_service, validation_service, ai_service

router = APIRouter(prefix="/verifications", tags=["verifications"])


def _decide_verdict(rule_result: dict, ai_flags: list) -> models.VerificationVerdict:
    """
    Combines rule-based checks + AI flags into one final verdict.
    Deliberately conservative: any hard rule failure (bad format, very low
    name match) rejects outright. AI-only flags or a borderline name match
    route to human review instead of an outright reject, since the AI layer
    can be wrong and a human should have the final call in ambiguous cases.
    """
    if not rule_result["format_valid"]:
        return models.VerificationVerdict.rejected
    if rule_result["name_match_score"] < 40:
        return models.VerificationVerdict.rejected
    if rule_result["name_match_score"] < 80 or ai_flags:
        return models.VerificationVerdict.needs_review
    return models.VerificationVerdict.verified


@router.post("", response_model=schemas.VerificationOut, status_code=status.HTTP_201_CREATED)
async def submit_verification(
    document_type: models.DocumentType = Form(...),
    claimed_name: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    file_bytes = await file.read()

    if len(file_bytes) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="File too large")

    try:
        extracted_text = ocr_service.extract_text_from_image(file_bytes)
    except ocr_service.OCRError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    rule_result = validation_service.validate_document(document_type, claimed_name, extracted_text)
    ai_result = ai_service.ai_cross_check(document_type.value, claimed_name, extracted_text, rule_result)

    all_flags = rule_result["flags"] + ai_result["ai_flags"]
    verdict = _decide_verdict(rule_result, ai_result["ai_flags"])

    record = models.VerificationRecord(
        document_type=document_type,
        claimed_name=claimed_name,
        extracted_text=extracted_text,
        extracted_name_guess=rule_result["name_guess"],
        extracted_id_number=rule_result["id_number"],
        format_valid=str(rule_result["format_valid"]),
        name_match_score=rule_result["name_match_score"],
        ai_reasoning=ai_result["reasoning"],
        flags=all_flags,
        verdict=verdict,
        owner_id=current_user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=List[schemas.VerificationOut])
def list_verifications(
    verdict_filter: Optional[models.VerificationVerdict] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    query = db.query(models.VerificationRecord)

    if current_user.role != models.UserRole.admin:
        query = query.filter(models.VerificationRecord.owner_id == current_user.id)

    if verdict_filter:
        query = query.filter(models.VerificationRecord.verdict == verdict_filter)

    return query.order_by(models.VerificationRecord.created_at.desc()).all()


@router.get("/{verification_id}", response_model=schemas.VerificationOut)
def get_verification(
    verification_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    record = db.query(models.VerificationRecord).filter(models.VerificationRecord.id == verification_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Verification record not found")

    if current_user.role != models.UserRole.admin and record.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this record")

    return record


@router.patch("/{verification_id}/review", response_model=schemas.VerificationOut)
def review_verification(
    verification_id: int,
    review: schemas.VerificationReviewUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.require_admin),
):
    """Lets an admin manually override the verdict - e.g. clearing a needs_review case."""
    record = db.query(models.VerificationRecord).filter(models.VerificationRecord.id == verification_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Verification record not found")

    record.verdict = review.verdict
    record.reviewed_by_id = current_user.id
    db.commit()
    db.refresh(record)
    return record


@router.get("/analytics/summary", response_model=schemas.VerificationAnalytics)
def verification_analytics(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.require_admin),
):
    total = db.query(func.count(models.VerificationRecord.id)).scalar()

    by_verdict_rows = (
        db.query(models.VerificationRecord.verdict, func.count(models.VerificationRecord.id))
        .group_by(models.VerificationRecord.verdict)
        .all()
    )
    by_doc_type_rows = (
        db.query(models.VerificationRecord.document_type, func.count(models.VerificationRecord.id))
        .group_by(models.VerificationRecord.document_type)
        .all()
    )

    return schemas.VerificationAnalytics(
        total_verifications=total,
        by_verdict={v.value: count for v, count in by_verdict_rows},
        by_document_type={d.value: count for d, count in by_doc_type_rows},
    )
