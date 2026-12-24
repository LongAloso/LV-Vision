# DetectionPoseService

FastAPI đọc luồng camera, chạy một model khung xương rồi áp các luật theo vùng (người ngồi, vào vùng cấm, bị ngã, nằm bất động), lưu minh chứng và phát sự kiện cho AlertService.

- Compose/DNS: `detection-pose:8001`; endpoint chính `/detect`, `/streams`, `/evidence`.
- Mã chính: `app/main.py`, `app/api/`, `app/domain/`, `app/inference/`, `app/application/`, `app/streaming/`, `app/infrastructure/`, `app/workers/`. Kiểm thử ở `tests/`.
- Dữ liệu sở hữu: snapshot/clip trong Docker volume `lv_evidence_dev`; sự kiện gửi qua Redis `analytics:events`. Không sở hữu bản ghi camera.
- Cấu hình: `MODEL_PATH`, `MODEL_DEVICE`, `MODEL_IMGSZ`, `CAMERA_SERVICE_URL`, `REDIS_URL`, `EVIDENCE_DIR`, `SITTING_CONFIRM_SECONDS` (10, vùng nào có số giây riêng thì dùng số của vùng), `REPEAT_SECONDS` (600), `TRACK_NEW_CONFIDENCE` (0.5), `TRACK_KEEP_CONFIDENCE` (0.15), JWT; xem `../docker-compose.dev.yml`.

Từ gốc repo, chạy `python -m unittest discover -s DetectionPoseService/tests -p "test_*.py"` và `python DetectionPoseService/tests/verify_phase2b.py` khi stack healthy. Test luồng camera và clip cần gói trong `requirements.txt` và FFmpeg trên máy; thiếu thì unittest ghi `skipped`. Kiểm thử RTSP cần publisher mẫu như [bài học Phase 2B](../docs/learn/phase-2b-detection-pose.md). Model và giấy phép sử dụng phải được đánh giá riêng trước môi trường thực tế.

## Báo khi camera bị xê dịch

`app/streaming/view.py` nhớ khung cảnh trong khoảng 1 phút đầu, rồi cứ 5 giây so lại một lần. Góc nhìn khác hẳn suốt 30 giây thì trạng thái luồng có `moved: true` và web nhắc chỉnh lại. Bấm **Góc nhìn này là đúng** (`POST /streams/{id}/accept-view`) để nhớ góc mới. Khung cảnh lưu ở `EVIDENCE_DIR/.state/views/`, nên khởi động lại vẫn nhớ.

Lệch nhẹ, như xoay khoảng 3 độ, thường không báo. Kiểm tra: `tests/test_view.py`; trọn luồng `python scripts/test_stack.py verify view`.

## Đo khả năng nhận ngã

`scripts/measure_falls.py` chạy luật và model thật trên video công khai trong `eval-data/` (git bỏ qua), rồi đếm số lần ngã được báo và số lần báo nhầm. Cần các gói trong `requirements.txt`; máy không có thì chạy trong image của service. Từ gốc repo, bằng PowerShell:

```powershell
docker run --rm --network none -v "${PWD}/DetectionPoseService:/src" -w /tmp lv-vision-detection-pose:latest python -B /src/scripts/measure_falls.py gmdcsa24 --people 1 2 3 4 -v
```

| Bộ video | Đặt ở | Nguồn, đều theo CC BY 4.0 |
|---|---|---|
| `gmdcsa24` | `eval-data/gmdcsa24/data/Subject 1/...` | [GMDCSA-24](https://doi.org/10.5281/zenodo.13354453), Ekram Alam và cộng sự |
| `caucafall` | `eval-data/caucafall/*.avi` | [CAUCAFall](https://data.mendeley.com/datasets/7w7fccy7ky), Universidad del Cauca |

Người đã dùng để chỉnh luật thì không dùng để chấm. Với `caucafall`, người 1–5 để chỉnh, người 6–10 chỉ chấm một lần khi luật đã chốt.
