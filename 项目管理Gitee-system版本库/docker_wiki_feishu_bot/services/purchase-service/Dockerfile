FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY services/purchase-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

ARG CODE_BUILD_ID=dev
RUN echo "purchase-service build=${CODE_BUILD_ID}"

COPY services/purchase-service/app ./app
COPY 产品采购进度提醒项目/cgjd_main.py ./legacy/cgjd_main.py
COPY 产品采购进度提醒项目/ordered_cleanup.py ./legacy/ordered_cleanup.py
COPY 产品采购进度提醒项目/sync_archive.py ./legacy/sync_archive.py

ENV PYTHONPATH=/app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
