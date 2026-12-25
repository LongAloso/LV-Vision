# LV Vision

Monorepo giám sát camera và cảnh báo hành vi. [ROADMAP](docs/ROADMAP.md) là nguồn yêu cầu theo giai đoạn; [API contract](docs/API-CONTRACT.md) mô tả giao tiếp giữa các service. Tài liệu hướng dẫn code và kết quả kiểm tra nằm trong [docs/learn](docs/learn/README.md).

**Công nghệ:** .NET 8 (Ocelot, EF Core), Python (FastAPI, SQLAlchemy, Ultralytics YOLO pose, OpenCV), Vue 3 + TypeScript, PostgreSQL, SQL Server, Redis Streams, RabbitMQ, Docker Compose.

**Trạng thái:** đang phát triển. Luồng phát hiện người ngồi trong vùng, cảnh báo, clip minh chứng, thông báo và báo cáo đã có code; các detector khác (ngã, nằm, PPE) và FaceID chưa làm.

```mermaid
flowchart LR
  Cam[Camera RTSP] --> Det[DetectionPoseService]
  Det -->|Redis Streams| Alert[AlertService]
  Alert -->|Redis Streams| Noti[NotificationService]
  Alert --> PG[(PostgreSQL)]
  Report[ReportService] --> PG
  Web[Web Vue] --> GW[ApiGateway]
  GW --> Id[IdentityService]
  GW --> CamSvc[CameraService]
  GW --> Alert
  GW --> Noti
  GW --> Report
  GW --> Sys[SystemService]
  GW --> Model[ModelService]
  Trainer[TrainingWorker, tùy chọn] --> Model
  Model --> PG
```

## Cấu trúc đang chạy

| Thư mục mã nguồn | Compose service | Vai trò |
|---|---|---|
| [ApiGateway](ApiGateway/) | `apigateway` | Cổng API Ocelot, port 8888 |
| [IdentityService](IdentityService/) | `identityservice` | Đăng nhập, JWT và phân quyền |
| [CameraService](CameraService/) | `camera-service` | Camera, địa điểm, kịch bản và vùng |
| [DetectionPoseService](DetectionPoseService/) | `detection-pose` | Phát hiện ngồi trong vùng giám sát |
| [AlertService](AlertService/) | `alert-service` | Cảnh báo, danh mục hành vi và khắc phục |
| [NotificationService](NotificationService/) | `notification-service` | Thông báo và WebSocket |
| [ReportService](ReportService/) | `report-service` | Thống kê cảnh báo và xuất Excel |
| [SystemService](SystemService/) | `system-service` | Tổng hợp trạng thái hệ thống |
| [ModelService](ModelService/) | `model-service` | Các bản model AI, điểm thi, bản được chọn; bộ ảnh huấn luyện và nhãn |
| [TrainingWorker](TrainingWorker/) | `training-worker` | Dạy model bằng card đồ họa NVIDIA; tùy chọn, chỉ chạy với `--profile train` |
| [web](web/) | `web` | Giao diện Vue |

Tên thư mục dùng PascalCase theo quy ước mã nguồn. Tên Compose, hostname nội bộ và URL API là hợp đồng runtime riêng; đổi thư mục không đổi các tên đó. Các service của giai đoạn sau chỉ được tạo khi triển khai giai đoạn tương ứng.

## Chạy môi trường phát triển

```powershell
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml ps
```

Các biến môi trường mẫu ở [.env.example](.env.example). Gateway: `http://localhost:8888`; web: `http://localhost:3000`. Compose quản lý Postgres, SQL Server, Redis, RabbitMQ và các service. MongoDB chưa được service nào dùng nên chỉ chạy khi thêm `--profile mongo`. Không chạy `down -v` nếu muốn giữ dữ liệu dev.

Xem [hướng dẫn tái cấu trúc](docs/learn/repository-microservice-restructure.md) để hiểu đường dẫn build, script kiểm thử và giới hạn của thay đổi này.

## Cấu hình và bí mật

Mật khẩu, khóa JWT và chuỗi kết nối thật không được commit. Compose đọc chúng từ `.env` (mẫu: [.env.example](.env.example)). Khi chạy IdentityService bằng `dotnet run`, chép [appsettings.example.json](IdentityService/IdentityService.Api/appsettings.example.json) thành `appsettings.Development.json` (đã có trong `.gitignore`) rồi điền giá trị máy mình; image Docker không chép file này vào.

Sau khi clone, bật hook chặn commit có mật khẩu (cần Python):

```powershell
git config core.hooksPath .githooks
```

Quét toàn repo bằng tay: `python scripts/check_secrets.py --all`. GitHub Actions cũng chạy lệnh này ở mỗi lần push.

