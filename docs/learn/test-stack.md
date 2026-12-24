# Bộ thử riêng

## Nói dễ hiểu

Muốn thử thật mà không đụng camera, cảnh báo và tài khoản đang dùng thì cần một hệ thống thứ hai. Một lệnh bật nó lên, có dữ liệu, tài khoản và một camera giả của riêng nó. Thử xong, một lệnh tắt và xóa sạch.

## Cách dùng

Cần Docker còn trống khoảng 3 GB bộ nhớ; thiếu thì lệnh tự dừng, không bật.

```powershell
python scripts/test_stack.py up
```

```powershell
python scripts/test_stack.py verify
```

```powershell
python scripts/test_stack.py down
```

- `up` dùng các image đã build. Vừa sửa code thì build lại trước: `docker compose -f docker-compose.dev.yml build`.
- `verify` chạy các bài `verify_*.py` qua Gateway, khoảng 8 phút. Thêm một chữ để chỉ chạy bài có chữ đó trong tên, ví dụ `verify accounts`.
- Web của bộ thử: http://localhost:23000, tài khoản mẫu ghi trong [README của IdentityService](../../IdentityService/README.md).
- `up --gateway` cho video đi qua [cổng video](#cổng-video).

Bài RTSP trên bộ thử chỉ đòi 2 hình/giây thay vì 4,5, vì hai bộ nhận diện chia nhau một máy.

## Cổng video

Bình thường bộ nhận diện nối thẳng tới camera. Cổng video (MediaMTX) đứng giữa: nó giữ **một** kết nối tới mỗi camera rồi chia hình cho nơi cần, và bộ nhận diện không cần biết mật khẩu camera. Đây là bước chuẩn bị cho xem trực tiếp mượt và cắt clip từ bản ghi.

Cổng đang **tắt**. Cách bật nằm ở mục 8 của `.env.example`; để trống `VIDEO_GATEWAY_URL` là quay về như cũ. Nên bật cho một camera trước, bằng cách ghi mã camera vào `VIDEO_GATEWAY_CAMERAS`.

Đã thử với camera giả: tắt cổng thì sau 17 giây camera tự nối thẳng; bật lại thì khoảng 10 giây sau video quay về đi qua cổng. Cổng dùng khoảng 2% một nhân CPU và 17 MB bộ nhớ cho một camera.
