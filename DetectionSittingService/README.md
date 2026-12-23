# DetectionSittingService

FastAPI đọc luồng camera, chạy một model khung xương rồi áp các luật theo vùng (người ngồi, vào vùng cấm, bị ngã, nằm bất động), lưu minh chứng và phát sự kiện cho AlertService.

- Compose/DNS: `detection-sitting:8001`; endpoint chính `/detect`, `/streams`, `/evidence`.
- Mã chính: `app/main.py`, `app/api/`, `app/domain/`, `app/inference/`, `app/application/`, `app/streaming/`, `app/infrastructure/`, `app/workers/`. Kiểm thử ở `tests/`.
- Dữ liệu sở hữu: snapshot/clip trong Docker volume `lv_evidence_dev`; sự kiện gửi qua Redis `analytics:events`. Không sở hữu bản ghi camera.
- Cấu hình: `MODEL_PATH`, `MODEL_DEVICE`, `MODEL_IMGSZ`, `CAMERA_SERVICE_URL`, `REDIS_URL`, `EVIDENCE_DIR`, `SITTING_CONFIRM_SECONDS` (10, vùng nào có số giây riêng thì dùng số của vùng), `SITTING_REPEAT_SECONDS` (600), `TRACK_NEW_CONFIDENCE` (0.5), `TRACK_KEEP_CONFIDENCE` (0.15), JWT; xem `../docker-compose.dev.yml`.

Từ gốc repo, chạy `python -m unittest discover -s DetectionSittingService/tests -p "test_*.py"` và `python DetectionSittingService/tests/verify_phase2b.py` khi stack healthy. Test luồng camera và clip cần gói trong `requirements.txt` và FFmpeg trên máy; thiếu thì unittest ghi `skipped`. Kiểm thử RTSP cần publisher mẫu như [bài học Phase 2B](../docs/learn/phase-2b-detection-sitting.md). Model và giấy phép sử dụng phải được đánh giá riêng trước môi trường thực tế.
