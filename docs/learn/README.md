# Học code LV Vision theo từng giai đoạn

Đọc [ROADMAP](../ROADMAP.md) để biết **cần làm gì**, rồi mở bài học tương ứng để biết **code đang chạy như thế nào và tự kiểm tra ra sao**.

| Giai đoạn | Bài học | Trạng thái |
|---|---|---|
| 0 — Nền tảng | [phase-0-foundation.md](phase-0-foundation.md) | Có code, đã kiểm tra Docker và login |
| 1 — Gateway | [phase-1-api-gateway.md](phase-1-api-gateway.md) | Có code, 7 test pass; Docker health, login, CORS và chặn ConfigCenter đã kiểm tra |
| 2A — Camera, địa điểm, kịch bản | [phase-2a-camera-service.md](phase-2a-camera-service.md) | Có code, CRUD/auth/WS đã kiểm tra qua Gateway |
| 2B — Detector ngồi lối đi | [phase-2b-detection-pose.md](phase-2b-detection-pose.md) | Docker healthy; ảnh mẫu, Redis event, RTSP 5 fps, JPEG/MP4 và quyền truy cập đã kiểm chứng; còn cần đánh giá độ chính xác tại site |
| 2C — Cảnh báo và danh mục | [phase-2c-alert-service.md](phase-2c-alert-service.md) | Docker healthy; API, Redis, WS, version và xử lý cảnh báo đã kiểm qua Gateway |
| 2D — Web và kết nối toàn luồng | [phase-2d-web-integration.md](phase-2d-web-integration.md) | Build và RTSP/preview ảnh sạch + pose/alert/clip/notification/system đã đạt; còn đối chiếu ảnh 4 màn và camera thật |
| Tái cấu trúc thư mục service | [repository-microservice-restructure.md](repository-microservice-restructure.md) | Năm service Python ở gốc với tên PascalCase; Compose, web build và bài tích hợp Phase 2A–2D đã đạt |
| Tái cơ cấu bên trong service | [refactor-service-internals.md](refactor-service-internals.md) | Đã chia lớp theo dependency direction; compile, 5 unit test, build, container health và kiểm tra tích hợp Phase 2A/2B đều đạt |
| Kết nối EZVIZ C6N/TY1/TY2 | [connect-ezviz-rtsp.md](connect-ezviz-rtsp.md) | Hướng dẫn RTSP, polygon và xử lý lỗi |
| Sao lưu và khôi phục | [backup-restore.md](backup-restore.md) | Đã sao lưu, thử vào cơ sở dữ liệu tạm, và khôi phục ghi đè thật trên bộ thử: dữ liệu trở lại y nguyên |
| Bộ thử riêng và cổng video | [test-stack.md](test-stack.md) | Mười hai bài trọn luồng, gồm gửi tin ra điện thoại, báo khi máy tắt, camera bị xê dịch, model AI và bộ ảnh huấn luyện, với máy chủ giả; cổng video thử với camera giả, đang tắt |
| 3 — Detector và báo cáo | [phase-3-detectors-reports.md](phase-3-detectors-reports.md) | Báo cáo API/XLSX và web đã build, kiểm qua Gateway; detector mới và FaceID còn mở |
| 4–5 | Chưa tạo | Chưa code |

## Quy tắc khi làm các giai đoạn sau

Mỗi thay đổi code phải cập nhật bài học cùng giai đoạn trong cùng lượt làm việc. Bài học gồm sáu phần theo ROADMAP: nói dễ hiểu, nghiệp vụ, luồng, file và đoạn code chính, kiến thức liên quan, cách tự kiểm tra. Dẫn đến **file thật và lệnh chạy thật**; đánh dấu rõ phần nào đã chạy, phần nào chỉ là thiết kế. Nếu một tài liệu cũ mâu thuẫn với ROADMAP hoặc code hiện tại, ghi rõ mâu thuẫn trước khi làm theo nó.

Tài liệu [phase-0-foundation ở thư mục cha](../phase-0-foundation.md) là biên bản triển khai và vận hành ngắn; bài trong `docs/learn/` là hướng dẫn học code.

## Các khác biệt đã đối chiếu

- SignalR có bước `negotiate`; FastAPI WebSocket trong ROADMAP dùng `/ws/...` và không tự có bước đó. ROADMAP đã được chỉnh lại trước khi triển khai Gateway.
- ROADMAP ghi IdentityService “giữ nguyên”, nhưng Phase 0 cần vá startup Development để tạo database SQL Server trống và bổ sung cột dev thiếu. Bài [Phase 0](phase-0-foundation.md) chỉ rõ ngoại lệ và giới hạn của nó.
