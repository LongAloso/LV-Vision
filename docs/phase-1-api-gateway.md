# Phase 1 — API Gateway C# Ocelot

> **Trạng thái 2026-10-11:** Gateway đã build, chạy healthy trong Docker và chuyển tiếp đăng nhập tới IdentityService. Bài [học code Phase 1](learn/phase-1-api-gateway.md) đi từ từng phần `Program.cs` tới lệnh tự kiểm tra.

## Mục tiêu và phạm vi đã làm

Gateway là cổng HTTP/WS của ứng dụng. Client dùng `localhost:8888`; IdentityService chỉ còn cổng 5000 trong mạng Docker. `ApiGateway.sln` chứa ứng dụng và project test.

| File | Vai trò |
|---|---|
| [`Program.cs`](../ApiGateway/ApiGateway.Api/Program.cs) | Khởi động Kestrel, lấy cấu hình, xếp middleware theo thứ tự và chạy Ocelot. |
| [`ocelot.json`](../ApiGateway/ApiGateway.Api/ocelot.json) | Mười tuyến: Identity, năm service nghiệp vụ, detector ngồi, ba WebSocket. |
| [`ConfigCenterBootstrap.cs`](../ApiGateway/ApiGateway.Api/ConfigCenter/ConfigCenterBootstrap.cs) | Gọi trực tiếp Identity `/api/config/latest` bằng internal key; dùng snapshot khi có lỗi. |
| [`DownstreamRouteOverrides.cs`](../ApiGateway/ApiGateway.Api/Configuration/DownstreamRouteOverrides.cs) | Đổi host/port theo `DownstreamServices:<RouteName>:{Host,Port}`. |
| [`GatewayPathPolicy.cs`](../ApiGateway/ApiGateway.Api/Configuration/GatewayPathPolicy.cs) | Nhận diện cả `/identityservice/config` và endpoint thật `/identityservice/api/config`. |
| [`SecurityHeadersMiddleware.cs`](../ApiGateway/ApiGateway.Api/Middleware/SecurityHeadersMiddleware.cs) | Thêm các HTTP security header. |
| [`Dockerfile`](../ApiGateway/ApiGateway.Api/Dockerfile), [`docker-compose.dev.yml`](../docker-compose.dev.yml) | Build .NET 8 và nối Gateway với Identity qua mạng Docker. |
| [`RoutingTests.cs`](../ApiGateway/ApiGateway.Tests/RoutingTests.cs) | Kiểm tra luật chặn ConfigCenter và tuyến Identity giữ nguyên `/api`. |

## Cách `Program.cs` xử lý một request

1. Cấu hình Kestrel tối đa 2.000 kết nối, 1.000 kết nối nâng cấp WebSocket, timeout keep-alive 130 giây và header 30 giây. Console logging dùng Information trong Development, Warning ở môi trường khác.
2. `ConfigCenterBootstrap.ApplyAsync` nạp cấu hình từ IdentityService trước khi đăng ký dịch vụ. `ocelot.json` nạp tiếp, tự reload trong Development; biến môi trường và `DownstreamRouteOverrides` có thể đổi địa chỉ downstream.
3. Đăng ký Ocelot, Brotli/Gzip, Swagger cho Development và chính sách `GatewayCors`. Origin local lấy từ `appsettings.json`; không lấy danh sách origin từ ConfigCenter.
4. `ForwardedHeaders` chỉ tin mạng proxy đã cấu hình (`172.16.0.0/12`, tối đa một hop). Middleware đặt lại `X-Forwarded-For` bằng IP đã qua bước kiểm tra. Production bật HSTS và HTTPS redirect.
5. Response compression, security headers và đồng hồ request chạy trước Ocelot. Chỉ request từ 1.000 ms trở lên được ghi log chậm; `/health` không ghi log này.
6. Middleware `OPTIONS` trả 204 cho origin được phép và 403 cho origin khác. WebSocket ping mỗi 30 giây. Sau routing/CORS, `GET /health` trả trạng thái Gateway; đường ConfigCenter nội bộ trả 404. Request còn lại đi vào Ocelot.

### Đọc từng lệnh trong `Program.cs`

Các dòng `using` nhập kiểu từ .NET, Ocelot và các lớp Gateway; dấu `{}` xác định phạm vi của khối ngay trên nó. Bảng dưới giải thích từng lệnh có tác dụng khi chạy, theo đúng thứ tự file.

| Dòng/lệnh | Vì sao có trong Gateway |
|---|---|
| `WebApplication.CreateBuilder(args)` | Tạo bộ cấu hình, DI và web host từ tham số chạy. |
| `ConfigureKestrel(kestrel => ...)` | Chỉnh web server nhận HTTP/WS. |
| `MaxConcurrentConnections = 2000` | Giới hạn tổng kết nối cùng lúc. |
| `MaxConcurrentUpgradedConnections = 1000` | Giới hạn kết nối đã nâng cấp sang WebSocket. |
| `KeepAliveTimeout = 130s` | Cho phép giữ HTTP connection nhàn rỗi trong khoảng này. |
| `RequestHeadersTimeout = 30s` | Giới hạn thời gian gửi hết HTTP headers. |
| `ClearProviders(); AddConsole()` | Chọn console làm nơi ghi log. |
| `SetMinimumLevel(Development ? Information : Warning)` | Dev ghi chi tiết hơn production. |
| `await ConfigCenterBootstrap.ApplyAsync(builder)` | Nạp cấu hình chung trước khi đăng ký dịch vụ. |
| `env = builder.Environment.EnvironmentName` | Lấy tên môi trường để tìm file Ocelot bổ sung. |
| `reloadOcelotOnChange = IsDevelopment()` | Dev tự đọc lại file route khi sửa. |
| `AddJsonFile("ocelot.json", optional:false, ...)` | Bắt buộc có bảng route chính. |
| `AddJsonFile($"ocelot.{env...}.json", optional:true, ...)` | Cho phép file route riêng từng môi trường. |
| `AddEnvironmentVariables()` | Biến môi trường ghi đè cấu hình file. |
| `DownstreamRouteOverrides.Apply(...)` | Áp host/port theo tên route; xem lớp override. |
| `AddOcelot(builder.Configuration)` | Đăng ký bộ định tuyến Ocelot vào DI. |
| `AddResponseCompression(options => ...)` | Bật nén HTTP response. |
| `EnableForHttps = true` | Có thể nén cả response HTTPS. |
| `Providers.Add<Brotli...>(); Providers.Add<Gzip...>()` | Cho browser chọn một trong hai kiểu nén. |
| `MimeTypes = ...Concat(["application/json"])` | Thêm JSON vào các kiểu nội dung được nén. |
| `Configure<Brotli.../Gzip...>(Fastest)` | Ưu tiên tốc độ nén. |
| `AddEndpointsApiExplorer(); AddSwaggerGen()` | Tạo tài liệu API cho phần Gateway trong dev. |
| `GetSection("GatewayCors")` | Đọc chính sách CORS riêng Gateway. |
| `AllowedOrigins.Get<string[]>() ?? Array.Empty<string>()` | Lấy origin được phép; mặc định danh sách rỗng. |
| `AllowCredentials = GetValue(..., true)` | Quyết định có trả header cho credential không. |
| `AddPolicy("CorsPolicy", ...)` | Đặt tên chính sách để gắn vào pipeline. |
| `WithOrigins(allowedOrigins)` | Chỉ cho các web origin đã khai báo. |
| `SetIsOriginAllowed(_ => false)` | Nếu chưa khai báo origin, từ chối cross-origin. |
| `AllowAnyHeader().AllowAnyMethod()` | Chấp nhận header/phương thức từ origin đã qua kiểm tra. |
| `AllowCredentials()/DisallowCredentials()` | Trả hoặc bỏ header cho cookie/credential theo cấu hình. |
| `Configure<ForwardedHeadersOptions>(...)` | Cấu hình đọc header từ reverse proxy. |
| `XForwardedFor/Proto/Host` | Nhận IP, giao thức và host gốc. |
| `ForwardLimit = Math.Clamp(..., 1, 5)` | Chỉ tin tối đa số hop đã cấu hình. |
| `TrustAll` branch | Chỉ khi chủ động bật, bỏ danh sách proxy tin cậy; Compose không bật. |
| `KnownNetworks.Get<string[]>()` | Đọc các CIDR được tin cậy. |
| `Split('/')`, `TryParse`, `int.TryParse` | Kiểm tra cú pháp từng CIDR; sai thì dừng startup. |
| `KnownNetworks.Add(IPNetwork(...))` | Thêm mạng proxy hợp lệ. |
| `builder.Build()` | Hoàn thành DI/host và tạo ứng dụng. |
| `UseResponseCompression()` | Nén response theo đăng ký ở trên. |
| `UseForwardedHeaders()` | Chuẩn hóa IP/scheme/host từ proxy đã tin. |
| `RemoteIpAddress` → `X-Forwarded-For` | Gửi tiếp IP đã kiểm tra cho Identity để rate limit đúng khách. |
| `if (!IsDevelopment())` → `UseHsts(); UseHttpsRedirection()` | Chỉ production ép HTTPS và gắn HSTS. |
| `UseMiddleware<SecurityHeadersMiddleware>()` | Thêm HTTP security headers. |
| `Stopwatch.StartNew(); await next(); Stop()` | Đo cả thời gian middleware phía sau xử lý request. |
| `StartsWithSegments("/health")` | Bỏ log chậm của health probe. |
| `ElapsedMilliseconds >= 1000` → `LogWarning` | Chỉ log request chậm với method, path, status, thời gian. |
| `if (!HttpMethods.IsOptions(...)) { await next(); return; }` | Request khác OPTIONS đi tiếp; chỉ preflight được xử lý ở đây. |
| `Origin` rỗng → `next()` | OPTIONS không phải CORS preflight đi tiếp. |
| `allowedOrigins.Any(...OrdinalIgnoreCase)` | So origin với cấu hình cho phép. |
| Origin sai → `Status403Forbidden` | Từ chối preflight trước Ocelot. |
| `Access-Control-Request-Method/Headers` | Đọc phương thức và headers browser muốn gọi. |
| `Access-Control-Allow-Origin`, `Vary: Origin` | Trả origin hợp lệ và tránh cache nhầm origin. |
| `Allow-Credentials` nếu bật | Cho browser gửi credential từ origin được phép. |
| `Allow-Headers/Methods` | Trả các giá trị preflight cần được phép. |
| `Max-Age = 86400`, `Status204NoContent` | Cache preflight một ngày, không có body. |
| `UseWebSockets(KeepAliveInterval = 30s)` | Bật nâng cấp WebSocket và nhịp keepalive. |
| `UseRouting()` | Chọn endpoint của Gateway trước CORS. |
| `IsDevelopment()` → `UseSwagger(); UseSwaggerUI()` | Chỉ mở Swagger ở dev. |
| `UseCors("CorsPolicy")` | Áp CORS trước khi request đến Ocelot. |
| `GET /health` → `Results.Ok(...)` | Trả status/service/environment từ chính Gateway. |
| `GatewayPathPolicy.IsInternalConfigPath(...)` → `404` | Ngăn client truy cập ConfigCenter qua route Identity. |
| `await app.UseOcelot()` | Chuyển tiếp tất cả request còn lại theo bảng route. |
| `app.Run()` | Mở server và giữ tiến trình chạy. |

## Từng tuyến trong `ocelot.json`

| Client gọi Gateway | Gateway chuyển tới | Khi có service |
|---|---|---|
| `/identityservice/{everything}` | `identityservice:5000/{everything}` | Đã chạy; `/identityservice/api/auth/login` thành `/api/auth/login`. |
| `/cameraservice/{everything}` | `camera-service:5101/api/{everything}` | Phase 2A. |
| `/alertservice/{everything}` | `alert-service:5102/api/{everything}` | Phase 2C. |
| `/notificationservice/{everything}` | `notification-service:5103/api/{everything}` | Phase 2D. |
| `/systemservice/{everything}` | `system-service:5108/api/{everything}` | Phase 2D/5. |
| `/reportservice/{everything}` | `report-service:5104/api/{everything}` | Phase 3. |
| `/detect/sitting/{everything}` | `detection-sitting:8001/{everything}` | Phase 2B. |
| `/ws/alerts` | `ws://alert-service:5102/ws/alerts` | Phase 2C. |
| `/ws/cameras` | `ws://camera-service:5101/ws/cameras` | Phase 2A. |
| `/ws/notifications` | `ws://notification-service:5103/ws/notifications` | Phase 2D. |

`{everything}` giữ phần đuôi URL. Identity đã có `/api` nên không thêm `/api` lần nữa; các FastAPI nghiệp vụ dự kiến dùng `/api`. Ba tuyến `ws` là FastAPI WebSocket, không dùng SignalR `negotiate`.

## Kiểm chứng

Đã chạy `dotnet build ApiGateway/ApiGateway.Api/ApiGateway.Api.csproj`, `dotnet test ApiGateway/ApiGateway.sln` (**7/7 pass**), `docker compose -f docker-compose.dev.yml config --quiet` và `up -d --build apigateway`. Bảy container đều `healthy`. Kiểm tra qua cổng 8888:

| Phép thử | Kết quả |
|---|---|
| `GET /health` | 200; `status=OK`, `service=ApiGateway`. |
| `POST /identityservice/api/auth/login` | 200, có JWT; không in token ra log kiểm thử. |
| `GET /identityservice/config/latest` và `/identityservice/api/config/latest` | Cùng 404. |
| `OPTIONS` từ `http://localhost:3000` / origin khác | 204 với allow-origin / 403. |
| Security header `X-Content-Type-Options` | `nosniff`. |
| Port Compose | Gateway `127.0.0.1:8888`; Identity `5000/tcp` nội bộ. |

Các service Python chưa được xây ở Phase 1. Vì vậy cấu hình route của chúng đã được đọc và test cấu trúc, còn HTTP/WS qua các tuyến này cần kiểm tra tích hợp khi hoàn thành Phase 2/3. Build hiện còn cảnh báo NuGet `NU1903` ở dependency thừa kế `System.Security.Cryptography.Xml` 10.0.8; đây là vấn đề dependency cần xử lý trước production, không phải lỗi test Gateway.
