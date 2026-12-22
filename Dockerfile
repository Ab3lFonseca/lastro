# syntax=docker/dockerfile:1
FROM node:22-alpine AS interface
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS dependencias
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN uv sync --frozen --no-dev

FROM python:3.13-slim
RUN useradd --uid 10001 --no-create-home lastro && install -d -o lastro -g lastro /dados
WORKDIR /app
COPY --from=dependencias /app /app
COPY --from=interface /app/dist /app/interface
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    LASTRO_DATA_DIR=/dados LASTRO_FRONTEND_DIR=/app/interface
USER lastro
VOLUME /dados
ENTRYPOINT ["lastro"]
CMD ["serve", "--host", "0.0.0.0"]
