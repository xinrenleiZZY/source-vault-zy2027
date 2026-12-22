FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 依赖里带 tzdata（纯 Python 时区库），无需 apt 安装系统包
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data

EXPOSE 7701

# 注意：数据库放在宿主机目录（bind mount）时，/healthz 里读取设置项会比较慢
# （Windows 共享盘上约 5-7 秒），健康检查超时给宽一点，避免误报 unhealthy
HEALTHCHECK --interval=30s --timeout=30s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import os,sys,urllib.request; port=os.environ.get('APP_PORT','7701'); sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+port+'/healthz', timeout=25).status == 200 else 1)"]

CMD ["sh", "-c", "python -m uvicorn main:app --host ${APP_HOST:-0.0.0.0} --port ${APP_PORT:-7701} --no-access-log"]
