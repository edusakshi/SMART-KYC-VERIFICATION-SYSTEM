FROM python:3.11-slim

WORKDIR /app

# Tesseract is a system binary, not a pip package - pytesseract just calls
# out to it, so it must be installed at the OS level here.
RUN apt-get update && \
    apt-get install -y --no-install-recommends tesseract-ocr && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
