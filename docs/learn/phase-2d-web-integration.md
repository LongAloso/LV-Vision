# Học code Phase 2D — Web và kết nối toàn luồng

## 1. Nói cho người thường hiểu

Trang web là bàn trực ban. **Giám sát camera** chỉ xem ảnh mới nhất, FPS, cảnh báo và bật/dừng luồng. **Camera** là sổ thiết bị để thêm, sửa, xóa RTSP. **Kịch bản & Camera AI** là nơi chọn hành vi cho từng camera và vẽ vùng giám sát. Thêm camera chỉ tạo thiết bị, không tự chọn hành vi “ngồi ở lối đi”.

## 2. Nghiệp vụ

- Người có `Camera.Manage` được thêm/sửa/xóa camera, chọn hành vi, vẽ nhiều vùng và bật/tắt kịch bản. Người chỉ có `Camera.Read` xem cấu hình và luồng.
- Xóa camera đang chạy sẽ dừng worker trước. Các vùng/kịch bản của camera bị xóa cùng thiết bị; cảnh báo lịch sử vẫn giữ tên camera tại thời điểm phát hiện.
- Danh mục hành vi mô tả **cần giám sát gì**. Detector mới quyết định **máy có phát hiện được hay không**. Giai đoạn này chỉ `PERSON_SITTING` có detector và worker RTSP. Mục hành vi khác hiện “Chưa có detector”, không thể tích chọn để tránh tạo giám sát giả.
- Một camera có thể chứa nhiều kịch bản/vùng. Khi thêm detector khác ở giai đoạn sau, phải bổ sung worker, event pipeline và đăng ký năng lực rồi mới cho chọn hành vi tương ứng. Giám sát camera hiển thị pose và vùng của kịch bản ngồi đang bật; không có kịch bản thì chỉ xem ảnh gốc.

## 3. Luồng

```text
Camera RTSP → worker detection-sitting → analytics:events → alert-service → PostgreSQL
                                         ↘ ảnh/clip       ↘ /ws/alerts
alert-service → notifications:events → notification-service → /ws/notifications
web → Gateway :8888 → camera/alert/notification/system/detector API
```

Thêm thiết bị: `POST /cameraservice/cameras` → chuyển sang màn kịch bản của camera đó → chọn hành vi có detector → bật camera và chụp một khung hình sạch → nhấp ít nhất ba đỉnh tùy ý hoặc kéo đỉnh để chỉnh → `POST /cameraservice/scenarios`. Ảnh được giữ cố định trong lúc vẽ; mỗi đỉnh lưu tọa độ theo độ phân giải ảnh gốc. Có thể chụp lại khung hình hoặc tải ảnh từ chính camera nếu RTSP chưa sẵn sàng. Tích/bỏ tích cập nhật `enabled`; worker đang chạy được khởi động lại để đọc cấu hình mới. `PATCH /cameraservice/cameras/{id}` sửa thông tin mà không cần gửi lại RTSP cũ. Luồng có thể chạy để lấy preview trước khi có kịch bản, nhưng sẽ không chạy suy luận AI lúc đó.

## 4. File sẽ code và mục đích

| File | Tác dụng |
|---|---|
| `web/src/router/index.ts`, `web/src/layout/AppLayout.vue` | Tách ba tuyến màn hình và menu: giám sát, quản lý thiết bị, kịch bản. |
| `web/src/modules/cameras/pages/CameraMonitor.vue` | Lưới ảnh mới nhất, FPS, cảnh báo trực tiếp, nút bắt đầu/dừng và nhãn trạng thái pose. |
| `web/src/modules/cameras/pages/CameraManagement.vue` | Form thêm/sửa, nút xóa có xác nhận, dừng worker trước khi xóa. |
| `web/src/modules/cameras/pages/ScenarioManager.vue` | Chọn hành vi theo camera, bật/tắt nhiều vùng; lấy khung hình sạch, nhấp/thả các điểm tùy ý và kéo đỉnh để chỉnh đa giác. |
| `DetectionSittingService/app/snapshot.py`, `app/stream_reader.py`, `app/routers/streams.py` | Tạo preview pose/vùng cho giám sát; giữ ảnh gốc riêng cho clip và form vẽ vùng. |
| `web/src/core/api/http.ts`, `core/auth/session.ts` | Gắn JWT vào API; tải preview như blob vì ảnh cần xác thực. |
| `CameraService/app/routers/cameras.py` | Lưu thiết bị, `PATCH` từng trường, không trả URL RTSP có thể chứa mật khẩu. |
| `CameraService/app/routers/scenarios.py` | Lưu vùng theo camera và chỉ nhận hành vi có detector thực sự. |
| `DetectionSittingService/app/stream_reader.py` | Cho phép preview không có kịch bản; chỉ xử lý các vùng `PERSON_SITTING`. |
| `NotificationService/app/store.py`, `main.py`, `live.py` | Hộp thư, trạng thái đọc riêng mỗi tài khoản và WebSocket. |
| `SystemService/app/main.py` | Gom chỉ số vận hành cho màn sức khỏe. |
| `CameraService/tests/verify_phase2a.py` | Kiểm tra camera không có kịch bản mặc định, nhiều vùng, cập nhật và xóa dây chuyền. |
| `NotificationService/tests/verify_phase2d.py` | Kiểm tra RTSP mẫu tới cảnh báo, clip, notification và web. |

## 5. Kiến thức liên quan

- **Polygon** là danh sách tọa độ đỉnh `[x,y]` theo kích thước ảnh gốc. Người dùng chọn số điểm tùy ý (ít nhất ba), kéo từng điểm để sửa. Ảnh tải lên chỉ ở trình duyệt, không gửi lên server. Ảnh phải lấy từ đúng camera, cùng độ phân giải với luồng hiện dùng để tránh lệch vùng.
- **Hai kiểu preview**: `/detect/sitting/streams/{id}/preview` là ảnh giám sát có pose và vùng khi bật detector; thêm `?overlay=false` lấy ảnh sạch để vẽ. Không có người được model nhận ra thì không có xương để vẽ.
- **`enabled`** cho phép giữ vùng đã vẽ khi tắt hành vi. Tích lại không cần vẽ lại. Mỗi vùng là một bản ghi kịch bản.
- Detector `PERSON_SITTING` hiện xử lý `zoneMode=ANY`; form không cho chọn `ALL` vì pipeline chưa thực hiện chế độ đó.
- **WebSocket** đẩy thay đổi. Khi mất kết nối, giao diện vẫn có thể tải lại API để khôi phục trạng thái.
- URL RTSP được mã hóa trong PostgreSQL. Chỉ worker có khóa nội bộ đọc được URL gốc. Xem [hướng dẫn EZVIZ](connect-ezviz-rtsp.md).
- Preview hiện là JPEG cập nhật định kỳ, không phải video tốc độ gốc. Ảnh và clip quá 30 ngày chỉ bị xóa khi đặt `EVIDENCE_CLEANUP=delete`; mặc định chỉ đếm.

## 6. Cách kiểm tra

```powershell
docker compose -f docker-compose.dev.yml up -d --build
npm.cmd --prefix web run build
python CameraService/tests/verify_phase2a.py
python DetectionSittingService/tests/verify_phase2b_rtsp.py  # cần publisher RTSP mẫu
python NotificationService/tests/verify_phase2d.py
```

Trên web: tạo camera và xác nhận chưa có kịch bản; vào Kịch bản & Camera AI, thử chọn mục chưa có detector (phải bị khóa), chọn `PERSON_SITTING`, bấm **Bật camera và lấy khung hình**, nhấp ít nhất ba điểm và kéo một đỉnh rồi lưu; thêm vùng thứ hai. Kiểm tra lưới giám sát có đường vùng và xương trên người mẫu, còn camera chưa gán kịch bản ghi “ẢNH GỐC”. Tắt/bật checkbox và kiểm tra cả hai vùng; trở lại Camera, sửa tên không nhập lại RTSP; xóa camera và xác nhận không còn vùng. Bài 2D cần publisher RTSP mẫu `rtsp://lv-rtsp-test:8554/seated` trong Docker network `lv-vision-dev`.

Lần kiểm thử tích hợp gần nhất ngày 2026-10-11 đạt 0,08 giây từ sự kiện RTSP mẫu đến cảnh báo. Bài camera CRUD, nhiều vùng, không tạo kịch bản mặc định và xóa dây chuyền cũng đạt. Sau khi thêm pose preview và chỉnh màn vẽ điểm, build Vue/TypeScript và bài RTSP kiểm ảnh sạch/ảnh chú thích đều đạt; RTSP đo 4,8 fps sau khởi động. Computer Use dừng khi không xác định được URL trình duyệt đủ tin cậy, nên chưa thao tác và chụp ảnh đối chiếu UI trong lượt này. Kiểm thử trên camera thật cũng còn chờ; checklist Phase 2D vẫn mở.
# Bật và tắt kịch bản camera

Tại **Kịch bản & Camera AI**, nút trạng thái ở cột **Giám sát** bật hoặc tắt toàn bộ vùng của một hành vi trên camera đang chọn. Trong lúc lưu, nút hiện `Đang lưu…`; hệ thống cập nhật từng vùng, khởi động lại worker nếu luồng đang chạy, rồi đọc lại trạng thái từ API. Các nhãn `(bật)` hoặc `(tắt)` cạnh từng vùng là trạng thái đã lưu trong CameraService.

Nếu hành vi đã bị tắt trong **Danh mục hành vi**, nút hiện `Bật lại`. Người có cả quyền `Camera.Manage` và `Behavior.Manage` có thể dùng nút này để tạo phiên bản active mới trong danh mục, bật lại các vùng hiện có và nạp lại worker trong một thao tác. Người thiếu quyền quản lý danh mục sẽ thấy nút bị khóa và cần quản trị viên kích hoạt hành vi trước.

