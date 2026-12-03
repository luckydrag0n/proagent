# ==============================================================================
# Stage 1: Build React + Vite + Tailwind Frontend
# ==============================================================================
FROM node:22-slim AS frontend-builder

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ==============================================================================
# Stage 2: FastAPI Backend + Static Frontend SPA (HF Spaces & Render Ready)
# ==============================================================================
FROM python:3.12-slim

# Hugging Face Spaces requires non-root UID 1000
RUN useradd -m -u 1000 user

WORKDIR /app

# Install backend dependencies
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r backend/requirements.txt

# Copy backend code & built frontend dist
COPY backend/ ./backend/
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist

# Prepare writable SQLite data directory owned by UID 1000
RUN mkdir -p /app/data && chown -R user:user /app

USER user

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    PORT=7860 \
    CACHE_DB_PATH=/app/data/advisor_intel.db \
    LLM_BASE_URL=https://api.deepseek.com/v1 \
    LLM_MODEL=deepseek-chat \
    RATE_LIMIT_PER_HOUR=20 \
    MAX_BATCH_SIZE=15

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
