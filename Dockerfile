# Multi-stage production build for NexGen Traffic Management Platform
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Final runtime image
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/root/.local/bin:$PATH \
    APP_ENV=production \
    PORT=8000

# Copy installed python dependencies from builder
COPY --from=builder /root/.local /root/.local

# Copy application codebase
COPY nexgen ./nexgen
COPY pytest.ini ./pytest.ini
COPY .env.example ./.env.example

# Expose HTTP port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/signals').read()" || exit 1

# Launch application server
CMD ["python", "-m", "uvicorn", "nexgen.apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
