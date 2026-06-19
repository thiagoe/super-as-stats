FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN mkdir -p /var/lib/as-stats

COPY collector/pyproject.toml /app/pyproject.toml
RUN pip install --no-cache-dir .

COPY collector/app /app/app

CMD ["python", "-m", "app.main"]
