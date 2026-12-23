# Học code Phase 2C — Sổ cảnh báo và danh mục hành vi

## 1. Nói dễ hiểu

Detector ở 2B phát một sự kiện nhỏ vào Redis khi thấy người ngồi trong vùng. `alert-service` nhận sự kiện đó, ghi một cảnh báo vào PostgreSQL, gửi ngay cho màn hình đang mở và nhờ detector cắt clip. Người trực có thể lọc, xem ảnh và thông số, giao người xử lý, ghi hành động khắc phục rồi đóng hoặc đánh dấu phát hiện sai. Danh mục hành vi là sổ định nghĩa tên, mức độ và các phiên bản của từng mã như `PERSON_SITTING`.

## 2. Nghiệp vụ

Service chỉ nhận `lv.behavior.detected` có `inZone=true` và đủ trường trong [hợp đồng API](../API-CONTRACT.md). `source_event_id` là ID của Redis Stream và có ràng buộc duy nhất trong DB, nên đọc lại cùng một tin không tạo hai cảnh báo. Tên camera và địa điểm được lấy từ endpoint runtime nội bộ của camera-service; nếu tạm thời không lấy được, cảnh báo vẫn lưu với `cameraId`.

Khi tạo cảnh báo, service gửi `NewAlert` qua `/ws/alerts`, gửi `lv.alert.created` vào `notifications:events` cho 2D, rồi gửi `lv.clip.requested` vào `vision:clip:jobs`. Kết quả `lv.clip.done` gắn `clipUrl` và đẩy `ClipReady`; khi không có frame RTSP, `clipStatus=UNAVAILABLE` để giao diện hiện lý do không có clip. Các thao tác giao, xác nhận, đóng, đánh dấu sai và thêm hành động khắc phục phát `AlertUpdate`.

Danh mục có `code` cố định và `version` tăng v1, v2, v3. Sửa hoặc nhân bản tạo dòng mới, giữ lịch sử; bản cũ không còn là bản đang bật. **Sự kiện mang phiên bản cũ vẫn được nhận nếu mã hành vi còn ít nhất một phiên bản bật**, vì kịch bản camera và detector có thể chưa được chuyển đồng thời sang bản mới. Tên và mức độ của cảnh báo lấy đúng bản mà sự kiện khai báo. Khi tất cả phiên bản của mã đều tắt, sự kiện bị bỏ qua. Tham số danh mục hiện là dữ liệu cấu hình và lịch sử; thao tác sửa chúng **chưa tự đổi ngưỡng suy luận YOLO** ở detector. Cần nối control plane và kiểm định bằng dữ liệu site trước khi coi phần này là hiệu chỉnh AI thực tế.

JWT được kiểm chữ ký và Identity `/api/auth/me` để lấy quyền hiện hành. Moderator đọc được cảnh báo/danh mục; thao tác quản lý đòi `Alert.Manage` hoặc `Behavior.Manage`. WebSocket yêu cầu tin đầu `{ "type": "auth", "token": "..." }` và kiểm lại quyền định kỳ.

## 3. Luồng

```text
detection-sitting → Redis analytics:events → consumer → PostgreSQL alert.alerts
                                               ├→ WS /ws/alerts: NewAlert
                                               ├→ notifications:events: lv.alert.created
                                               └→ vision:clip:jobs: lv.clip.requested
clip worker → vision:clip:jobs: lv.clip.done → clip_result → clipUrl/clipStatus → WS ClipReady
người trực → Gateway /alertservice/alerts/... → DB → WS AlertUpdate
```

Cursor Redis được lưu ở `alert:analytics:last_id` và `alert:clip:last_id`. Worker tiếp tục đọc sau khi service khởi động lại. Cờ `notification_sent_at` và `clip_requested_at` cho phép thử lại phần phát tin nếu lần đầu lỗi. Đây là cơ chế ít nhất một lần; không phải giao dịch phân tán giữa PostgreSQL và Redis.

## 4. File và đoạn code chính

| File | Vai trò; thiếu file thì mất gì |
|---|---|
| [`main.py`](../../AlertService/app/main.py) | Bật hai consumer, router, WebSocket và `/health` kiểm Postgres, Redis, thread. |
| [`store.py`](../../AlertService/app/store.py) | Bảng `behaviors`, `alerts`, `remediations`; unique event; seed `PERSON_SITTING v1/v2`. `create_all` và `ALTER` chỉ là bootstrap phát triển, cần migration có phiên bản trước triển khai production. |
| [`schemas.py`](../../AlertService/app/schemas.py) | Kiểu request/response camelCase và ràng buộc đầu vào. |
| [`auth.py`](../../AlertService/app/auth.py) | Kiểm JWT và quyền hiện hành qua Identity. |
| [`routers/alerts.py`](../../AlertService/app/routers/alerts.py) | Lọc theo trạng thái, camera, địa điểm, hành vi, mức độ, ngày, từ khóa; chi tiết và các trạng thái xử lý. |
| [`routers/behaviors.py`](../../AlertService/app/routers/behaviors.py) | Danh mục, sửa sinh version mới, nhân bản, lịch sử và tắt mềm. |
| [`routers/remediations.py`](../../AlertService/app/routers/remediations.py) | Lưu mô tả, người làm và kết quả khắc phục theo cảnh báo. |
| [`workers/consumer.py`](../../AlertService/app/workers/consumer.py) | Đọc `analytics:events`, tránh trùng, bổ sung tên camera/địa điểm, phát thông báo và yêu cầu clip. |
| [`workers/clip_result.py`](../../AlertService/app/workers/clip_result.py) | Nghe `lv.clip.done`, chuyển clip từ `PENDING` sang `READY` hoặc `UNAVAILABLE`. |
| [`ws.py`](../../AlertService/app/ws.py) | Kênh live `NewAlert`, `AlertUpdate`, `ClipReady` có xác thực. |
| [`verify_phase2c.py`](../../AlertService/tests/verify_phase2c.py) | Tạo dữ liệu thử, gọi detector thật qua Gateway, kiểm DB/API/WS và dọn đúng dữ liệu vừa tạo. |
| [`SpcPermissions.cs`](../../IdentityService/IdentityService.Domain/Security/SpcPermissions.cs) | Khai báo `Alert.Read/Manage`, `Behavior.Read/Manage` cho Identity. |
| [`cameras.py`](../../CameraService/app/api/routers/cameras.py) | Runtime nội bộ trả tên camera và địa điểm để tiêu đề cảnh báo có nghĩa. |
| [`workers/clip_worker.py`](../../DetectionSittingService/app/workers/clip_worker.py) | Luôn báo `lv.clip.done`, kể cả `clipUrl=null` nếu không có frame. |

## 5. Kiến thức liên quan

| Từ | Giải thích |
|---|---|
| Idempotency | Xử lý lại cùng ID sự kiện mà không tạo thêm cảnh báo. |
| Cursor | ID Redis cuối cùng đã đọc; service khởi động lại từ vị trí đó. |
| Soft deactivate | Giữ dòng lịch sử nhưng đặt `isActive=false`; không xóa chứng cứ phiên bản cũ. |
| WebSocket | Kết nối hai chiều để trình duyệt nhận cảnh báo ngay khi có thay đổi. |
| `clipStatus` | `PENDING`: đang chờ; `READY`: có MP4; `UNAVAILABLE`: không có frame để cắt. |

## 6. Cách tự kiểm tra

```powershell
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build alert-service
docker compose -f docker-compose.dev.yml ps
python AlertService/tests/verify_phase2c.py
```

Đã chạy ngày 2026-10-11: service healthy; script qua Gateway kiểm 401/403, danh mục v1→v3, sự kiện v2 vẫn được nhận khi v3 bật, sự kiện bị bỏ qua khi cả mã tắt, filter/chi tiết/ảnh bbox/thông số, `NewAlert`/`AlertUpdate`/`ClipReady`, giao/xác nhận/khắc phục/đóng/đánh dấu sai. Clip từ ảnh thử một lần chuyển `UNAVAILABLE`; script bơm một `lv.clip.done` giả để xác nhận nhánh `READY`. Clip MP4 thật từ RTSP đã được kiểm ở [2B](phase-2b-detection-sitting.md); thử nghiệm 2C này chưa kiểm thời gian phản hồi <2 giây trên camera hiện trường. Script dùng mật khẩu seed Development; nếu đã đổi, đặt `LV_TEST_ADMIN_PASSWORD` và `LV_TEST_MOD_PASSWORD`.
