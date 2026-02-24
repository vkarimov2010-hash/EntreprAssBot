FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for pdfplumber and sentence-transformers
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY app/requirements.txt .
# CPU-only PyTorch (~200MB вместо ~2.5GB с CUDA) — для sentence-transformers
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt

COPY app/ ./app

# Volume ./app:/app overwrites /app - host app/ has main.py, alembic.ini, api/, etc.
# Imports use "app." so we need parent: mount ./app to /app/app, workdir /app
CMD ["sh", "-c", "cd /app/app && alembic upgrade head && cd /app && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
