# GÖKBÖRÜ AI — Google Cloud Run Production Dockerfile (Python 3.11 + WeasyPrint UTF-8)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    GOKBORU_DB_PATH=/tmp/gokboru_live.db

# WeasyPrint + Cairo + Pango + Türkçe UTF-8 (DejaVu) yazı tipleri
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    fonts-dejavu-core \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/requirements.txt

COPY gokboru /app/gokboru

EXPOSE 8080

# Cloud Run $PORT değişkenini otomatik enjekte eder (varsayılan 8080)
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --app-dir gokboru --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
