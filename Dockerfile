FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && (pip install --no-cache-dir "faster-whisper>=1.0" || true)
COPY . .
ENV HOST=0.0.0.0 PORT=8765 DATA_DIR=/data
VOLUME /data
EXPOSE 8765
CMD ["python", "app.py"]
