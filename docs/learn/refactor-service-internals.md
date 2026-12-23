# Học code — Tái cơ cấu bên trong CameraService và DetectionSittingService

## 1. Nói dễ hiểu

Microservice là ranh giới triển khai; bên trong mỗi service vẫn cần chia code theo trách nhiệm. Router không nên vừa đọc HTTP, vừa kiểm nghiệp vụ, vừa viết SQL. Worker camera cũng không nên vừa gọi CameraService, vừa giữ buffer, vừa tải model và lưu evidence trong một file.

Đợt này hiện thực hóa cấu trúc đích đã thống nhất. Các endpoint, JSON, Redis stream, bảng dữ liệu và tên Compose service không đổi.

## 2. Nghiệp vụ được giữ nguyên

- CameraService vẫn quản lý camera, địa điểm, nhiều vùng kịch bản và trạng thái worker.
- RTSP vẫn mã hóa trong PostgreSQL và chỉ endpoint nội bộ trả bản rõ.
- DetectionSittingService vẫn đọc RTSP, chạy pose model, kiểm polygon, lưu evidence và phát `analytics:events`.
- Mỗi container detector mặc định giữ tối đa hai camera và buffer frame 30 giây.
- Các module phẳng cũ như `store.py`, `stream_reader.py`, `detector.py` đã được gỡ sau khi chuyển toàn bộ import sang package chuẩn.

## 3. Luồng phụ thuộc

```text
Camera HTTP
  → api/routers
  → services
  → infrastructure/db/repositories
  → infrastructure/db/session + models
  → PostgreSQL

Detection HTTP/stream
  → api/routers
  → application
  → domain + inference + streaming
  → infrastructure (CameraService, Redis, evidence filesystem)
```

`core` chứa cấu hình, xác thực và bảo mật dùng chung. `realtime` sở hữu WebSocket CameraService. `workers` sở hữu tiến trình nền cắt clip.

## 4. File và code chính

### CameraService

| Thư mục | Trách nhiệm |
|---|---|
| [`api/`](../../CameraService/app/api) | FastAPI dependencies và router; không viết SQL trực tiếp. |
| [`core/`](../../CameraService/app/core) | Settings, JWT authorization và mã hóa RTSP. |
| [`schemas/`](../../CameraService/app/schemas) | Contract camera, scenario, place và phân trang. |
| [`services/`](../../CameraService/app/services) | Quy tắc nghiệp vụ và transaction. |
| [`infrastructure/db/`](../../CameraService/app/infrastructure/db) | ORM model, session, bootstrap và repository. |
| [`infrastructure/identity_client.py`](../../CameraService/app/infrastructure/identity_client.py) | Đọc quyền hiện hành từ IdentityService. |
| [`realtime/camera_hub.py`](../../CameraService/app/realtime/camera_hub.py) | Snapshot và broadcast trạng thái camera qua WebSocket. |

Luồng bắt buộc là `Router → Service → Repository → Database`. Service kiểm địa điểm/detector, mã hóa RTSP và quyết định lúc commit; repository chỉ truy vấn ORM.

### DetectionSittingService

| Thư mục | Trách nhiệm |
|---|---|
| [`api/`](../../DetectionSittingService/app/api) | `/detect`, `/streams` và request/response schema. |
| [`core/`](../../DetectionSittingService/app/core) | Settings và auth người dùng/internal worker. |
| [`domain/`](../../DetectionSittingService/app/domain) | Event contract, hình học polygon và heuristic posture thuần. |
| [`inference/`](../../DetectionSittingService/app/inference) | Nạp model và chuyển output YOLO thành `PoseDetection`. |
| [`application/`](../../DetectionSittingService/app/application) | Pipeline phát hiện và chọn scenario runtime. |
| [`streaming/`](../../DetectionSittingService/app/streaming) | Reader, buffer, manager và preview. |
| [`infrastructure/`](../../DetectionSittingService/app/infrastructure) | Camera client, Redis publisher và evidence store. |
| [`workers/clip_worker.py`](../../DetectionSittingService/app/workers/clip_worker.py) | Consumer cắt MP4 từ buffer. |

## 5. Kiến thức liên quan

- **Dependency direction:** lớp ngoài gọi lớp trong; domain không gọi FastAPI, Redis hay database.
- **Repository:** gom truy vấn persistence, không chứa quy tắc HTTP.
- **Application service:** thực hiện một ca sử dụng và quản lý transaction.
- **Adapter:** chuyển HTTP, Redis hoặc filesystem thành interface mà nghiệp vụ sử dụng.
- **Migration cleanup:** sau khi đổi toàn bộ import và test sang package mới, xóa module cũ để tránh duy trì hai đường import song song.
- **Model loader:** việc tải model nặng được tách khỏi thuật toán chuyển kết quả inference.

## 6. Cách tự kiểm tra

```powershell
python -m compileall -q CameraService/app DetectionSittingService/app
python -m unittest discover -s DetectionSittingService/tests -p "test_*.py" -v
docker compose -f docker-compose.dev.yml build camera-service detection-sitting
python CameraService/tests/verify_phase2a.py
python DetectionSittingService/tests/verify_phase2b.py
```

Kiểm thêm bằng `rg` rằng không còn import từ đường dẫn cũ `app.store`, `app.stream_reader`, `app.detector`, `app.publisher` hoặc `app.snapshot`.

### Kết quả kiểm chứng ngày 2026-10-22

- `compileall`: đạt cho toàn bộ `CameraService/app` và `DetectionSittingService/app`.
- Unit test hình học/posture: 5/5 đạt trên máy host và trong image detector.
- Docker build từ thư mục thật `LV-Vision`: tạo thành công `lv-vision-camera-service` và `lv-vision-detection-sitting`.
- Import `app.main` trong container dùng một lần: cả hai service đều đạt; không cần PostgreSQL, Redis hay camera thật ở bước này.
- Kiểm tra import cũ: không còn người dùng nội bộ; facade cũ đã được gỡ.
- Recreate hai service trên stack `lv-vision`: cả hai container healthy, log không có traceback.
- `verify_phase2a.py`: đạt auth, CRUD camera, nhiều vùng kịch bản, detector registry và WebSocket.
- `verify_phase2b.py`: đạt YOLO pose, polygon, evidence JPEG, Gateway auth và Redis event.

Hai script `verify_phase2a.py` và `verify_phase2b.py` là kiểm tra tích hợp, chỉ chạy khi toàn bộ stack và dữ liệu PostgreSQL/Redis đang hoạt động. Chúng tạo fixture tạm và tự dọn sau khi hoàn tất.

