FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
COPY services/model-gateway/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY services/model-gateway/gateway_service.py /app/gateway_service.py
COPY services/model-gateway/nexus_tools.py /app/nexus_tools.py
EXPOSE 8001
CMD ["uvicorn", "gateway_service:app", "--host", "0.0.0.0", "--port", "8001"]
