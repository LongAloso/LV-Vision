# Kết nối EZVIZ C6N, TY1, TY2 với LV-Vision

## 1. Điều kiện

- Camera đã được thêm vào ứng dụng EZVIZ và đang trực tuyến.
- Camera và máy chạy Docker LV-Vision cùng mạng nội bộ; container cũng phải truy cập được IP camera. Không dùng IP của điện thoại hay địa chỉ cloud.
- Biết IP nội bộ của camera từ trang quản trị router (danh sách DHCP/thiết bị). Nên đặt DHCP reservation để IP không đổi.
- Chỉ dùng tài khoản `admin` cục bộ và mã xác minh của *thiết bị*. Đây không phải tài khoản/mật khẩu đăng nhập ứng dụng EZVIZ.

EZVIZ công bố địa chỉ RTSP cho [C6N/TY1/TY2](https://support.ezviz.com/faq/article/How-to-set-up-C6N-TY1-TY2-as-a-webcam):

```text
rtsp://admin:<MA_XAC_MINH>@<IP_CAMERA>:554/ch1/main
```

Ví dụ cấu trúc với IP giả (không phải mật khẩu thật): `rtsp://admin:ABCDEF@192.168.1.50:554/ch1/main`.

Mã thường có 6 chữ cái in hoa trên tem camera, hoặc trong EZVIZ App → cài đặt thiết bị → Device Info/About; xem [hướng dẫn tìm mã](https://support.ezviz.com/en-au/faq/article/Where-to-find-the-EZVIZ-device-verification-code). Nếu từng đổi mật khẩu mã hóa/kết nối cục bộ, dùng mật khẩu hiện tại theo [hướng dẫn của EZVIZ](https://support.ezviz.com/faq/article/How-should-I-set-the-login-password-for-local-connectivity-features-supported). Không gửi mã này lên chat, issue, log hoặc commit.

## 2. Điền màn hình Thêm camera

1. Mở `http://localhost:3000`, đăng nhập quản trị, chọn **Giám sát camera → Thêm camera**.
2. `Tên camera`: đặt tên dễ nhận biết. `RTSP URL`: điền mẫu trên với IP và mã thật của camera. `Địa điểm`: chọn nếu đã khai báo; có thể để Chưa gán.
3. `FPS mục tiêu`: bắt đầu với **5**. `Mã vùng`: ví dụ `walkway`.
4. `Polygon lối đi`: mảng JSON gồm các điểm `[x,y]` trên ảnh gốc, theo chiều kim đồng hồ hoặc ngược chiều. Mẫu `[[0,0],[720,0],[720,480],[0,480]]` chỉ phủ ảnh 720×480; phải sửa theo độ phân giải thực và khu vực lối đi. Vùng phủ toàn ảnh dễ sinh cảnh báo sai.
5. Bấm **Lưu camera**. Trên thẻ camera mới bấm **Bắt đầu**; chờ vài giây để có khung hình và trạng thái `LIVE`. Mục tiêu 5 FPS là tốc độ phân tích, không phải tốc độ video gốc.

Nếu đã lưu URL với IP sai, trên thẻ camera bấm **Sửa RTSP**, nhập lại toàn bộ URL rồi bấm **Lưu và kết nối lại**. URL cũ không hiện lại để tránh lộ mã xác minh. Worker sẽ dừng và mở lại bằng URL mới.

## 3. Nếu chưa thấy hình

- Kiểm tra camera, máy chạy Docker và IP nằm cùng LAN; không bật mạng khách/cách ly thiết bị. Trên máy chủ, chạy `Test-NetConnection <IP_CAMERA> -Port 554` (PowerShell). Thành công ở máy chủ chưa bảo đảm Docker truy cập được; nếu vẫn lỗi, kiểm tra mạng Docker/firewall.
- Xác minh lại IP, mã xác minh hoặc mật khẩu cục bộ đã đổi, và đường dẫn `/ch1/main`.
- Kiểm tra luồng trong VLC: **Media → Open Network Stream**, dán URL. Dùng thao tác trực tiếp, tránh đưa URL chứa mã vào lịch sử lệnh shell.
- Nếu VLC không mở được và cổng 554 đóng, xem cài đặt RTSP/LAN Live View và khả năng hỗ trợ RTSP của đúng model/firmware. Không phải mọi dòng EZVIZ đều hỗ trợ RTSP; ví dụ [smart video doorphone không hỗ trợ](https://support.ezviz.com/en-au/faq/article/Does-the-smart-video-doorphone-support-RTSP-or-ONVIF).
- Nếu có hình nhưng không có cảnh báo, cần người ở trong polygon và model phát hiện phù hợp. Trạng thái camera `LIVE` chỉ xác nhận luồng đã đọc, chưa xác nhận độ chính xác AI.
- Nếu trang báo `OFFLINE` sau khi bấm **Bắt đầu**, kiểm tra log `docker logs --tail 30 lv-detection-sitting-dev`. `Connection refused` tới `IP:554` nghĩa là địa chỉ đó không nhận RTSP tại cổng 554; sửa IP sau khi xác định thiết bị bằng LAN Live View hoặc router. API có thể nhận lệnh khởi động worker trong khi kết nối RTSP vẫn thất bại, nên `started` chưa có nghĩa là đã nhận hình.
- LAN Live View có thể hiển thị `IP:8000`. Đó là cổng dịch vụ LAN/SDK, không phải cổng RTSP 554; không thay `:554` thành `:8000` trong URL. Nếu đã xác nhận đúng IP mà cổng 554 vẫn từ chối kết nối, kiểm tra video LAN trong EZVIZ App, khởi động lại camera bằng cách ngắt/cấp nguồn, rồi kiểm tra lại cổng 554. Không factory reset chỉ để thử RTSP. Nếu vẫn đóng, cần kiểm tra firmware/cài đặt local service với EZVIZ; LV-Vision hiện chỉ nhận RTSP.

## 4. Cách code xử lý URL

Form web gửi URL đến `camera-service` qua Gateway. `camera-service` mã hóa URL trước khi ghi PostgreSQL (`camera.cameras.rtsp_url`); API camera thông thường không trả URL. Chỉ endpoint runtime nội bộ trả URL đã giải mã cho worker đọc RTSP. `CAMERA_RTSP_KEY` được tạo ngẫu nhiên trong `.env` của máy dev; phải giữ khóa ổn định và sao lưu an toàn, vì mất hoặc đổi khóa sẽ không giải mã được các URL đã lưu. Khóa ví dụ trong `.env.example` chỉ dành cho dev, không dùng cho triển khai thật.

Ảnh/clip và tên camera vẫn có thể chứa dữ liệu nhạy cảm; chỉ cấp quyền truy cập cho người được phép.

## 5. Kiểm chứng tại máy dev (2026-10-11)

Với CS-C6N 1080P thực tế, LAN Live View nhìn thấy camera ở cổng `8000` nhưng lúc đầu kết nối `554` bị từ chối. Sau khi bật RTSP trong cấu hình camera, kiểm tra TCP `554` từ Windows và container đều thành công. Worker đọc được frame, preview JPEG trả HTTP 200 và FPS camera tăng từ 0 lên trên 0. Hai bản ghi cùng trỏ tới một camera vật lý sẽ tạo hai luồng/cảnh báo và chiếm hai slot worker; chỉ giữ một luồng hoạt động.
# Độ mượt của màn hình xem camera

`FPS mục tiêu` là số khung hình mỗi giây detector lấy từ RTSP để phân tích. Màn hình giám sát dùng ảnh JPEG cập nhật liên tục và bám theo giới hạn 10 FPS của worker trong Phase 2. Vì vậy:

- Đặt camera ở 10 FPS giúp detector có thêm dữ liệu chuyển động.
- Preview trên web hiển thị tối đa 10 FPS khi mạng, trình duyệt và worker đáp ứng kịp.
- Tăng `FPS mục tiêu` cao hơn không tự biến preview JPEG thành video 15–25 FPS. Muốn đạt mức đó cần chuyển transport sang MJPEG, HLS hoặc WebRTC.
- Trình duyệt dừng tải preview khi tab bị ẩn và không tạo request mới khi request trước chưa hoàn tất.

