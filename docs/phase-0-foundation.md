# Phase 0 — Dựng nền & giải thích từng phần cho người mới

> **Mục tiêu:** chuẩn bị nền móng để các microservice Python sau này chạy chung được. Phase này chưa tạo camera/AI; chỉ dựng các "dịch vụ dùng chung" (database, hàng đợi, IdentityService sẵn có).
> **Trạng thái:** Phase 0 đã kiểm tra trên Docker ngày 2026-10-11: sáu container `healthy`, IdentityService trả JWT khi đăng nhập. Từ Phase 1, Compose còn chạy Gateway và Identity chỉ mở cổng 5000 trong mạng Docker; người dùng đăng nhập qua `localhost:8888/identityservice/api/auth/login`.
> **Học code từng bước:** [docs/learn/phase-0-foundation.md](learn/phase-0-foundation.md). File này giữ biên bản triển khai ngắn; bài học giải thích code và lệnh verify cho người mới.

---

## 1. Những file vừa tạo

### 1.1 `.env.example` — tờ ghi địa chỉ và mật khẩu mẫu

- **Nó là gì?** Một file văn bản chứa ví dụ tên biến cấu hình. Biến cấu hình là "nút chỉnh" mà chương trình đọc khi chạy, để không ghi mật khẩu trực tiếp trong code.
- **Tại sao cần?** Mỗi người phát triển có thể dùng mật khẩu riêng trên máy mình; khi đổi mật khẩu không cần sửa code.
- **Cách dùng:** copy thành `.env` cạnh file compose; thay giá trị ví dụ bằng giá trị dành cho máy dev.
- **Không được:** commit file `.env` thật có mật khẩu vào Git; commit `.env.example` thì được vì trong đó chỉ nên có giá trị dev giả.

### 1.2 `docker-compose.dev.yml` — bản đồ các thùng chạy local

Mỗi mục dưới `services:` là một container (một chương trình đóng gói độc lập):

| Container | Vai trò dễ hiểu | Vì sao Phase 0 cần |
|-----------|-----------------|--------------------|
| `postgres` | Sổ có bảng và cột | Các service Python sẽ lưu Camera/Alert/Scenario ở đây |
| `mongo` | Kho metadata ảnh/clip/log | Giữ thông tin về bằng chứng (file lớn nằm trên volume/đĩa) |
| `redis` | Băng chuyền việc nhanh | Detector Python gửi sự kiện, worker khác nhận để xử lý |
| `rabbitmq` | Loa phát tin nội bộ | Dùng cho audit và khi cần fan-out notification |
| `sqlserver` | Database cho IdentityService | IdentityService hiện tại kết nối SQL Server; không sửa service có sẵn |
| `identityservice` | Máy cấp thẻ JWT | Đăng nhập và phân quyền; dùng lại C# hiện có |

**Các khái niệm trong file:**

- `image`: mẫu thùng lấy từ Docker Hub, ví dụ `postgres:16`.
- `ports: "5432:5432"`: số bên trái là cổng máy bạn; số bên phải là cổng bên trong container.
- `volumes`: ngăn kéo lưu dữ liệu lâu dài. Xóa container không làm mất data volume.
- `healthcheck`: Docker tự hỏi container có khỏe không. Ví dụ Redis trả `PONG`.
- `depends_on`: IdentityService chờ SQL Server và RabbitMQ `healthy` rồi mới khởi động.

### 1.2a `.gitignore` — tránh đưa bí mật local vào kho mã

File này loại `.env` và các file môi trường local khỏi Git; `.env.example` vẫn được giữ để người mới có mẫu cấu hình.

### 1.3 `Directory.Build.props` — quy tắc chung cho dự án .NET

File này giúp Dockerfile của IdentityService build được từ thư mục gốc. Nó chứa phiên bản package .NET áp dụng chung. Không cần sửa khi làm service Python; chỉ cần giữ để dự án IdentityService/Gateway build đúng.

### 1.4 `docs/ARCHITECTURE.md` — bản đồ hệ thống

Giải thích container nào gọi container nào, cổng nào dùng, dữ liệu đi qua đâu. Đây là bản phóng to kiến trúc ở ROADMAP.

### 1.5 `docs/API-CONTRACT.md` — khuôn dữ liệu nói chuyện

Định nghĩa JSON event chung để detector `detection-sitting`, `detection-fall`, `inspection-visual` có thể gửi sự kiện cho `alert-service` mà không cần cùng ngôn ngữ lập trình.

---

## 2. Luồng khởi động Phase 0

```text
docker compose đọc docker-compose.dev.yml
  ├─ khởi động PostgreSQL (sổ service Python)
  ├─ khởi động MongoDB (metadata bằng chứng)
  ├─ khởi động Redis (hàng đợi nhanh)
  ├─ khởi động RabbitMQ (hàng đợi sự kiện nội bộ)
  ├─ khởi động SQL Server (database IdentityService)
  └─ build + chạy IdentityService C# (cấp JWT)
```

**Lệnh chạy:**

```bash
# Chỉ chạy hạ tầng (không build IdentityService)
docker compose -f docker-compose.dev.yml up -d postgres mongo redis rabbitmq sqlserver

# Chạy cả IdentityService (lần đầu cần build, có thể mất vài phút)
docker compose -f docker-compose.dev.yml up -d --build identityservice

# Xem container + health
docker compose -f docker-compose.dev.yml ps

# Xem log IdentityService nếu lỗi
docker compose -f docker-compose.dev.yml logs -f identityservice

# Tắt container (giữ lại volume dữ liệu)
docker compose -f docker-compose.dev.yml down

# Chỉ khi thật sự muốn xóa cả dữ liệu test:
# docker compose -f docker-compose.dev.yml down -v
```

> Lệnh `down -v` xóa volume có database. Đừng chạy trừ khi bạn chủ động muốn xóa dữ liệu local.

---

## 3. Phase 0 đã kiểm tra được gì

- Docker Engine: có thể gọi `docker --version`.
- Docker Compose: có thể gọi `docker compose version`.
- Python: máy đang có Python 3.11.
- PostgreSQL container: `pg_isready` trả `accepting connections`.
- Redis container: `redis-cli ping` trả `PONG`.
- MongoDB và RabbitMQ: Docker báo `healthy`.
- SQL Server: `sqlcmd` kết nối được và container `healthy`.
- IdentityService: build từ root thành công, container `healthy`; `GET /health/ready` trả HTTP 200; `POST /api/auth/login` với user dev `admin` trả JWT. Không ghi token vào tài liệu.
- Sau khi giới hạn toàn bộ cổng Compose vào `127.0.0.1`, sáu container vẫn `healthy`, readiness 200 và login trả JWT (2026-10-11). `dotnet test IdentityService/IdentityService.sln --no-restore` pass 13/13.
- Lần đầu chạy với volume SQL Server trống: IdentityService Development tạo database `LVVision` bằng migration có sẵn, rồi bổ sung các cột tương thích cho schema dev. Trước khi sửa, ứng dụng restart vì database chưa tồn tại; sau đó seed lỗi thiếu `authz_version`.
- Docker build còn cảnh báo `NU1903` cho package `System.Security.Cryptography.Xml` 10.0.8. Đây là việc cần xử lý trước production; không cản trở tiêu chí chạy dev của Phase 0.

### Vấn đề còn tồn đọng sau kiểm tra

- Ba migration Identity sau migration đầu (`AddAuthzVersionToUsers`, `AddSingleClientSession`, `AddMeasurementDisplayMode`) không có metadata `[Migration]` như migration đầu. Startup Development hiện vá cột trực tiếp nên dev/login chạy, nhưng chưa thể tin cậy chuỗi migration để tái tạo/nâng cấp schema; cần chuẩn hóa và kiểm tra lịch sử migration trước khi áp dụng tự động trên database đã có dữ liệu.
- Luồng tạo database từ volume SQL Server hoàn toàn mới đã tạo được `LVVision` trong lần kiểm tra đầu, nhưng sau khi vá cột `authz_version` chưa chạy lại toàn bộ phép thử trên một volume trống độc lập. Readiness/login đã được kiểm tra trên volume dev hiện tại, kể cả sau khi recreate container.
- Các `appsettings*.json` của IdentityService chứa giá trị connection string, mật khẩu hoặc key viết sẵn từ source kế thừa. Compose ghi đè những key cần cho môi trường dev này, nhưng các giá trị trong source/image vẫn cần rà soát, loại bỏ và thay/thu hồi nếu là bí mật thật trước khi chia sẻ hoặc triển khai.
- Cảnh báo NuGet `NU1903` nêu trên cần được xử lý trước production. Phase 0 chỉ xác nhận môi trường phát triển; chưa phải nghiệm thu bảo mật production.

---

## 4. Việc cần bạn làm (nếu phát sinh)

### Hiện tại: chưa cần camera hay model `.pt`

Chưa đến Phase 2B nên chưa cần cắm camera, chia sẻ RTSP URL hoặc tìm/tải model `.pt`. Khi tới Phase 2B tôi sẽ báo rõ:

1. Nếu có camera thử nghiệm: nhờ bạn cung cấp RTSP URL (có thể che user/password khi gửi ở chat; nhập bí mật trực tiếp vào `.env` local).
2. Nếu chưa có camera: dùng video mẫu/ảnh công khai hoặc video tự quay để kiểm tra luồng ban đầu.
3. Model `.pt`: trước khi tải sẽ xác định license, loại model và yêu cầu GPU; không tự tải/chạy file model từ nguồn không rõ.

### Nếu IdentityService build thất bại

Gửi tôi 20-30 dòng cuối của:

```bash
docker compose -f docker-compose.dev.yml build identityservice
```

Tôi sẽ phân loại lỗi (không tải được package, thiếu file, hoặc cấu hình database) rồi sửa trước khi chuyển Phase 1.

---

## 5. Tiêu chí hoàn thành Phase 0

- [x] `.env.example` có biến cấu hình dev, không lưu secret production.
- [x] `.gitignore` loại `.env` local nhưng giữ `.env.example`.
- [x] `docker-compose.dev.yml` khai báo PostgreSQL, MongoDB, Redis, RabbitMQ, SQL Server, IdentityService.
- [x] `Directory.Build.props` được đặt ở root để Dockerfile .NET tìm thấy.
- [x] `docs/ARCHITECTURE.md` và `docs/API-CONTRACT.md` đã tạo.
- [x] `docs/learn/phase-0-foundation.md` giải thích từng file code, luồng và cách tự kiểm tra.
- [x] PostgreSQL, MongoDB, Redis, RabbitMQ chạy; Redis + PostgreSQL đã kiểm tra được.
- [x] IdentityService container build/chạy và health/login được kiểm tra (2026-10-11).
- [x] Tài liệu này được cập nhật kết quả cuối cùng trước khi chuyển Phase 1.

**Không chuyển sang Phase 1 cho đến khi IdentityService chạy hoặc đã ghi rõ lỗi còn tồn tại và hướng xử lý.**
