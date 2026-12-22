FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ \
    fastapi==0.115.0 \
    uvicorn[standard]==0.30.6 \
    pandas==2.2.2 \
    openpyxl==3.1.5 \
    python-multipart==0.0.12 \
    jinja2==3.1.4 \
    aiofiles==24.1.0

COPY . .

RUN mkdir -p data/uploads data/outputs template_file

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
