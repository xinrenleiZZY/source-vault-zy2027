FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY services/monitor-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY jxspace_storage.py ./jxspace_storage.py
COPY services/monitor-service/app ./app

ENV PYTHONPATH=/app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

CMD ["python", "-m", "app.entrypoint"]
