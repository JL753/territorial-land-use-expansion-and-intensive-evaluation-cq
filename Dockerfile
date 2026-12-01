FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=0 LAND_SERVE_FRONTEND=1 \
    LAND_DB_PATH=/state/db.sqlite3 LAND_LIBRARY_ROOT=/state/library
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 land \
    && useradd --uid 10001 --gid 10001 --no-create-home land
COPY manage.py ./
COPY config/ config/
COPY apps/ apps/
COPY --from=frontend /build/dist/ frontend/dist/
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "config.wsgi:application"]
