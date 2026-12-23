# Học code — Tái cấu trúc thư mục microservice

## 1. Nói cho người thường hiểu

Mỗi chương trình backend giờ có một thư mục riêng ngay ở gốc dự án, ví dụ `CameraService/`, `AlertService/`. Nhờ vậy có thể tìm mã nguồn, Dockerfile và bài kiểm thử của một service từ cùng một chỗ. Tên thư mục giống tên lớp chức năng, còn tên mà các container gọi nhau (`camera-service`, `alert-service`) vẫn giữ nguyên.

## 2. Nghiệp vụ

Đợt này sắp xếp lại mã nguồn của năm service Python đã chạy ở Phase 2, không thêm nghiệp vụ camera hay cảnh báo. Giữ khả năng một camera được gán nhiều kịch bản tùy chọn; thêm camera không tự chọn hành vi. API, dữ liệu và event hiện có phải tiếp tục chạy sau khi build từ đường dẫn mới. Service Phase 3–5 chỉ có trong ROADMAP, chưa tạo thư mục giả.

## 3. Luồng

```text
CameraService/ (mã nguồn) ── build.context ──> image camera-service
                                                │ Docker DNS: camera-service:5101
web ──> ApiGateway :8888 ──> CameraService API ─┼─> Postgres
                                │                └─> DetectionSittingService
                                └─> kịch bản/vùng theo camera
DetectionSittingService ──> Redis analytics:events ──> AlertService
AlertService ──> Redis notifications:events ──> NotificationService ──> web
SystemService ──> kiểm tra trạng thái các service và dữ liệu minh chứng
```

Đổi folder chỉ ảnh hưởng cách Docker tìm nguồn để build và cách script tìm gốc repo. URL HTTP, WebSocket và tên Redis stream không lấy từ tên thư mục.

## 4. File đã code và mục đích

| File/thư mục | Tác dụng |
|---|---|
| `CameraService/`, `DetectionSittingService/`, `AlertService/`, `NotificationService/`, `SystemService/` | Mã nguồn chuyển nguyên vẹn từ `services/` ra gốc; mỗi service có README riêng. |
| [`docker-compose.dev.yml`](../../docker-compose.dev.yml) | Năm `build.context` chỉ đến thư mục PascalCase; Compose service ID giữ nguyên. |
| `CameraService/tests/verify_phase2a.py`, `DetectionSittingService/tests/verify_phase2b.py`, `verify_phase2b_rtsp.py`, `redis_fixture.py`, `AlertService/tests/verify_phase2c.py`, `NotificationService/tests/verify_phase2d.py` | Sáu script đổi repo root từ `parents[3]` thành `parents[2]`. |
| [`docs/ROADMAP.md`](../ROADMAP.md), [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md), [`docs/API-CONTRACT.md`](../API-CONTRACT.md), `docs/learn/phase-2*.md` | Đường dẫn source, lệnh và sơ đồ nhất quán với cây hiện tại. |
| [`README.md`](../../README.md), README trong năm service | Bản đồ repo, sở hữu dữ liệu, cấu hình và cách chạy. |
| [`docs/architecture/microservice-restructure-plan.md`](../architecture/microservice-restructure-plan.md) | Quyết định, phạm vi và biên bản triển khai. |

## 5. Kiến thức liên quan

- **Build context** là thư mục Docker được phép đọc khi build image. `COPY app/` trong Dockerfile vẫn hoạt động vì `app/` nằm trong từng thư mục service mới.
- **Compose service ID** là tên dùng trên Docker network. Ocelot và các service Python vẫn gọi `camera-service:5101`; đổi ID cùng lúc sẽ buộc sửa nhiều hợp đồng mạng mà yêu cầu tổ chức thư mục không cần.
- **`parents[2]`**: từ `CameraService/tests/verify_phase2a.py`, `parents[0]` là `tests`, `[1]` là `CameraService`, `[2]` là gốc repo. Script cần gốc repo để tìm Compose/fixture.
- **Dữ liệu lâu dài** nằm ở named volume và database, không nằm trong thư mục mã nguồn. `up -d --build` tạo lại container mà không xóa volume.

## 6. Cách kiểm tra

Từ gốc repo, chạy:

```powershell
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build camera-service detection-sitting alert-service notification-service system-service
docker compose -f docker-compose.dev.yml ps
python -m unittest discover -s DetectionSittingService/tests -p test_geometry.py -v
python CameraService/tests/verify_phase2a.py
python DetectionSittingService/tests/verify_phase2b.py
python AlertService/tests/verify_phase2c.py
npm.cmd --prefix web run build
```

Kiểm thử RTSP và Phase 2D cần publisher mẫu; xem [bài học Phase 2B](phase-2b-detection-sitting.md) và [Phase 2D](phase-2d-web-integration.md). Khi publisher đã chạy, kiểm tra thêm:

```powershell
python DetectionSittingService/tests/verify_phase2b_rtsp.py
python NotificationService/tests/verify_phase2d.py
```

**Kết quả ngày 2026-10-11:** Compose config hợp lệ; năm image Python build thành công và đạt healthcheck. Năm unit test hình học, build web, Phase 2A, 2B, 2C, RTSP 2B và Phase 2D đều đạt từ đường dẫn mới. RTSP 2B đo được 4,5 FPS sau khởi động; Phase 2D đo 0,08 giây từ event đến alert. Các liên kết Markdown trong tài liệu hiện hành đã được kiểm tra; không còn tham chiếu source cũ `services/<name>` ngoài biên bản lịch sử. Container RTSP mẫu đã dừng sau kiểm thử. Đối chiếu ảnh giao diện Phase 2D vẫn đang mở theo ROADMAP.

## 7. Dọn repo ngày 2026-12-23

- **Bỏ file sinh ra khỏi git:** `web/dist/` (Dockerfile của web tự chạy `npm run build`) và `IdentityService/IdentityService.Api/data/audit-outbox/` (dữ liệu audit lúc chạy). Hai đường dẫn này đã được thêm vào `.gitignore`; file trên máy vẫn còn.
- **Gom biến môi trường trong Compose:** `docker-compose.dev.yml` khai báo `x-python-auth` (Identity URL + JWT), `x-postgres-url` và `x-internal-key` một lần, rồi mỗi service Python gộp vào bằng `<<: [...]`. Muốn đổi khóa JWT cho service Python thì sửa một chỗ.
- **File cấu hình chỉ chứa giá trị mẫu:** `IdentityService/IdentityService.Api/appsettings.json` và `appsettings.example.json` chỉ còn giá trị `CHANGE_ME_*`. `appsettings.Development.json` nằm trong `.gitignore` và `.dockerignore`; container lấy giá trị thật từ biến môi trường của Compose, vì `LocalSharedConfigBootstrap` nạp biến môi trường sau cùng nên chúng thắng giá trị trong file.
- **Chặn bí mật khi commit:** [`scripts/check_secrets.py`](../../scripts/check_secrets.py) tìm mật khẩu trong chuỗi kết nối, các cặp `password/secret/key/token = "..."`, private key, token GitHub/AWS và IP công khai; bỏ qua giá trị mẫu như `CHANGE_ME`, `development-only`, `${VAR}`. Hook [`.githooks/pre-commit`](../../.githooks/pre-commit) chạy nó trên phần sắp commit; workflow `.github/workflows/secret-scan.yml` chạy trên toàn repo mỗi lần push.
- **Docs được công bố có chọn lọc:** `.gitignore` chỉ đưa vào git ROADMAP, API-CONTRACT, ARCHITECTURE, `phase-*.md`, `learn.md`, `docs/learn/` và kế hoạch tái cấu trúc; bản nháp, slide và tài liệu tham khảo vẫn ở máy. Link trong bài 2A/2B/2C đã trỏ sang đường dẫn sau đợt chia lớp.
- **MongoDB chạy theo profile:** chưa service nào dùng Mongo, nên Compose chỉ chạy khi thêm `--profile mongo`. Volume `lv_mongo_dev` cũ không bị xóa.

Cách kiểm tra: lưu `docker compose -f docker-compose.dev.yml config` trước và sau khi sửa rồi so sánh. Kết quả ngày 2026-12-23: biến môi trường của mọi service giống hệt; khác biệt duy nhất là Mongo không còn trong cấu hình mặc định và có thêm các khối `x-*`. Chưa chạy lại `up --build`.
