FROM python:3.12-slim-bookworm

WORKDIR /app/backend
ENV APP_ENV=dev \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/backend/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.9.18 \
    && uv sync --locked --no-dev --no-install-project --no-cache

COPY pets/ pets/
COPY migrations/ migrations/
RUN sed -i 's/\r$//' migrations/*.sql

EXPOSE 80
CMD ["sh", "-c", "python -m pets.migrate && exec gunicorn --bind 0.0.0.0:80 --workers 2 --threads 4 --timeout 60 'pets:create_app()'"]
