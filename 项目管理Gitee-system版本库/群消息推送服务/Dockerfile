# 构建阶段：安装依赖到独立虚拟环境，便于复用到运行镜像
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt


# 运行阶段
FROM python:3.12-slim

LABEL maintainer="IT-钟" \
      description="群消息推送服务（多服务、机器人、群与人员统一管理）" \
      port="7609"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai \
    APP_HOST=0.0.0.0 \
    APP_PORT=7609 \
    PATH="/opt/venv/bin:$PATH"

# 时区：python:3.12-slim 基础镜像已自带 /usr/share/zoneinfo，无需 apt 安装 tzdata
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

COPY app ./app
COPY main.py requirements.txt ./
COPY entrypoint.sh /entrypoint.sh
COPY README.md 接口文档.md ./

# 非 root 运行（SR-7.1）；如需与宿主数据卷 UID 对齐，构建时传 --build-arg APP_UID=...
ARG APP_UID=10001
ARG APP_GID=10001
RUN groupadd --gid "${APP_GID}" appuser \
    && useradd --uid "${APP_UID}" --gid "${APP_GID}" --no-create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data /app/logs \
    && chmod +x /entrypoint.sh \
    && chown -R "${APP_UID}:${APP_GID}" /app

USER appuser

EXPOSE 7609

# 健康检查：镜像内不装 curl，直接用 Python 标准库探活
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import sys,urllib.request;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:7609/healthz',timeout=4).status==200 else 1)"

CMD ["/entrypoint.sh"]
