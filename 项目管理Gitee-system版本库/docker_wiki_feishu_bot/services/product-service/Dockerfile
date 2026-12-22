FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY services/product-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY feishu_api_bot.py ./feishu_api_bot.py
COPY feishu_client.py ./feishu_client.py
COPY jxspace_storage.py ./jxspace_storage.py
COPY services/product-service/app ./app

ENV PYTHONPATH=/app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
