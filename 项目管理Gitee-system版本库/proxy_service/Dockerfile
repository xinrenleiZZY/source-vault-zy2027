# 使用 Playwright 官方镜像（预装 Chromium 及全部系统依赖）
FROM mcr.microsoft.com/playwright/python:v1.40.0-focal

WORKDIR /app

RUN sed -i \
       -e 's|http://archive.ubuntu.com/ubuntu|https://mirrors.aliyun.com/ubuntu|g' \
       -e 's|http://security.ubuntu.com/ubuntu|https://mirrors.aliyun.com/ubuntu|g' \
       /etc/apt/sources.list \
    && apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       xvfb x11vnc novnc websockify openbox \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/data /app/logs \
    && chmod +x /app/docker-entrypoint.sh

ENV HOST=0.0.0.0
ENV PORT=5000

EXPOSE 5000
EXPOSE 18800
EXPOSE 6080

CMD ["/app/docker-entrypoint.sh"]
