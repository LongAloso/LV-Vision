FROM python:3.11-slim

# YOLO_OFFLINE, YOLO_AUTOINSTALL: the library never asks the internet for anything while it runs.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_WAIT_POLICY=PASSIVE YOLO_OFFLINE=true YOLO_AUTOINSTALL=false \
    YOLO_CONFIG_DIR=/tmp/ultralytics MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
# About 3 GB: PyTorch for NVIDIA cards. Triton (440 MB) is only for a compiler that is not used here.
RUN pip install --no-cache-dir torch==2.6.0+cu124 torchvision==0.21.0+cu124 \
    --index-url https://download.pytorch.org/whl/cu124 --extra-index-url https://pypi.org/simple \
    && pip uninstall -y triton
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# What every training starts from. A .pt file can run code when it is opened, so only this one is accepted.
RUN mkdir /models && python -c "import hashlib, urllib.request as u; \
data = u.urlopen('https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11s.pt').read(); \
assert hashlib.sha256(data).hexdigest() == '85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5'; \
open('/models/yolo11s.pt', 'wb').write(data)"
RUN useradd --create-home --uid 10007 trainer && mkdir -p /data/training && chown trainer:trainer /data/training
COPY app ./app
USER trainer
CMD ["python", "-m", "app.main"]
