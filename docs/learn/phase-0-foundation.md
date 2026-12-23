# Học code Phase 0 — Nền tảng chạy local

> Trạng thái kiểm tra Phase 0 ngày 2026-10-11: PostgreSQL, MongoDB, Redis, RabbitMQ, SQL Server và IdentityService đều `healthy`; `GET /health/ready` trả 200; đăng nhập dev trả JWT. Từ Phase 1, Compose thêm Gateway và không publish cổng Identity ra host; các lệnh gọi trực tiếp `localhost:5000` dưới đây là biên bản phép thử Phase 0 trước thay đổi đó.

Đọc cùng [ROADMAP](../ROADMAP.md) mục 5, [sơ đồ kiến trúc](../ARCHITECTURE.md) và [hợp đồng API và event](../API-CONTRACT.md). Mở terminal tại thư mục gốc `LV_Vision/` khi chạy các lệnh dưới đây.

## 1. Nói cho người thường hiểu

Phase 0 giống việc chuẩn bị điện, nước và thẻ ra vào trước khi lắp camera. `docker-compose.dev.yml` khởi động những dịch vụ dùng chung. IdentityService là nơi đăng nhập và cấp JWT. Bốn dịch vụ Postgres, Mongo, Redis, RabbitMQ đã sẵn sàng cho các service Python ở giai đoạn sau, nhưng Phase 0 chưa đưa sự kiện AI nào vào đó.

SQL Server là phụ thuộc **hiện tại của IdentityService**. Vì thế Phase 0 chạy sáu container, dù bảng hạ tầng tổng quan của ROADMAP thường chỉ nhắc Postgres/Mongo/Redis/RabbitMQ. Không đổi Identity sang Postgres chỉ để giảm một container.

## 2. Nghiệp vụ và ranh giới

- Người phát triển có thể dựng cùng một môi trường bằng một lệnh Compose.
- IdentityService đăng nhập bằng tài khoản dev và trả JWT. Gateway giai đoạn 1 sẽ chuyển tiếp đường đăng nhập này.
- Mỗi dịch vụ có healthcheck để biết đã sẵn sàng. `running` chỉ nói tiến trình còn chạy; `healthy` chứng minh phép kiểm tra của container đã thành công.
- Password và khóa JWT lấy từ `.env` local hoặc giá trị ví dụ dành riêng cho dev. Không đưa `.env` hay JWT thật vào tài liệu, log công khai hoặc Git.
- Chưa có AI, camera, clip, API Python hay giao diện. Những sơ đồ về chúng trong `docs/ARCHITECTURE.md` là đích cho các giai đoạn sau.

## 3. Luồng chạy thực tế

```text
docker compose -f docker-compose.dev.yml up -d --build
  ├─ postgres  → dữ liệu nghiệp vụ Python về sau
  ├─ mongo     → metadata ảnh/clip/log về sau
  ├─ redis     → hàng đợi về sau
  ├─ rabbitmq  → sự kiện nội bộ
  └─ sqlserver → database LVVision cho IdentityService
        ↓ sqlserver + rabbitmq healthy
     identityservice khởi động → kiểm tra schema dev → tạo tài khoản mẫu
        ↓
POST localhost:5000/api/auth/login → JWT
```

Trên volume SQL Server mới, database `LVVision` chưa tồn tại. Nhánh Development trong `Program.cs` chạy migration đầu tiên để tạo database/bảng. Sau đó nó bổ sung các cột schema dev còn thiếu, rồi seeder tạo user mẫu. Trên volume đã có database, nhánh này chỉ chạy các câu `IF ... IS NULL` cần thiết; chạy lại không tạo thêm cột.

## 4. File sẽ code và đoạn code cần hiểu

### `.env.example`: tên các nút cấu hình

[`.env.example`](../../.env.example) là mẫu để copy thành `.env` local. `SQL_PASSWORD` là mật khẩu SQL Server; `POSTGRES_*` và `MONGO_*` dành cho hai database khác; `RABBITMQ_*` dành cho broker; `LV_JWT_KEY`, `LV_JWT_ISSUER`, `LV_JWT_AUDIENCE` là cấu hình ký và kiểm tra JWT. Chuỗi key dev chỉ là ví dụ và phải đổi khi triển khai thật.

PowerShell:

```powershell
Copy-Item .env.example .env
```

Compose tự đọc `.env` trong thư mục hiện hành để thay các biểu thức `${TÊN_BIẾN:-giá_trị_dev}`. Dấu `:-` nghĩa là dùng giá trị sau nó khi biến chưa được đặt. File `.env` hiện có trên máy có thể khác mẫu; không in toàn bộ file để kiểm tra vì nó có thể chứa bí mật.

### `docker-compose.dev.yml`: cách xếp sáu container

Trong [`docker-compose.dev.yml`](../../docker-compose.dev.yml):

| Đoạn | Ý nghĩa khi đọc code |
|---|---|
| `services: postgres/mongo/redis/rabbitmq/sqlserver/identityservice` | Mỗi tên là một container; container gọi nhau bằng tên service trên mạng `lv-vision-dev`. |
| `environment` | Chuyển cấu hình vào tiến trình. `CONNECTIONSTRINGS__SPCDATABASE` trở thành key cấu hình .NET `ConnectionStrings:SpcDatabase`. |
| `ports: "127.0.0.1:5000:5000"` | IP đầu tiên giới hạn cổng dev vào chính máy này; cổng giữa là trên máy dev, cổng cuối nằm trong container. Identity gọi SQL qua `sqlserver:1433`, không qua cổng host `1435`. |
| `volumes: lv_*_dev` | Dữ liệu database còn sau khi thay/restart container. `down -v` xóa volume, nên không dùng để sửa lỗi thông thường. |
| `healthcheck` | PostgreSQL dùng `pg_isready`, Mongo dùng `mongosh ping`, Redis dùng `redis-cli ping`, RabbitMQ dùng `rabbitmq-diagnostics ping`, SQL Server dùng `sqlcmd SELECT 1`. Identity có healthcheck trong Dockerfile gọi `/health/ready`. |
| `depends_on` với `service_healthy` | Identity chỉ bắt đầu sau khi SQL Server và RabbitMQ đã qua healthcheck. |
| `restart: unless-stopped` | Docker khởi động lại container nếu tiến trình thoát, trừ khi người dùng chủ động dừng. Healthcheck vẫn cần thiết vì restart liên tục không có nghĩa là ứng dụng khỏe. |

Trong healthcheck SQL Server, `$$MSSQL_SA_PASSWORD` dùng **hai dấu `$`** để Compose giữ lại một dấu `$` cho shell **bên trong container** đọc biến. Nếu chỉ dùng một dấu, Compose sẽ thay biến quá sớm trên máy host.

### `IdentityService/IdentityService.Api/Dockerfile`: build và chạy khác nhau

[`Dockerfile`](../../IdentityService/IdentityService.Api/Dockerfile) có hai stage:

1. `sdk:8.0` restore và `dotnet publish` source C# từ build context gốc. Vì vậy Compose đặt `build.context: .`, và [`Directory.Build.props`](../../Directory.Build.props) phải ở root.
2. `aspnet:8.0` chỉ nhận output đã publish, chạy bằng user không đặc quyền và lắng nghe port 5000. `HEALTHCHECK` hỏi `/health/ready`; endpoint này kiểm tra cả kết nối database.

`COPY` trong Dockerfile lấy đường dẫn **tương đối với build context**, không phải tương đối với thư mục chứa Dockerfile. Đây là lý do chạy build từ root bằng Compose.

### `Program.cs`: xử lý lần đầu trên SQL Server dev

Trong [`Program.cs`](../../IdentityService/IdentityService.Api/Program.cs), `EnsureDevelopmentSchemaAsync` chỉ được gọi khi `ASPNETCORE_ENVIRONMENT=Development`:

```csharp
if (app.Environment.IsDevelopment())
{
    await EnsureDevelopmentSchemaAsync(app.Services);
}
```

Hàm lấy `IdentityDbContext` từ scope. Với SQL Server, `CanConnectAsync()` kiểm tra database đích đã mở được chưa. Nếu chưa, `MigrateAsync()` dùng migration sẵn có để tạo database. Sau đó `ExecuteSqlRawAsync` chạy các lệnh `IF COL_LENGTH(...) IS NULL` để bổ sung `authz_version`, `active_session_id`, `measurement_display_mode`, `session_id` và index cần cho luồng đăng nhập hiện tại. `IF` giúp thao tác lặp lại an toàn trên database dev đã có.

Việc vá startup này giải quyết lỗ hổng của **môi trường Development**; nó không phải quy trình migration cho production. ROADMAP ghi IdentityService “giữ nguyên”; phần code này là ngoại lệ nhỏ đã cần để Phase 0 dựng được database trống. Khi có cơ chế migration chuẩn cho site thật, cần đánh giá lại ngoại lệ này.

Ba migration sau migration đầu hiện thiếu metadata `[Migration]`, nên không thể coi phần vá SQL startup là bằng chứng rằng chuỗi migration đã hoàn chỉnh. Đây là việc kỹ thuật còn mở, ghi trong [biên bản Phase 0](../phase-0-foundation.md#vấn-đề-còn-tồn-đọng-sau-kiểm-tra).

### `.gitignore`, tài liệu kiến trúc và hợp đồng

[`.gitignore`](../../.gitignore) loại `.env` local và output build, nhưng vẫn giữ `.env.example`. Nếu `.env` từng được Git theo dõi trước đó, `.gitignore` một mình không bỏ nó khỏi lịch sử; cần kiểm tra trạng thái Git ở repo thật.

[`ARCHITECTURE.md`](../ARCHITECTURE.md) giải thích các container sẽ nói chuyện với nhau ra sao. [`API-CONTRACT.md`](../API-CONTRACT.md) định nghĩa khuôn JSON cho detector và service về sau. Phase 0 chỉ **viết hợp đồng**, chưa có producer/consumer Python để kiểm chứng event end to end.

## 5. Kiến thức liên quan, giải thích đơn giản

| Từ | Nghĩa trong Phase 0 |
|---|---|
| Image | Bản đóng gói chương trình và thư viện. `docker build` tạo image Identity mới. |
| Container | Một lần chạy của image. Restart container không xóa named volume. |
| Named volume | Vùng lưu dữ liệu bền do Docker quản lý. Không xóa nếu muốn giữ user và database dev. |
| Migration | Các bước tạo/sửa bảng database theo version code. Database trống phải có schema trước khi seeder thêm user. |
| Seeder | Đoạn code đưa dữ liệu mẫu ban đầu, như tài khoản `admin`, vào database dev. |
| Readiness | Câu hỏi “đã sẵn sàng nhận request chưa?”. `/health/ready` kiểm tra nhiều hơn tiến trình còn sống. |
| JWT | Thẻ đăng nhập dạng chuỗi được Identity ký. Khi test chỉ cần xác nhận có token, không cần in token ra màn hình. |

## 6. Cách tự kiểm tra và đọc lỗi

```powershell
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml ps
```

`config --quiet` chỉ bắt lỗi cấu hình Compose. Trong `ps`, sáu service nền tảng phải ở trạng thái `healthy`. Phép thử API của **Phase 0 trước khi bật Gateway**:

```powershell
(Invoke-WebRequest -UseBasicParsing http://localhost:5000/health/ready).StatusCode
$body = @{ userNameOrEmail = 'admin'; password = 'Admin@123' } | ConvertTo-Json
$result = Invoke-RestMethod -Uri http://localhost:5000/api/auth/login -Method Post -ContentType 'application/json' -Body $body
[bool]($result.accessToken -or $result.token)
```

Kết quả mong đợi: `200` và `True`. `Admin@123` chỉ là mật khẩu seed mặc định của Development trong source hiện tại; nếu đã đổi password hoặc giữ volume cũ, dùng tài khoản dev phù hợp với dữ liệu trên máy. Không chạy lệnh in toàn bộ `$result` vì nó chứa JWT.

Với Compose **từ Phase 1**, gọi `http://localhost:8888/health` và `http://localhost:8888/identityservice/api/auth/login` theo [bài học Gateway](phase-1-api-gateway.md); cổng 5000 chỉ dùng nội bộ giữa container.

Nếu Identity restart liên tục:

```powershell
docker compose -f docker-compose.dev.yml logs --tail 80 identityservice
docker compose -f docker-compose.dev.yml ps
```

- `Cannot open database ...`: kiểm tra SQL Server `healthy`, tên database và connection string. Trên volume trống, xem migration có chạy không.
- `Invalid column name ...`: code Identity và schema dev lệch nhau; đọc tên cột cụ thể, không xóa volume như cách sửa mặc định.
- `401` khi login: kiểm tra tài khoản/password seed và dữ liệu đã tồn tại trong volume. Health 200 không chứng minh password đúng.
- Docker báo container `running` nhưng `/health/ready` lỗi: xem healthcheck và log; service chưa đủ điều kiện nhận request.

Kết thúc buổi dev bằng `docker compose -f docker-compose.dev.yml down` nếu muốn dừng container mà giữ dữ liệu. Chỉ dùng `down -v` khi chủ động muốn xóa toàn bộ database dev.

## Kiểm chứng trước khi đưa repository lên GitHub — 2026-10-22

Healthcheck PostgreSQL phải chỉ rõ cả user và database:

```yaml
test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-lvuser} -d ${POSTGRES_DB:-lvvision}"]
```

Nếu bỏ `-d`, `pg_isready` mặc định thử database trùng tên user (`lvuser`). Container vẫn có thể được đánh dấu healthy nhưng PostgreSQL sẽ ghi `FATAL: database "lvuser" does not exist` lặp lại trong log.

`Directory.Build.props` ghim trực tiếp `System.Security.Cryptography.Xml`, `System.Security.Cryptography.Pkcs` và `System.Formats.Asn1` ở bản `10.0.13`. Đây là bản vá cho các cảnh báo NuGet mức cao xuất hiện ở dòng 10.0.8; Pkcs 10.0.13 yêu cầu Asn1 tối thiểu 10.0.13 nên ba package phải được nâng đồng bộ.

Tự kiểm tra lại:

```powershell
dotnet test ApiGateway/ApiGateway.Tests/ApiGateway.Tests.csproj --configuration Release
dotnet test IdentityService/IdentityService.Tests/IdentityService.Tests.csproj --configuration Release
dotnet list ApiGateway/ApiGateway.Api/ApiGateway.Api.csproj package --vulnerable --include-transitive
dotnet list IdentityService/IdentityService.Api/IdentityService.Api.csproj package --vulnerable --include-transitive
```

Kết quả ngày 2026-10-22: Gateway 7/7 test đạt, Identity 13/13 test đạt và hai lệnh quét không còn báo package dễ tổn thương từ nguồn NuGet hiện hành.