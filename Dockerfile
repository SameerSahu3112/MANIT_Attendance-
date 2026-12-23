# Stage 1: Build React frontend
FROM node:26-alpine AS frontend-build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
COPY public ./public
RUN npm run build

# Stage 2: Production Flask backend
FROM python:3.11-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLASK_HOST=0.0.0.0 \
    FLASK_PORT=5001

# Install minimal runtime deps for psycopg2 and healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user with a writable home directory.
# Gunicorn >= 25.1 opens a control socket under $HOME/.gunicorn; the Debian
# system-user default home (/nonexistent) is not writable and logs
# "Control server error: [Errno 13] Permission denied" on every boot.
RUN addgroup --system appgroup \
    && adduser --system --ingroup appgroup --home /home/appuser appuser \
    && mkdir -p /home/appuser \
    && chown appuser:appgroup /home/appuser
ENV HOME=/home/appuser

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appgroup . .
COPY --from=frontend-build --chown=appuser:appgroup /app/dist ./dist

USER appuser

EXPOSE 5001

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:5001/health || exit 1

CMD ["gunicorn", "-c", "gunicorn.conf.py", "app:app"]
