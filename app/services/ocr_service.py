"""
Thin wrapper around pytesseract so the rest of the app never imports
pytesseract/PIL directly. That makes it trivial to swap in a cloud OCR
provider (AWS Textract, Google Vision) later without touching any other
file - only this module would change.
"""
import io
import logging

from PIL import Image
import pytesseract

logger = logging.getLogger(__name__)


class OCRError(Exception):
    """Raised when the uploaded file can't be read as an image or OCR fails outright."""


def extract_text_from_image(file_bytes: bytes) -> str:
    """
    Runs OCR on raw image bytes and returns the extracted text.
    Raises OCRError on a genuinely unreadable file (corrupt upload etc.) -
    callers should catch this and return a clean 4xx, not a 500.
    """
    try:
        image = Image.open(io.BytesIO(file_bytes))
        image = image.convert("L")  # grayscale improves OCR accuracy on scanned IDs
    except Exception as exc:
        raise OCRError(f"Could not read uploaded file as an image: {exc}") from exc

    try:
        text = pytesseract.image_to_string(image)
    except Exception as exc:
        logger.error(f"Tesseract OCR failed: {exc}")
        raise OCRError(f"OCR engine failed to process the image: {exc}") from exc

    return text.strip()
