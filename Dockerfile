FROM python:3.11-slim

# aria2 = torrents, ffmpeg = streamable video + thumbnails + split parts, nodejs = helps yt-dlp
RUN apt-get update && apt-get install -y --no-install-recommends \
        aria2 ffmpeg nodejs ca-certificates gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENV PYTHONUNBUFFERED=1 \
    DOWNLOAD_DIR=/tmp/downloads

CMD ["python", "-m", "bot_core.main"]
