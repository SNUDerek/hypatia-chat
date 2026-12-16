FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.168.1 httpx==0.29.0 asyncpg==0.32.0 argon2-cffi==25.1.0 uvicorn==0.58.0
COPY *.py *.sql ./
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
