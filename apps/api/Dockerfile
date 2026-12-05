FROM python:3.12-slim
WORKDIR /app
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api/ ./api/
COPY shared/ ./shared/
WORKDIR /app/api
ENV DCS_MEDIA_DIR=/data/media
# Run unprivileged. The media dir is created and owned here so a fresh named volume inherits it.
RUN useradd --system --uid 10001 --no-create-home dcs && mkdir -p /data/media && chown -R dcs:dcs /data
USER dcs
EXPOSE 8000
CMD ["uvicorn", "dcs_api.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000"]
