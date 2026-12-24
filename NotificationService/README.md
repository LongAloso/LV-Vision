# NotificationService

FastAPI tạo thông báo từ cảnh báo và đẩy cập nhật trực tiếp tới giao diện.

- Compose/DNS: `notification-service:5103`; API `/api/notifications`, WebSocket `/ws/notifications`.
- Mã chính: `app/main.py`, `app/store.py`, `app/live.py`.
- Gửi ra điện thoại: `app/delivery.py` (hàng chờ, gửi lại, gộp tin), `app/zalo.py` (gọi Zalo), `app/pairing.py` (mã ghép 6 số), `app/camera_watch.py` (mất camera).
- Dữ liệu sở hữu: bảng thông báo, người nhận, tin gửi đi và trạng thái camera đã báo trong Postgres; đọc luồng sự kiện Redis theo cấu hình Compose.
- Cấu hình: `DATABASE_URL`, `REDIS_URL`, `IDENTITY_URL`, JWT; xem `../docker-compose.dev.yml`.

## Gửi cảnh báo ra điện thoại

Tắt sẵn. Bật như sau:

1. Trong Zalo, tìm **Zalo Bot Manager**, chọn **Tạo bot**, đặt tên bắt đầu bằng "Bot".
2. Điền mã bí mật Zalo gửi cho bạn vào dòng `ZALO_BOT_TOKEN=` trong `.env`. Ai có mã này thì nhắn được thay bot.
3. Nạp lại dịch vụ từ gốc repo. `docker restart` không đọc lại `.env`, phải dùng `up`. Máy nào có `docker-compose.local.yml` thì thêm `-f docker-compose.local.yml` ngay sau file dev:

```powershell
docker compose -f docker-compose.dev.yml up -d --no-deps --wait notification-service
```

4. Trên web, mở **Cài đặt → Nhận tin trên điện thoại** và thêm người nhận.

Tin chữ đi trước, ảnh theo sau. Zalo hoặc mạng hỏng thì gửi lại trong 60 phút, ảnh 10 phút. Cùng camera và hành vi thì tối đa một tin mỗi 5 phút. Từ 95% hạn mức tháng (`ZALO_MONTHLY_LIMIT`, mặc định 3000) chỉ gửi chữ cho cảnh báo nghiêm trọng. Máy chủ mất điện hay mất mạng thì không có tin nào.

Kiểm tra: `tests/test_delivery.py`, `test_pairing.py`, `test_camera_watch.py` cần `LV_TEST_DATABASE_URL` trỏ tới cơ sở dữ liệu trống. Trọn luồng: `python scripts/test_stack.py verify phone`. Cả hai dùng Zalo giả (`tests/fake_zalo.py`), không bao giờ nhắn tới điện thoại thật.

## Kiểm tra chuông trên web

Từ gốc repo, chạy `python NotificationService/tests/verify_phase2d.py` khi stack healthy và có RTSP publisher mẫu. Xem [bài học Phase 2D](../docs/learn/phase-2d-web-integration.md).
