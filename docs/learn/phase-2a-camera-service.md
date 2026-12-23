# Học code Phase 2A — Camera, địa điểm và kịch bản

## 1. Nói dễ hiểu

Camera-service là sổ ghi camera: camera ở đâu, lấy hình từ RTSP nào và cần phát hiện hành vi gì trong vùng nào. Nó chưa đọc video hay chạy AI; việc đó thuộc Phase 2B. Bước này tạo dữ liệu và đường thông báo trạng thái để worker gắn vào sau.

## 2. Nghiệp vụ

Người có `Camera.Manage` thêm/sửa/xóa địa điểm, camera và kịch bản. Kịch bản gắn `PERSON_SITTING v2` vào camera cùng polygon lối đi, `zoneMode=ANY` và địa chỉ detector. Người có `Camera.Read` xem danh sách, trạng thái FPS/p50/p95 và WebSocket. Camera URL RTSP có thể chứa mật khẩu nên API đọc không trả trường `rtspUrl`; chỉ request tạo/sửa gửi nó vào.

## 3. Luồng

```text
Web → Gateway :8888/cameraservice/cameras → camera-service :5101/api/cameras
                                            ↘ PostgreSQL schema camera
JWT từ Identity → kiểm HS256/issuer/audience/exp → Identity /api/auth/me
                                             → kiểm Camera.Read/Camera.Manage hiện hành
Worker (Phase 2B) → PUT status với X-Internal-Key → lưu FPS/worker → WS /ws/cameras
```

Identity JWT hiện chứa `uid`, role, `authz_version` nhưng **không chứa quyền**. Vì thế [`core/auth.py`](../../CameraService/app/core/auth.py) kiểm chữ ký trước rồi gọi `/api/auth/me` trực tiếp trong mạng Docker. Endpoint đó cũng bác phiên đăng nhập bị thay thế. Quyền `Camera.Read`/`Camera.Manage` được bổ sung vào danh mục Identity trong [`SpcPermissions.cs`](../../IdentityService/IdentityService.Domain/Security/SpcPermissions.cs); seeder thêm cho role Admin và Read cho Mod.

## 4. File và code chính

| File | Nó làm gì; nếu bỏ thì mất gì |
|---|---|
| [`main.py`](../../CameraService/app/main.py) | Tạo FastAPI, gắn router/WS, tạo bảng lúc startup, `/health` kiểm Postgres. Bỏ đi service không mở cổng. |
| [`infrastructure/db/`](../../CameraService/app/infrastructure/db) | Model, session, bootstrap và repository cho ba bảng camera. |
| [`services/`](../../CameraService/app/services) | Nghiệp vụ camera, địa điểm, scenario và ranh giới transaction. |
| [`schemas/`](../../CameraService/app/schemas/camera.py) | Khuôn JSON camelCase, phân trang, RTSP, polygon ít nhất ba điểm không thẳng hàng. Bỏ đi API nhận dữ liệu sai và khó thống nhất client. |
| [`core/auth.py`](../../CameraService/app/core/auth.py) | Kiểm JWT + quyền hiện hành từ Identity; 401 khi thiếu token, 403 khi thiếu quyền. Bỏ đi ai cũng sửa camera được. |
| [`api/routers/cameras.py`](../../CameraService/app/api/routers/cameras.py) | CRUD, GET status, runtime config chỉ cho worker có internal key, cập nhật status, yêu cầu đặt lại ảnh tham chiếu. Bỏ đi không quản lý camera. |
| [`api/routers/places.py`](../../CameraService/app/api/routers/places.py) | CRUD địa điểm, tầng và metadata PLC cho Phase 4. Bỏ đi camera không gắn địa điểm. |
| [`api/routers/scenarios.py`](../../CameraService/app/api/routers/scenarios.py) | CRUD kịch bản camera, hành vi, phiên bản, polygon và detector URL. Bỏ đi worker không biết chạy detector nào ở đâu. |
| [`realtime/camera_hub.py`](../../CameraService/app/realtime/camera_hub.py) | WS gửi snapshot ban đầu và `CameraStatus` khi có đổi; nhận JWT qua tin `auth` đầu tiên, không đặt token trong URL. Bỏ đi bảng trạng thái không tự cập nhật. |
| [`Dockerfile`](../../CameraService/Dockerfile), [`requirements.txt`](../../CameraService/requirements.txt) | Đóng image Python 3.11, FastAPI, SQLAlchemy, PyJWT, WebSocket; chạy user không phải root ở cổng 5101. |
| [`verify_phase2a.py`](../../CameraService/tests/verify_phase2a.py) | Tạo dữ liệu tạm qua Gateway, thử phân quyền, polygon, phân trang và nhận WS; dọn dữ liệu sau thử. |

`infrastructure.db.initialize()` tạo schema/tables cho môi trường dev. Đây **không phải migration có version**; trước production cần Alembic hoặc quy trình migration tương đương. `reset-reference` hiện xóa URL ảnh tham chiếu để worker chụp lại khi Phase 2B vận hành; Phase 2A chưa có worker chụp ảnh. WebSocket theo dõi lại quyền mỗi 30 giây và đóng khi JWT hết hạn.

`GET /api/cameras/{id}/runtime` trả RTSP và các scenario đang bật, nhưng chỉ nhận `X-Internal-Key`. Worker Phase 2B sẽ dùng endpoint này; API công khai của người có `Camera.Read` không trả RTSP.

## 5. Kiến thức liên quan

| Từ | Ý nghĩa ở bước này |
|---|---|
| CRUD | Thêm, đọc, sửa, xóa ba loại bản ghi. |
| Polygon | Mảng điểm bao quanh vùng lối đi. Ba điểm thẳng hàng không tạo được vùng. |
| Schema PostgreSQL | `camera` là không gian tên của bảng, tách khỏi service khác trong cùng database dev. |
| RTSP URL | Địa chỉ video camera; có thể chứa credential nên không đưa vào response đọc. |
| WS auth đầu tiên | Browser mở WS rồi gửi `{ "type":"auth", "token":"..." }` trước khi nhận dữ liệu. |
| p50/p95 | Mốc thời gian xử lý 50%/95% frame, do worker Phase 2B cập nhật. |

## 6. Cách tự kiểm tra

```powershell
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build camera-service
docker compose -f docker-compose.dev.yml ps
python CameraService/tests/verify_phase2a.py
```

Kết quả đã chạy ngày 2026-10-11: camera-service, Identity và Gateway `healthy`; script báo `Phase 2A PASS` cho 401/403, CRUD địa điểm/camera/kịch bản, polygon sai 422, phân trang, quyền đọc RTSP nội bộ và WS `/ws/cameras` nhận FPS/worker qua Gateway. Script dùng mật khẩu seed Development; nếu đã đổi, đặt `LV_TEST_ADMIN_PASSWORD` và `LV_TEST_MOD_PASSWORD`. Không in JWT hay URL RTSP có credential.

Chưa kiểm tra stream RTSP hay ảnh tham chiếu vì Phase 2B chưa có worker. Bài tiếp theo sẽ nối worker, detector và sự kiện Redis vào dữ liệu kịch bản này.
