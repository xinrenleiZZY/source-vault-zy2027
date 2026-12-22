FROM portal-portal-api:latest

WORKDIR /service
COPY main.py ./

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
