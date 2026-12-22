FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=180

WORKDIR /app

COPY services/feishu-listener/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --retries 10 \
    -i https://mirrors.aliyun.com/pypi/simple/ \
    -r requirements.txt

COPY jxspace_storage.py ./jxspace_storage.py
COPY services/feishu-listener/app ./app

RUN mkdir -p /app/listener-data

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
  CMD ["python", "-m", "app.healthcheck"]

CMD ["python", "-m", "app.main"]
