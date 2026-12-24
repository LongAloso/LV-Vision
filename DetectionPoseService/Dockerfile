FROM python:3.11-slim

# OMP_WAIT_POLICY: threads sleep between frames; by default they spin and burn whole cores.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_WAIT_POLICY=PASSIVE \
    YOLO_CONFIG_DIR=/data/config MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch==2.6.0 torchvision==0.21.0 \
    --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /models && python -c "from ultralytics import YOLO; YOLO('yolo11s-pose.pt')" \
    && mv yolo11s-pose.pt /models/model.pt
COPY convert_model.py .
RUN python convert_model.py /models/model.pt && rm convert_model.py
# After the model layers, so that they stay cached. Used to write H.264 clips.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY app ./app
RUN useradd --create-home --uid 10002 detector \
    && mkdir -p /data/evidence /data/config \
    && chown -R detector:detector /data /app /models
USER detector
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=4)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
