FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# Shared folder, read only here. The first service to start gives a new volume its owner, so it must be the
# detector (10002 in DetectionSittingService/Dockerfile): otherwise no snapshot, and so no alert, can be saved.
RUN useradd --create-home --uid 10005 system && mkdir -p /data/evidence && chown 10002:10002 /data/evidence
USER system
EXPOSE 5108
HEALTHCHECK --interval=10s --timeout=3s --start-period=25s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5108/health', timeout=2)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "5108"]
