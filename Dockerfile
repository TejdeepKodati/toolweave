# Stage 1: Build Vite + TypeScript frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app
COPY package.json ./
RUN npm install
COPY index.html tsconfig.json tsconfig.node.json postcss.config.js tailwind.config.js vite.config.ts ./
COPY src ./src
RUN npm run build

# Stage 2: Production FastAPI + SQLite + Uvicorn runtime
FROM python:3.12-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TOOLWEAVE_DB_PATH=/app/data/toolweave.db

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY api ./api
COPY backend ./backend
COPY sql ./sql
COPY --from=frontend-builder /app/dist ./dist

RUN mkdir -p /app/data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1

CMD ["uvicorn", "api.index:app", "--host", "0.0.0.0", "--port", "8000"]
