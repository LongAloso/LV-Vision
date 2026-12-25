# IdentityService

Dịch vụ xác thực và phân quyền của LV Vision, viết bằng ASP.NET Core 8.

- Đăng nhập bằng username hoặc email, JWT access token và refresh token.
- Quản lý người dùng, vai trò, quyền, phòng ban và trường tùy chỉnh.
- Phân quyền theo permission qua `[Authorize(Policy = "...")]`.
- Lưu dữ liệu bằng EF Core; môi trường dev dùng SQL Server.
- Giới hạn số lần đăng nhập theo IP, ghi audit qua outbox và RabbitMQ.

## Chạy

Cách khuyến nghị là chạy cả stack từ gốc repo, xem [README gốc](../README.md). Service chỉ mở cổng 5000 trong mạng Compose; client gọi qua Gateway tại `http://localhost:8888/identityservice/...`.

Chạy riêng để debug: chép `IdentityService.Api/appsettings.example.json` thành `appsettings.Development.json`, điền chuỗi kết nối và khóa của máy mình, rồi chạy:

```powershell
dotnet run --project IdentityService/IdentityService.Api
```

## Tài khoản dev mặc định

Ở môi trường Development, lần chạy đầu tạo tài khoản `admin` với mật khẩu `Admin@123`. Môi trường khác bắt buộc đặt `Seed__AdminPassword` và `Seed__ModPassword`, nếu thiếu thì service dừng với thông báo lỗi khi cần tạo tài khoản.

```http
POST /api/auth/login
Content-Type: application/json

{ "userNameOrEmail": "admin", "password": "Admin@123" }
```

## Phân quyền

JWT không chứa danh sách quyền. Khi xác thực request, service nạp quyền theo `authz_version` trong token và cache tối đa 10 phút. Các service khác kiểm tra quyền qua `GET /api/auth/me`.

Quyền của một người gồm quyền của các vai trò và quyền riêng (bảng `user_permissions`). Mỗi lần thêm, sửa, khóa, xóa hay buộc đăng xuất đều ghi một dòng vào bảng `account_changes`: ai làm, lúc nào, thêm và bỏ những gì, lý do. Mật khẩu chỉ ghi là đã đổi, không ghi nội dung. Ở môi trường dev, service tự tạo hai bảng này khi khởi động nếu cơ sở dữ liệu cũ chưa có.

## Migration và test

```powershell
dotnet ef database update --project IdentityService/IdentityService.Infrastructure --startup-project IdentityService/IdentityService.Api --context IdentityDbContext
```

```powershell
dotnet test IdentityService/IdentityService.Tests/IdentityService.Tests.csproj
```
