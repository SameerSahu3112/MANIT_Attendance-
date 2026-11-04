# Stage 1: Build React frontend
FROM node:20-slim AS frontend-build
WORKDIR /app
# Install pnpm for building the React app
RUN npm install -g pnpm
COPY package.json pnpm-lock.yaml* ./
RUN pnpm install
COPY . .
RUN pnpm build

# Stage 2: Build Flask backend
FROM python:3.9-slim
WORKDIR /app
# Install system dependencies for psycopg2 and other libs
RUN apt-get update && apt-get install -y \
    gcc \
    python3-dev \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy Python code and the built frontend from the first stage
COPY . .
COPY --from=frontend-build /app/dist ./dist

# Set environment variables
ENV FLASK_APP=app.py
ENV FLASK_HOST=0.0.0.0
ENV FLASK_PORT=5001

EXPOSE 5001

# Use gunicorn for production
CMD ["gunicorn", "--bind", "0.0.0.0:5001", "--timeout", "120", "app:app"]
