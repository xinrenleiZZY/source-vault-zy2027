# JXSpace采购管理系统 - API 后端
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl git libarchive-tools \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY jxspace-api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

ARG CODE_BUILD_ID=dev
RUN echo "jxspace-api build=${CODE_BUILD_ID}"

COPY jxspace_storage.py ./
COPY jxspace-api/ ./

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/api/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
