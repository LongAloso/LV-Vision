# Học code Phase 2B — Detector người ngồi trong lối đi

## 1. Nói dễ hiểu

Camera-service ở 2A lưu camera và vùng cần quan sát. Detection-sitting là worker đọc hình, tìm khớp xương người, xác định tư thế ngồi trong vùng đó, vẽ ảnh minh chứng và gửi một tin nhỏ cho alert-service ở bước 2C. Tin chỉ chứa đường dẫn ảnh, không chứa ảnh thô.

## 2. Nghiệp vụ

Một camera có kịch bản `PERSON_SITTING` với polygon lối đi. Worker lấy RTSP và kịch bản từ endpoint runtime nội bộ của camera-service, đọc frame mục tiêu 5–10 fps, chạy model pose, đo góc hông/gối rồi kiểm điểm hông thuộc polygon. Khi đủ điều kiện, nó lưu JPEG và `XADD` event `lv.behavior.detected` vào Redis `analytics:events`. Các lần phát cùng một scenario cách nhau ít nhất 5 giây để tránh một người ngồi tạo hàng chục cảnh báo mỗi giây. Preview giám sát nay vẽ khớp xương của mọi người được model nhận ra và đường vùng đang bật. Camera chưa gán kịch bản vẫn trả ảnh gốc để không tự kích hoạt hành vi AI.

Model [YOLO11n pose](https://docs.ultralytics.com/models/yolo11) dự đoán người và 17 keypoint; nhãn `PERSON_SITTING` là quy tắc góc trong code của dự án, **không phải class có sẵn của model**. Ảnh thử tạo trong repo giúp kiểm pipeline nhưng chưa xác định precision/recall của camera hiện trường. [Ultralytics trên PyPI](https://pypi.org/project/ultralytics/8.3.253/) công bố AGPL-3.0; cần xét giấy phép trước triển khai thương mại mã đóng.

Thử nghiệm cũng chỉ ra một **sai âm thật**: ảnh [`seated-worker-frontal.png`](../../DetectionSittingService/tests/fixtures/seated-worker-frontal.png) cho thấy người ngồi từ chính diện, nhưng các khớp hông/gối chiếu lên mặt phẳng ảnh gần thẳng nên heuristic trả `OTHER`. Ảnh nhìn ngang [`seated-worker.png`](../../DetectionSittingService/tests/fixtures/seated-worker.png) trả `PERSON_SITTING`. Không được coi test thành công trên ảnh nhìn ngang là đủ để nghiệm thu mọi góc camera; cần bộ ảnh/video gắn nhãn của site và đo sai âm/sai dương trước khi dùng để cảnh báo vận hành.

## 3. Luồng

```text
POST /detect + ảnh thử → YOLO pose → góc hông/gối → polygon → JSON bbox/skeleton
                                   ↘ JPEG annotated → /detect/sitting/evidence/...
POST /streams/start (internal key) → camera-service /runtime → RTSP → suy luận lặp
                                    → /streams/{cameraId}/preview (pose + vùng)
                                    → /streams/{cameraId}/preview?overlay=false (ảnh sạch để vẽ vùng)
                                    → Redis Stream analytics:events (payload JSON)
                                    → camera-service /status → /ws/cameras
alert-service (2C) → vision:clip:jobs lv.clip.requested → clip worker
                   → MP4 từ buffer 30 giây → lv.clip.done + clipUrl
```

`/detect` không phát event nếu không bật `publish=true`; thử ảnh sẽ không ghi cảnh báo ngoài ý muốn. `publish=true` và `/streams/start|stop` đòi `X-Internal-Key`. Người dùng thử ảnh cần Bearer JWT có `Camera.Read` hoặc `Camera.Manage`. URL minh chứng cần Bearer khi tải lại.

## 4. File và đoạn code chính

| File | Nó làm gì; nếu bỏ thì mất gì |
|---|---|
| [`main.py`](../../DetectionSittingService/app/main.py) | Tải model lúc startup, bật clip worker, `/health`, router và file minh chứng. |
| [`api/routers/detect.py`](../../DetectionSittingService/app/api/routers/detect.py) | Nhận ảnh multipart tối đa 10 MB, polygon, trả bbox/pose; có thể phát event nội bộ. |
| [`api/routers/streams.py`](../../DetectionSittingService/app/api/routers/streams.py) | Bắt đầu/dừng/xem RTSP worker theo cameraId, tối đa hai camera/container; preview có thể chọn ảnh chú thích hoặc ảnh sạch. |
| [`inference/detector.py`](../../DetectionSittingService/app/inference/detector.py) | Gọi YOLO11 pose và đọc bbox/keypoint; có lock để nhiều camera không dùng model cùng lúc. |
| [`domain/posture.py`](../../DetectionSittingService/app/domain/posture.py) | Đo góc hông và gối; tư thế SITTING khi hai góc vượt qua điều kiện đã khai báo. Đây là heuristic cần hiệu chỉnh hiện trường. |
| [`domain/zone.py`](../../DetectionSittingService/app/domain/zone.py) | Kiểm điểm hông thuộc polygon, tính cả đường biên. |
| [`infrastructure/evidence_store.py`](../../DetectionSittingService/app/infrastructure/evidence_store.py) | Vẽ bbox/skeleton vào ảnh minh chứng và vẽ pose/vùng vào bản preview trong bộ nhớ. |
| [`application/detection_pipeline.py`](../../DetectionSittingService/app/application/detection_pipeline.py) | Gom kết quả AI, vùng, ảnh và event; cùng đường dùng cho `/detect` và RTSP. |
| [`domain/events.py`](../../DetectionSittingService/app/domain/events.py) | Khuôn event chung, giữ tên trường khi thêm detector khác. |
| [`infrastructure/redis_publisher.py`](../../DetectionSittingService/app/infrastructure/redis_publisher.py) | `XADD analytics:events` với field `payload` JSON, chỉ URL ảnh. |
| [`streaming/`](../../DetectionSittingService/app/streaming) | Reader/reconnect RTSP, buffer, manager, preview và FPS/p50/p95. |
| [`infrastructure/`](../../DetectionSittingService/app/infrastructure) | Client CameraService, Redis publisher và kho evidence. |
| [`application/`](../../DetectionSittingService/app/application) | Pipeline detection và lọc scenario runtime. |
| [`workers/clip_worker.py`](../../DetectionSittingService/app/workers/clip_worker.py) | Đọc yêu cầu clip Redis, cắt MP4 từ buffer và phát `lv.clip.done`. |
| [`core/auth.py`](../../DetectionSittingService/app/core/auth.py) | Kiểm JWT + quyền Identity cho người dùng, internal key cho worker. |
| [`Dockerfile`](../../DetectionSittingService/Dockerfile), [`requirements.txt`](../../DetectionSittingService/requirements.txt) | Đóng Python, PyTorch CPU, OpenCV và model `yolo11n-pose.pt` trong image cổng 8001. |
| [`tests/verify_phase2b.py`](../../DetectionSittingService/tests/verify_phase2b.py), [`tests/verify_phase2b_rtsp.py`](../../DetectionSittingService/tests/verify_phase2b_rtsp.py), [`tests/redis_fixture.py`](../../DetectionSittingService/tests/redis_fixture.py) | Kiểm ảnh một lần và RTSP end-to-end; xóa đúng event/clip fixture sau test để Phase 2C không đọc cảnh báo giả. |

`bbox` có dạng `[x, y, rộng, cao]`. `skeleton` có 17 cặp `[x,y]` theo COCO, khớp không thấy ghi `[0,0]`. `torsoAngleDeg` là góc thân với phương ngang; `hipKneeAngleDeg` là góc tại hông giữa vai và gối. Các số `88%`, `64.4°`, `65.9°` trong ROADMAP là ví dụ giao diện, không nên gán cứng vào code. `MODEL_IMGSZ=416` trong Compose cân bằng tốc độ CPU và độ chi tiết ảnh của bản thử; phải đo lại khi đổi model, camera hoặc GPU.

## 5. Kiến thức liên quan

| Từ | Giải thích |
|---|---|
| Pose estimation | Model tìm vị trí các khớp xương của người trong ảnh. |
| Heuristic | Quy tắc góc dễ đọc/sửa, cần đánh giá sai dương và sai âm trên dữ liệu thật. |
| RTSP | Luồng hình của camera; worker tự reconnect khi mất kết nối. |
| Redis Stream | Hàng sự kiện có ID; `payload` là JSON nhỏ. Phase 2C sẽ đọc hàng này. |
| Cooldown | Tạm ngừng phát sự kiện trùng cùng scenario trong 5 giây. |
| Buffer clip | Giữ frame JPEG gần đây trong RAM; không giữ vô hạn. |
| Preview chú thích | Pose/vùng chỉ có khi kịch bản `PERSON_SITTING` đang bật và camera đang chạy; nếu không có người được nhận ra thì chỉ thấy đường vùng. |

## 6. Cách tự kiểm tra

```powershell
python -m unittest discover -s DetectionSittingService/tests -p test_geometry.py -v
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build detection-sitting
docker compose -f docker-compose.dev.yml ps
python DetectionSittingService/tests/verify_phase2b.py
python DetectionSittingService/tests/verify_phase2b_rtsp.py  # cần RTSP test source bên dưới
```

Kết quả đã chạy ngày 2026-10-11: 5 unit test góc/vùng đạt; `GET :8888/detect/sitting/health` trả OK; [`verify_phase2b.py`](../../DetectionSittingService/tests/verify_phase2b.py) dùng ảnh nhìn ngang để kiểm `PERSON_SITTING`, JPEG qua Gateway và Redis tăng một event. [`verify_phase2b_rtsp.py`](../../DetectionSittingService/tests/verify_phase2b_rtsp.py) tạo/xóa camera và kịch bản thử, kiểm worker đọc RTSP, FPS, event, cắt/tải MP4. Bài chạy mới sau khi thêm pose preview kiểm cả `overlay=false` và ảnh chú thích qua Gateway; đo **4,8 fps** sau khởi động, p50 **101,5 ms** trên Docker CPU. Các lần đo trước nằm khoảng 5,0 fps và p50 66–99 ms; FPS phụ thuộc nguồn RTSP và tải máy. Script dùng mật khẩu seed Development; nếu đã đổi, đặt `LV_TEST_ADMIN_PASSWORD`.

Để dựng RTSP test source trên mạng Docker `lv-vision-dev`, chạy MediaMTX rồi phát lặp fixture bằng image FFmpeg. Ví dụ PowerShell (lần đầu tải image có thể mất vài phút):

```powershell
docker run -d --rm --name lv-rtsp-test --network lv-vision-dev -e MTX_RTSPTRANSPORTS=tcp bluenviron/mediamtx:latest
$fixturePath = (Resolve-Path -LiteralPath 'DetectionSittingService/tests/fixtures/seated-worker.png').Path
docker run -d --rm --name lv-rtsp-publisher --network lv-vision-dev --mount "type=bind,source=$fixturePath,target=/input.png,readonly" --entrypoint ffmpeg linuxserver/ffmpeg:latest -hide_banner -loglevel warning -re -loop 1 -framerate 5 -i /input.png -vf scale=720:-2 -c:v libx264 -pix_fmt yuv420p -preset ultrafast -tune zerolatency -g 5 -keyint_min 5 -sc_threshold 0 -f rtsp -rtsp_transport tcp rtsp://lv-rtsp-test:8554/seated
docker logs --tail 10 lv-rtsp-test
python DetectionSittingService/tests/verify_phase2b_rtsp.py
docker stop lv-rtsp-publisher lv-rtsp-test
```

Chờ log MediaMTX báo `stream is available and online` trước khi gọi script. Đây là phép thử pipeline với ảnh tổng hợp lặp, **chưa phải nghiệm thu độ chính xác trên camera hiện trường**. Clip và snapshot hiện lưu trên Docker volume `lv_evidence_dev`; chính sách giữ 30 ngày và thống kê dung lượng thuộc bước hệ thống ở 2D.
Hai script tự xóa message thử trong Redis sau khi đã xác nhận nội dung; chúng không xóa message của camera thật. Nếu lần chạy cũ đã để lại fixture, dùng `python DetectionSittingService/tests/redis_fixture.py` để dọn riêng các ID/zone test.
