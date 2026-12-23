# Biên bản tái cấu trúc thư mục microservice

> Trạng thái: đã triển khai ngày 2026-10-11. Nguồn yêu cầu hiện hành: [ROADMAP](../ROADMAP.md) phiên bản 2.2.

## Quyết định

Năm service Python đã có được chuyển ra gốc repository, ngang cấp `ApiGateway/` và `IdentityService/`. Tên thư mục mã nguồn dùng PascalCase theo yêu cầu của dự án. Mỗi service giữ `app/`, `tests/` nếu có, `Dockerfile`, `.dockerignore` và `requirements.txt`; không gộp package hay đổi schema. Đây là quy ước tổ chức monorepo; ranh giới microservice còn nằm ở hợp đồng API, event, cấu hình và dữ liệu mỗi service sở hữu.

| Trước | Hiện tại | Compose/DNS giữ nguyên |
|---|---|---|
| `services/camera-service/` | `CameraService/` | `camera-service` |
| `services/detection-sitting/` | `DetectionSittingService/` | `detection-sitting` |
| `services/alert-service/` | `AlertService/` | `alert-service` |
| `services/notification-service/` | `NotificationService/` | `notification-service` |
| `services/system-service/` | `SystemService/` | `system-service` |

Thư mục `services/` đã rỗng và được bỏ. Các service Phase 3–5 trong ROADMAP là kế hoạch; chưa tạo thư mục trống. Khi thêm service mới, đặt folder PascalCase ở gốc và khai báo Compose ID theo hợp đồng runtime của nó.

## Các chỗ đã cập nhật

1. Năm `build.context` trong `docker-compose.dev.yml` trỏ tới folder mới. Dockerfile không cần sửa vì COPY tương đối với build context của chính service.
2. Sáu script tích hợp dùng `Path(__file__).resolve().parents[2]` để tìm repo root sau khi chuyển lên một cấp. Unit test hình học dùng `parents[1]` để tìm service root nên giữ nguyên.
3. ROADMAP, tài liệu kiến trúc/hợp đồng và bài học Phase 2 đã đổi đường dẫn source và ví dụ lệnh. README gốc và README cho từng service ghi vai trò, dữ liệu, cấu hình, cách kiểm thử.
4. `docs/architecture/repository-structure.md` và `containerization.md` được gắn nhãn phương án NestJS lịch sử. `web/src/services/` trong tài liệu migration TypeScript là service client của web, không liên quan tới thư mục backend vừa chuyển.

Compose service ID, hostname, port, Gateway route, môi trường, Postgres/SQL Server schema, Redis stream, named volume và event format giữ nguyên để không đổi hợp đồng chạy. Việc build lại có thể tạo lại container dev trong thời gian ngắn; không xóa volume.

## Kiểm chứng

- `docker compose -f docker-compose.dev.yml config --quiet`: đạt.
- `docker compose -f docker-compose.dev.yml up -d --build camera-service detection-sitting alert-service notification-service system-service`: năm image build thành công; các service đạt Docker healthcheck.
- Năm unit test hình học, web build, Phase 2A/2B/2C, RTSP 2B và Phase 2D đều đạt sau di chuyển. Chi tiết và lệnh: [bài học tái cấu trúc](../learn/repository-microservice-restructure.md).

Vì repository làm việc hiện tại không có `.git`, không thể xác nhận rename detection hoặc tạo commit bằng Git tại đây. Nội dung di chuyển được kiểm tra qua cây file và Docker build.
