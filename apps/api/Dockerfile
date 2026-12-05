FROM python:3.12-slim
WORKDIR /app
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api/ ./api/
COPY shared/ ./shared/
WORKDIR /app/api
ENV DCS_MEDIA_DIR=/data/media
EXPOSE 8000
CMD ["uvicorn", "dcs_api.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000"]
