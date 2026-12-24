# SystemService

FastAPI tổng hợp tình trạng các service, Redis và kho minh chứng cho màn hình hệ thống.

- Compose/DNS: `system-service:5108`; API `/api/system/health`, healthcheck `/health`.
- Mã chính: `app/main.py`, `app/outside.py` (báo ra ngoài); không có database riêng.
- Đọc trạng thái qua HTTP nội bộ, Redis và Docker volume minh chứng; không sửa dữ liệu của service khác.
- Cấu hình: `REDIS_URL`, `EVIDENCE_DIR`, `INTERNAL_API_KEY`, `IDENTITY_URL`, JWT; xem `../docker-compose.dev.yml`.

## Báo khi máy này tắt

Tắt sẵn. Máy tắt thì không tự báo được, nên cứ 2 phút dịch vụ này gọi tới Healthchecks.io. Nơi đó gửi email khi 10 phút không thấy gì, hoặc khi được báo là giám sát hỏng quá 5 phút, kèm tên phần hỏng. Chỉ báo "tốt" khi nhận diện, camera, cảnh báo, thông báo và Redis đều trả lời, và Zalo không từ chối bot. Mất camera không tính, vì đã có tin Zalo.

1. Tạo một mục theo dõi ở Healthchecks.io: Period 2 phút, Grace 8 phút.
2. Điền địa chỉ báo vào dòng `OUTSIDE_PING_URL=` trong `.env`. Ai có địa chỉ này thì giả được tín hiệu "máy vẫn chạy".
3. Nạp lại từ gốc repo. Máy nào có `docker-compose.local.yml` thì thêm `-f docker-compose.local.yml` ngay sau file dev:

```powershell
docker compose -f docker-compose.dev.yml up -d --no-deps --wait system-service
```

Trạng thái hiện ở trang **Tình trạng hệ thống**. Khi đã báo hỏng mà máy tắt luôn thì có thể không có email thứ hai, nên thấy email hỏng phải xử lý ngay. Kiểm tra: `tests/test_outside.py`; trọn luồng `python scripts/test_stack.py verify outside`, dùng máy chủ giả.

## Xem trạng thái

Từ gốc repo, chạy `docker compose -f docker-compose.dev.yml ps` và gọi `/systemservice/system/health` qua Gateway với JWT hợp lệ. Xem [kiến trúc](../docs/ARCHITECTURE.md).
