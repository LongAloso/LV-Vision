# Phase 2 — Module người ngồi ở lối đi

> Biên bản đang được cập nhật theo 2A → 2D. Đến 2026-10-11, **2A camera-service, 2B detection-sitting và 2C alert-service** đã triển khai và kiểm thử tích hợp. 2D web và các service đi kèm chưa hoàn thành.

## 2A — Camera-service

Camera-service Python cổng 5101 chạy sau Gateway và dùng PostgreSQL schema `camera`. Nó quản lý địa điểm, camera, kịch bản gắn `PERSON_SITTING` vào polygon; trả danh sách phân trang và phát trạng thái qua `/ws/cameras`. Từng file có mục đích và giới hạn trong [bài học 2A](learn/phase-2a-camera-service.md).

Đã chạy script tích hợp [`verify_phase2a.py`](../CameraService/tests/verify_phase2a.py): đăng nhập admin/Mod, kiểm 401/403, tạo địa điểm/camera/kịch bản, kiểm polygon sai, đọc danh sách, cập nhật FPS bằng internal key và nhận WebSocket qua Gateway. Dữ liệu thử được xóa khi xong. Container `camera-service` healthy.

Điểm cần lưu ý: Identity JWT không chứa permission claim. Camera-service kiểm JWT rồi gọi Identity `/api/auth/me` để lấy quyền hiện hành. RTSP URL không có trong response đọc; endpoint runtime cho worker đòi `X-Internal-Key`. API đặt lại ảnh tham chiếu mới xóa URL cũ; worker chụp ảnh thuộc 2B.

## 2B — Detector ngồi lối đi

Đã tạo microservice Python riêng với YOLO11 pose, kiểm polygon, ảnh JPEG, Redis Stream, worker RTSP và clip worker. Build Docker và hai script tích hợp đã đạt: ảnh nhìn ngang qua `/detect` phát hiện `PERSON_SITTING`; luồng RTSP test 5 fps tạo event, cập nhật FPS qua camera-service và cắt/tải MP4. Chi tiết file, cách chạy và số đo có trong [bài học 2B](learn/phase-2b-detection-sitting.md). Ảnh ngồi nhìn chính diện đang cho sai âm; cần dữ liệu gắn nhãn tại site để đánh giá độ chính xác. Giấy phép AGPL của thư viện Ultralytics cần được xem xét trước triển khai thương mại mã đóng.

## 2C — Alert-service

Đã tạo FastAPI :5102, schema PostgreSQL `alert`, consumer Redis `analytics:events`, danh mục hành vi có version, API lọc/chi tiết/xử lý cảnh báo và WebSocket `/ws/alerts`. Consumer gửi yêu cầu cắt clip cho detector và gửi `lv.alert.created` cho notification-service của 2D. Kiểm thử qua Gateway đã xác nhận luồng detector → sự kiện → cảnh báo → WS, thao tác xử lý và trạng thái clip. Xem [bài học 2C](learn/phase-2c-alert-service.md) để hiểu từng file và tự chạy kiểm thử.

Lưu ý: sửa tham số trong danh mục hiện chỉ tạo version và lịch sử, chưa tự đổi heuristic YOLO. Sự kiện từ version cũ vẫn được nhận khi mã hành vi còn một version bật, để việc tạo version mới không làm ngừng cảnh báo từ camera chưa cập nhật kịch bản. Cần đồng bộ cấu hình detector và đánh giá tại site trước nghiệm thu độ chính xác. Clip thử từ ảnh một lần không có buffer RTSP nên trả `UNAVAILABLE`; clip MP4 thực đã được kiểm trong 2B.

## 2D — Web và kiểm thử toàn luồng

Đã triển khai web Vue, notification-service và system-service. Web nay tách Giám sát camera, Camera và Kịch bản & Camera AI. Camera mới không tự gán kịch bản; người quản lý tích hành vi theo camera và vẽ nhiều vùng bằng các điểm tùy ý trên khung hình camera, có thể kéo đỉnh để chỉnh. Lưới giám sát hiển thị pose và vùng khi kịch bản `PERSON_SITTING` đang bật; form vẽ dùng ảnh sạch từ cùng camera. Chỉ `PERSON_SITTING` có detector hoạt động ở Phase 2, nên các hành vi còn lại hiển thị chưa có detector và chưa bật được. Màn Camera có sửa từng trường mà không cần nhập lại RTSP và có xóa camera sau khi dừng worker. Script tích hợp `NotificationService/tests/verify_phase2d.py` đã đạt trên RTSP mẫu: preview JPEG, cảnh báo WebSocket, clip MP4, thông báo WebSocket/hộp thư theo từng người, dữ liệu sức khỏe hệ thống và HTTP web; lần đo gần nhất đạt 0,08 giây từ sự kiện đến cảnh báo. Bài RTSP 2B đã kiểm ảnh sạch và ảnh chú thích qua Gateway. `npm.cmd --prefix web run build` cũng đạt. Xem [bài học 2D](learn/phase-2d-web-integration.md) để hiểu file và tự kiểm tra.

Còn cần chụp và đối chiếu đủ bốn màn với ảnh mẫu roadmap; môi trường Computer Use hiện không cung cấp trình duyệt, nên chưa đánh dấu Phase 2D hoàn tất. Bài tích hợp vừa chạy lại với nguồn RTSP mẫu đạt, độ trễ sự kiện đến cảnh báo 0,40 giây. Dashboard hiển thị mục tiêu lưu 30 ngày, nhưng tác vụ xóa tự động chưa có (`cleanupEnabled=false`). Camera EZVIZ thật cần kiểm tra RTSP và độ chính xác AI tại vị trí lắp đặt; xem [hướng dẫn EZVIZ](learn/connect-ezviz-rtsp.md).
