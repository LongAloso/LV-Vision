# Học code Phase 1 — API Gateway

## 1. Nói dễ hiểu

Gateway là quầy tiếp nhận ở cổng 8888: web gọi một địa chỉ, Gateway đọc phần đầu URL rồi đưa request tới đúng service. IdentityService cấp JWT nhưng chỉ Gateway công khai cổng cho web. Xem [biên bản triển khai](../phase-1-api-gateway.md) để đối chiếu kết quả đã chạy.

## 2. Nghiệp vụ

Web cần đăng nhập, gọi API camera/cảnh báo và nhận cập nhật trực tiếp. Phase 1 dựng quầy tiếp nhận và đường dây cho các service sắp làm. Việc Gateway có tuyến `/ws/alerts` **chưa có nghĩa** đã có cảnh báo live: `alert-service` chỉ xuất hiện ở Phase 2C.

## 3. Luồng request

Ví dụ đăng nhập:

```text
Browser POST :8888/identityservice/api/auth/login
  → Program.cs: CORS, forwarded headers, security headers
  → ocelot.json: bỏ tiền tố /identityservice
  → identityservice:5000/api/auth/login
  → JWT trả ngược về browser
```

Ví dụ cảnh báo sau Phase 2C: browser mở `ws://localhost:8888/ws/alerts`; Ocelot nối tới `ws://alert-service:5102/ws/alerts`. Không có bước SignalR `negotiate` trong FastAPI WebSocket.

## 4. File và đoạn code chính

Mở [`Program.cs`](../../ApiGateway/ApiGateway.Api/Program.cs) và đọc các khối đánh số theo thứ tự:

| Khối | Code cần nhìn | Tác dụng |
|---|---|---|
| 0, 0b | `ConfigureKestrel`, `AddConsole` | Giới hạn 2.000 HTTP/1.000 WS, timeout, log. |
| 1 | `ConfigCenterBootstrap.ApplyAsync` | Lấy cấu hình chung từ Identity trước khi dựng Ocelot. |
| 2 | `AddJsonFile("ocelot.json")`, `DownstreamRouteOverrides.Apply` | Nạp tuyến; dev reload; biến môi trường đổi host/port. |
| 3, 4 | `AddOcelot`, `AddResponseCompression`, `AddCors` | Đăng ký chuyển tiếp, Brotli/Gzip, origin được phép. |
| 4 | `ForwardedHeadersOptions` | Chỉ dùng IP do proxy tin cậy chuyển tới. |
| 5, 5a, 5b | `UseResponseCompression`, `UseForwardedHeaders`, `UseHsts`, `SecurityHeadersMiddleware` | Xử lý response, IP khách, HTTPS production, HTTP headers. |
| 6, 7 | `Stopwatch`, middleware `OPTIONS` | Chỉ log request ≥1.000 ms; trả CORS preflight trước Ocelot. |
| 8–12 | `UseWebSockets`, `UseRouting`, `UseCors`, `/health`, `GatewayPathPolicy`, `UseOcelot` | Cho WS, xử lý health, chặn cấu hình nội bộ, chuyển tiếp request. |

Mở [`ocelot.json`](../../ApiGateway/ApiGateway.Api/ocelot.json): `UpstreamPathTemplate` là URL web gọi; `DownstreamPathTemplate` là URL service nhận. `RouteName` dùng để ghi đè địa chỉ. Bảng đủ mười tuyến nằm trong [biên bản](../phase-1-api-gateway.md#từng-tuyến-trong-ocelotjson). Điểm dễ sai là Identity giữ nguyên `/api`: `/identityservice/api/auth/login` chuyển thành `/api/auth/login`; nếu downstream là `/api/{everything}`, nó sẽ thành `/api/api/auth/login`.

[`ConfigCenterBootstrap.cs`](../../ApiGateway/ApiGateway.Api/ConfigCenter/ConfigCenterBootstrap.cs) gọi thẳng `http://identityservice:5000/api/config/latest` với `X-ConfigCenter-Internal-Key`, thử lại khi cần và đọc snapshot trên volume nếu ConfigCenter tạm lỗi. [`GatewayPathPolicy.cs`](../../ApiGateway/ApiGateway.Api/Configuration/GatewayPathPolicy.cs) chặn cả tiền tố `/identityservice/config` trong roadmap lẫn endpoint thực `/identityservice/api/config`. Vì `OPTIONS` được xử lý sớm, phép thử chặn dùng `GET`.

[`DownstreamRouteOverrides.cs`](../../ApiGateway/ApiGateway.Api/Configuration/DownstreamRouteOverrides.cs) đọc `DownstreamServices:cameraservice:Host` và `:Port` (biến môi trường tương ứng dùng dấu `__`). [`appsettings.json`](../../ApiGateway/ApiGateway.Api/appsettings.json) đặt origin local, ConfigCenter URL và mạng proxy tin cậy; [`appsettings.Development.json`](../../ApiGateway/ApiGateway.Api/appsettings.Development.json) đặt log. [`SecurityHeadersMiddleware.cs`](../../ApiGateway/ApiGateway.Api/Middleware/SecurityHeadersMiddleware.cs) gắn security headers. [`docker-compose.dev.yml`](../../docker-compose.dev.yml) nối các container; chỉ Gateway publish cổng HTTP ứng dụng ra `127.0.0.1`.

## 5. Kiến thức liên quan

| Khái niệm | Hiểu như thế nào |
|---|---|
| Reverse proxy | Nhận request và gọi service khác thay client. |
| CORS preflight | Browser gửi `OPTIONS` xin phép trước request cross-origin. |
| Forwarded headers | Proxy chuyển IP/protocol/host gốc; chỉ tin proxy trong mạng cấu hình. |
| WebSocket upgrade | Chuyển HTTP sang kết nối hai chiều kéo dài; Kestrel có giới hạn riêng. |
| Snapshot ConfigCenter | Bản cấu hình gần nhất để Gateway khởi động khi nguồn cấu hình tạm lỗi. |
| Ocelot route | Quy tắc ghép đường client với địa chỉ service trong Docker. |

## 6. Cách tự kiểm tra

Chạy từ thư mục gốc repo:

```powershell
dotnet test ApiGateway/ApiGateway.sln --verbosity quiet
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build apigateway
docker compose -f docker-compose.dev.yml ps
```

Kỳ vọng 7 test pass; Gateway và Identity `healthy`. Trong `ps`, Gateway publish `127.0.0.1:8888`, Identity chỉ hiện `5000/tcp`.

```powershell
(Invoke-RestMethod http://localhost:8888/health).service
$body = @{ userNameOrEmail = 'admin'; password = 'Admin@123' } | ConvertTo-Json
$reply = Invoke-RestMethod -Uri http://localhost:8888/identityservice/api/auth/login -Method Post -ContentType 'application/json' -Body $body
[bool]($reply.accessToken -or $reply.token)
curl.exe -s -o NUL -w '%{http_code}' http://localhost:8888/identityservice/api/config/latest
```

Kỳ vọng `ApiGateway`, `True`, `404`. Mật khẩu trên là user seed Development; nếu đã đổi mật khẩu hoặc giữ volume cũ, dùng tài khoản dev hiện tại. Không in `$reply` vì chứa JWT. Kiểm tra CORS:

```powershell
curl.exe -i -X OPTIONS http://localhost:8888/identityservice/api/auth/login -H 'Origin: http://localhost:3000' -H 'Access-Control-Request-Method: POST'
curl.exe -i -X OPTIONS http://localhost:8888/identityservice/api/auth/login -H 'Origin: http://not-allowed.invalid' -H 'Access-Control-Request-Method: POST'
```

Kỳ vọng 204 với `Access-Control-Allow-Origin: http://localhost:3000`, rồi 403. Test route Identity và luật chặn có trong [`RoutingTests.cs`](../../ApiGateway/ApiGateway.Tests/RoutingTests.cs). Route FastAPI/WS còn chờ service Phase 2/3; không đánh dấu chúng đã chạy end to end.
