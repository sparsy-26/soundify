FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libchromaprint-tools \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt

COPY . .
RUN useradd --create-home --uid 10001 soundify && mkdir -p /data/media && chown -R soundify /data /app
USER soundify

ENV MEDIA_DIR=/data/media PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh", "-c", "python -m soundify.cli migrate && uvicorn soundify.web:app --host 0.0.0.0 --port 8000 --proxy-headers"]
