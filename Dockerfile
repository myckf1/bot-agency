FROM python:3.12-slim

WORKDIR /app

# Dependências primeiro (aproveita o cache do Docker)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV BOT_AGENCY_DB=/app/data/bot-agency.db
ENV BOT_AGENCY_HOST=0.0.0.0
ENV BOT_AGENCY_PORT=8000

VOLUME /app/data
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
