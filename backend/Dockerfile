FROM python:3.11-slim

WORKDIR /app

# Dépendances système pour pytesseract
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-fra \
    tesseract-ocr-ara \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Timeout étendu + retries pour les connexions lentes
RUN pip install --no-cache-dir --timeout 300 --retries 5 -r requirements.txt

COPY . .

RUN mkdir -p uploads/cin uploads/carte_grise uploads/vignette uploads/constat uploads/facture uploads/autre uploads/devis uploads/polices

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
