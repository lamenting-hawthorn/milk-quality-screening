# API image for hosted deployment (Render, Fly.io or any Docker host).
# Build context: the repository root.
#   docker build -f deploy/api.Dockerfile -t milk-api .
# Unlike apps/api/Dockerfile (context apps/, engine endpoints answer 503), this image installs the screening engine,
# so POST /v1/screening-runs, /v1/drift and the photo extraction work.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# OpenCV (vision extra) needs these shared libraries at run time.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 \
 && rm -rf /var/lib/apt/lists/*

# 1. API dependencies (changes rarely, so this layer caches well).
COPY apps/api/requirements.txt apps/api/requirements-vision.txt /tmp/req/
RUN pip install -r /tmp/req/requirements.txt -r /tmp/req/requirements-vision.txt

# 2. The screening engine (pipeline, experiments, reports, decision_layer, farmer_screening, vision).
COPY pyproject.toml README.md LICENSE ./
COPY pipeline.py build_report.py supabase_pipeline.py synthetic_data.py demo.py case_workflow.py ./
COPY experiments/ ./experiments/
COPY farmer_screening/ ./farmer_screening/
COPY reports/ ./reports/
COPY decision_layer/ ./decision_layer/
COPY vision/ ./vision/
RUN pip install ".[vision]"

# 3. The API itself. The layout matches the repository, so apps/shared (receipt templates) resolves.
COPY apps/api/ ./apps/api/
COPY apps/shared/ ./apps/shared/
COPY deploy/api-entrypoint.sh /usr/local/bin/api-entrypoint
RUN chmod 0755 /usr/local/bin/api-entrypoint

WORKDIR /app/apps/api
ENV DCS_MEDIA_DIR=/data/media
RUN useradd --system --uid 10001 --no-create-home dcs && mkdir -p /data/media && chown -R dcs:dcs /data
USER dcs

EXPOSE 8000
ENTRYPOINT ["api-entrypoint"]
