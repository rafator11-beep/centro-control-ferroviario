FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FERRO_DOCS_PATH=/app/docs/protocolos FERRO_SAMPLE_PATH=/app/data/sample/fleet_sample.json \
    FERRO_DB_PATH=/app/var/ferro.db
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY docs ./docs
COPY data ./data
RUN useradd -m app && mkdir -p /app/var && chown -R app /app
USER app
EXPOSE 8000 8501
CMD ["uvicorn", "ferrocontrol.api.app:app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
