"""
Uses Gemini as a second-opinion reviewer on top of the deterministic rule
checks in validation_service.py. It looks at the raw OCR text plus the
rule-based findings and writes a short plain-language explanation, and can
flag issues regex alone would miss (e.g. an obviously fake-looking layout,
inconsistent dates, a name that's a near-miss like a typo vs an alias).

This call fails soft: if Gemini is unavailable, the API still returns a
verdict based purely on the rule-based checks, with a note that AI review
was skipped. A KYC pipeline should never go fully down just because one
third-party model API is having an outage.
"""
import json
import logging

import google.generativeai as genai

from app.config import settings

logger = logging.getLogger(__name__)

_configured = False


def _ensure_configured():
    global _configured
    if not _configured and settings.gemini_api_key:
        genai.configure(api_key=settings.gemini_api_key)
        _configured = True


def ai_cross_check(document_type: str, claimed_name: str, extracted_text: str, rule_result: dict) -> dict:
    """
    Returns {"reasoning": str | None, "ai_flags": list[str]}.
    Never raises - returns a safe default with a note if the AI call fails.
    """
    default = {
        "reasoning": "AI review was skipped (no Gemini API key configured or call failed); "
                     "verdict is based on rule-based checks only.",
        "ai_flags": [],
    }

    if not settings.gemini_api_key:
        logger.warning("GEMINI_API_KEY not set; skipping AI cross-check.")
        return default

    try:
        _ensure_configured()
        model = genai.GenerativeModel("gemini-1.5-flash")

        prompt = f"""You are a KYC document review assistant for a financial services company.
You are given OCR-extracted text from an identity document, the name the applicant claims,
and the results of automated format/name-match checks. Look for anything inconsistent or
suspicious that the automated checks might have missed (e.g. mismatched dates, garbled or
implausible text suggesting a low-quality or altered document, a name that looks like a
plausible typo vs one that looks unrelated).

Respond ONLY with valid JSON, no markdown, in this exact shape:
{{"reasoning": "<1-3 sentence plain-language explanation>", "ai_flags": ["<short flag>", ...]}}
If nothing looks wrong beyond what's already flagged, return an empty ai_flags list.

Document type: {document_type}
Claimed name: {claimed_name}
OCR extracted text:
---
{extracted_text}
---
Automated rule-check results: {json.dumps(rule_result)}
"""
        response = model.generate_content(prompt)
        raw = response.text.strip().replace("```json", "").replace("```", "").strip()
        parsed = json.loads(raw)

        return {
            "reasoning": parsed.get("reasoning", default["reasoning"]),
            "ai_flags": parsed.get("ai_flags", []),
        }

    except Exception as exc:  # noqa: BLE001 - must never crash the request
        logger.error(f"AI cross-check failed: {exc}")
        return default
