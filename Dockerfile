FROM python:3.12-slim

ENV APP_ENV=production \
    DATABASE_PATH=/app/data/ai_company.sqlite3 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir . \
    && groupadd --system --gid 10001 ai-ecosystem \
    && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin ai-ecosystem \
    && mkdir -p /app/data \
    && chown 10001:10001 /app/data \
    && chmod 0750 /app/data

EXPOSE 8000

# The entrypoint starts as root only to hand the persistent SQLite directory and
# its known database files to UID/GID 10001. It then clears supplementary groups,
# drops privileges, and execs Uvicorn as the unprivileged application identity.
# Railway mounts volumes as root and must start this bootstrap as UID 0.
CMD ["python", "-m", "ai_company.container_entrypoint"]
