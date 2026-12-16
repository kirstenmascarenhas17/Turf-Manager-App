FROM node:24-bookworm-slim AS web
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements*.txt backend/
RUN pip install --no-cache-dir -r backend/requirements-postgres.txt
COPY backend/ backend/
COPY --from=web /build/dist frontend/dist
RUN useradd --create-home turf
USER turf
ENV TURF_HOSTED=1
EXPOSE 8000
CMD ["sh", "-c", "python -m alembic -c backend/alembic.ini upgrade head && exec python -m uvicorn main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
