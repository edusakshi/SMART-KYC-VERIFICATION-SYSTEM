"""
Generates simple synthetic "ID card" images purely for testing the OCR
pipeline end-to-end. These are NOT real documents and contain no real
personal data - just plain text drawn on a plain background so Tesseract
has something realistic-shaped to read.

Run with: python3 scripts/generate_samples.py
"""
import os
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_documents")


def make_card(filename: str, lines: list[str]):
    img = Image.new("RGB", (600, 350), color="white")
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
    except Exception:
        font = ImageFont.load_default()

    y = 40
    for line in lines:
        draw.text((40, y), line, fill="black", font=font)
        y += 60

    draw.rectangle([(10, 10), (590, 340)], outline="black", width=3)

    path = os.path.join(OUT_DIR, filename)
    img.save(path)
    print(f"Wrote {path}")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)

    make_card(
        "sample_pan_valid.png",
        ["INCOME TAX DEPARTMENT", "GOVT OF INDIA", "Rahul Sharma", "ABCDE1234F", "DOB: 15/06/1995"],
    )

    make_card(
        "sample_aadhaar_valid.png",
        ["GOVERNMENT OF INDIA", "Priya Verma", "3456 7890 1234", "DOB: 22/11/1998"],
    )

    make_card(
        "sample_pan_name_mismatch.png",
        ["INCOME TAX DEPARTMENT", "GOVT OF INDIA", "Amit Kumar", "ABCDE1234F", "DOB: 03/03/1990"],
    )

    make_card(
        "sample_pan_bad_format.png",
        ["INCOME TAX DEPARTMENT", "GOVT OF INDIA", "Neha Singh", "NOT-A-VALID-NUMBER"],
    )
