FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY 开发部日常问题记录表汇总自动化/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY 开发部日常问题记录表汇总自动化/ ./
# 本地目录可能留有空的同名占位文件，正式实现必须最后复制以覆盖它。
COPY jxspace_storage.py ./jxspace_storage.py

EXPOSE 6200

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
  CMD curl -f http://localhost:6200/api/kfw/health || exit 1

CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "6200"]
