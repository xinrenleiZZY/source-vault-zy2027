# 物流追踪实时库 —— 生产镜像
# 约定：只 COPY 源码，不 COPY .env（密钥一律由运行时注入，见 docs/docker.md）
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 运行期依赖：requirements.txt 全部是精确版本（==），可复现且不含开发工具
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 源码（不含 .env / .venv / data / 测试与缓存，见 .dockerignore）
COPY app ./app
COPY main.py pyproject.toml ./
COPY docs ./docs

# 非 root 运行（最小权限）；数据目录由 compose 以卷挂载覆盖
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data /imports \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 7650

# 就绪探针：结构版本与库可用性都通过才健康（比存活探针更能反映"能不能对外服务"）
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os,sys,urllib.request; p=os.environ.get('APP_PORT','7650'); sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+p+'/readyz', timeout=5).status==200 else 1)"]

# 单实例、单 worker：容器本身只跑一个进程，进程内锁与文件锁依然有效
CMD ["python", "-m", "app.handlers.cli", "serve"]
