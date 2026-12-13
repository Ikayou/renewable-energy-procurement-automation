FROM python:3.13-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py schema.sql catalog.json ./
COPY scrapers ./scrapers
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
