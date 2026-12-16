FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir aegra-api==0.14.0 langchain-openai==1.8.10 langgraph==1.3.3
COPY aegra.json *.py ./
CMD ["uvicorn","aegra_api.main:app","--host","0.0.0.0","--port","2026"]
