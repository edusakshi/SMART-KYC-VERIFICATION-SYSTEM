"""
Deterministic, explainable validation rules - deliberately kept separate
from the AI service. These checks never depend on an external API call,
so they always run even if Gemini is down, and their pass/fail reasoning
is fully auditable (a regulator or reviewer can see exactly why a document
was flagged, not just "the AI said so").
"""
import re
from difflib import SequenceMatcher
from typing import Optional

from app.models import DocumentType

PAN_REGEX = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
AADHAAR_REGEX = re.compile(r"\b[2-9][0-9]{3}\s?[0-9]{4}\s?[0-9]{4}\b")
# Loose passport pattern: 1 letter + 7 digits (India), kept permissive since
# formats vary a lot by country and this is a demo-scale rule.
PASSPORT_REGEX = re.compile(r"\b[A-PR-WYa-pr-wy][0-9]{7}\b")

# Very rough "looks like a person's name" line: 2+ capitalized words.
NAME_LINE_REGEX = re.compile(r"\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)+)\b")


def _extract_id_number(document_type: DocumentType, text: str) -> Optional[str]:
    pattern = {
        DocumentType.pan: PAN_REGEX,
        DocumentType.aadhaar: AADHAAR_REGEX,
        DocumentType.passport: PASSPORT_REGEX,
    }[document_type]

    match = pattern.search(text.upper())
    return match.group(0) if match else None


# Lines matching any of these (case-insensitive) are document boilerplate,
# never a person's name - skip them when guessing the name line.
_BOILERPLATE_KEYWORDS = (
    "income tax", "department", "govt", "government", "india", "unique identification",
    "authority", "permanent account", "date of birth", "dob", "male", "female",
    "signature", "address", "republic",
)


def _extract_name_guess(text: str) -> Optional[str]:
    """
    Best-effort guess at the printed name: the first line that looks like
    "Firstname Lastname" and isn't obvious document boilerplate (headers
    like "INCOME TAX DEPARTMENT" also match a naive "2+ capitalized words"
    pattern, so those need to be explicitly excluded). This is intentionally
    simple - real KYC systems use layout-aware OCR (field bounding boxes)
    rather than plain text, which is a limitation worth calling out
    explicitly rather than hiding.
    """
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(keyword in stripped.lower() for keyword in _BOILERPLATE_KEYWORDS):
            continue
        match = NAME_LINE_REGEX.search(stripped)
        if match:
            return match.group(1)
    return None


def _name_similarity(claimed_name: str, extracted_name: Optional[str]) -> int:
    """Returns a 0-100 similarity score between claimed and extracted names."""
    if not extracted_name:
        return 0
    ratio = SequenceMatcher(None, claimed_name.lower().strip(), extracted_name.lower().strip()).ratio()
    return round(ratio * 100)


def validate_document(document_type: DocumentType, claimed_name: str, extracted_text: str) -> dict:
    """
    Runs all rule-based checks and returns a structured result:
    {
        "id_number": str | None,
        "format_valid": bool,
        "name_guess": str | None,
        "name_match_score": int,
        "flags": [str, ...]   # human-readable reasons, empty if all checks pass
    }
    """
    flags = []

    id_number = _extract_id_number(document_type, extracted_text)
    format_valid = id_number is not None
    if not format_valid:
        flags.append(f"Could not find a valid-looking {document_type.value.upper()} number in the document.")

    name_guess = _extract_name_guess(extracted_text)
    name_match_score = _name_similarity(claimed_name, name_guess)

    if name_guess is None:
        flags.append("Could not confidently extract a name from the document.")
    elif name_match_score < 60:
        flags.append(
            f"Name on document ('{name_guess}') does not closely match the provided name "
            f"('{claimed_name}') - similarity {name_match_score}%."
        )

    return {
        "id_number": id_number,
        "format_valid": format_valid,
        "name_guess": name_guess,
        "name_match_score": name_match_score,
        "flags": flags,
    }
