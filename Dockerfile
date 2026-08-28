# Stage 1 — build the console.
FROM node:20-slim AS web
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2 — Python runtime that serves both the API and the built console.
FROM python:3.12-slim
WORKDIR /srv

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=web /build/dist ./app/static

# Hosts inject the port. 8000 is the local default.
ENV PORT=8000
EXPOSE 8000

# One worker on purpose: visitor state lives in process memory, so a second
# worker would give the same person a different warehouse between requests.
# The demo is read-mostly and answers in single-digit milliseconds.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
