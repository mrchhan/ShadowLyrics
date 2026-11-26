FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN grep -v pywebview requirements.txt > req.txt && pip install --no-cache-dir -r req.txt
COPY . .
ENV HOST=0.0.0.0 PORT=8765 DATA_DIR=/data
VOLUME /data
EXPOSE 8765
CMD ["python", "app.py"]
