# Container for the platform monitor (Cloud Run job). Built automatically by scripts/05_deploy_monitor.sh
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lib/ lib/
COPY monitoring/ monitoring/
COPY access/ access/
COPY governance/ governance/
ENV PYTHONUNBUFFERED=1
CMD ["python", "monitoring/monitor.py"]
