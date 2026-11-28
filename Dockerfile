# ---------- Stage 1: build frontend ----------
FROM node:20-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: backend runtime ----------
FROM python:3.12-slim AS backend

# System dependencies for PDF + image/SVG processing (OCR is done by OpenAI vision):
#  - poppler-utils        : pdf2image (pdftoppm/pdfinfo) for rasterizing PDFs
#  - libcairo2 + friends  : cairosvg SVG rasterization (watermarks)
#  - fonts-dejavu-core    : fallback font for text inside watermark SVGs
RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi8 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

ENV ENVIRONMENT=production \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./

# Built SPA is served by FastAPI from app/../static
COPY --from=frontend /frontend/dist ./static

RUN chmod +x start.sh

EXPOSE 8000
CMD ["./start.sh"]
