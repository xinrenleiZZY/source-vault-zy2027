# ==============================================================
# portal-api Dockerfile
# Python 3.12-slim + FastAPI + Async SQLAlchemy + asyncpg
# ==============================================================
FROM python:3.12-slim AS base

# ---- 系统依赖：编译 bcrypt / asyncpg 需要 gcc, libpq-dev 等 ----
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        libpq-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ---- 依赖层（缓存友好）----
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# ---- 应用源码 ----
COPY main.py ./
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts
COPY app ./app

EXPOSE 8000

# 健康检查依赖 curl
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers ${PORTAL_API_WORKERS:-2}"]
