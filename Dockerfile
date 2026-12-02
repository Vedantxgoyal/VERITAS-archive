# The public demo (website + prediction API) as one web service, built by Render from render.yaml.
FROM node:22-slim AS site
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV VITE_PUBLIC_DEMO=1
RUN npm run build

FROM python:3.12-slim
# lightgbm (imported by the research feature code) needs the OpenMP runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY ml/requirements.lock ml/requirements.lock
RUN pip install --no-cache-dir -r ml/requirements.lock
COPY ml/serving ml/serving
COPY ml/modeling ml/modeling
COPY ml/dataset ml/dataset
COPY ml/evaluation ml/evaluation
COPY --from=site /site/dist frontend/dist
ENV VERITAS_PUBLIC=1 VERITAS_MODEL_PATH=/app/ml/serving/hosted/veritas_fusion_v1.joblib PYTHONUNBUFFERED=1
RUN useradd --no-create-home veritas
USER veritas
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn public_app:app --app-dir ml/serving --host 0.0.0.0 --port ${PORT:-10000} --limit-concurrency 20"]
