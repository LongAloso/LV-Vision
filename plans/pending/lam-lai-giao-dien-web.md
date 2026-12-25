# Kế hoạch làm lại giao diện web

- **Trạng thái:** đã làm xong 6 phần, chưa commit
- **Ngày lập:** 2026-12-23
- **Phạm vi:** chỉ thư mục `web/`. Không đổi hợp đồng API, không đổi backend.
- **Tham khảo:** [ROADMAP mục 2](../../docs/ROADMAP.md), [API-CONTRACT](../../docs/API-CONTRACT.md), bộ nhận diện `docs/brand/`

## Người dùng và mục tiêu

Người trực camera cần trả lời ba câu hỏi trong vài giây:

1. Camera có đang thật sự giám sát không?
2. Vừa có chuyện gì?
3. Tôi cần làm gì tiếp?

Người cài đặt thì cần thêm được camera và vẽ được vùng mà không phải biết RTSP là gì.

## Hiện trạng từng màn hình

| Màn hình | Đường dẫn | Đang vướng |
|---|---|---|
| Đăng nhập | `/login` | Lỗi hiện bằng câu kỹ thuật tiếng Anh khi máy chủ không phản hồi |
| Khung chung | mọi trang | 12 trên 22 mục menu chưa dùng được, làm loãng 9 mục thật. Không nơi nào cho biết có camera đang dừng. Điện thoại phải mở menu mới chuyển trang được |
| Giám sát camera | `/cameras` | Một camera chỉ chiếm một ô nhỏ. Camera sai mật khẩu hiện "Đang kết nối" mãi. Tên hành vi ở cột cảnh báo không hiện chữ. Bảng p50/p95 chiếm chỗ của việc chính |
| Cảnh báo | `/alerts` | Tám ô lọc chiếm nửa màn hình. Panel chi tiết che mất danh sách. Trạng thái hiện mã `NEW`, số đo hiện tên biến `hipKneeAngleDeg` |
| Khắc phục | `/remediations` | Bảng 7 cột, vỡ trên điện thoại. Trang trống không chỉ cách tạo |
| Tổng quan an toàn | `/safety-overview` | **Hỏng, trang trắng**: `nginx.conf` thiếu `/reportservice` |
| Báo cáo thống kê | `/statistics` | **Hỏng, trang trắng**, cùng lý do. Phải gõ tay mã hành vi |
| Kịch bản và vẽ vùng | `/scenarios` | Vẽ trong hộp thoại phải cuộn. Không thấy các vùng khác nên dễ vẽ chồng. Nhiều chữ kỹ thuật (`zoneMode`, `detector`) |
| Danh mục hành vi | `/behaviors` | Bảng 10 cột. Tham số phải gõ JSON |
| Camera | `/camera-management` | Phải tự viết địa chỉ RTSP. Lưu xong không biết camera có vào được không |
| Tình trạng hệ thống | `/system` | Tên dịch vụ và hàng đợi là tên kỹ thuật, không nói hỏng thì ảnh hưởng gì |

## Hướng thiết kế

- **Màu:** theo ảnh mẫu Q ONE CRM PM. Mặc định nền tối xanh đen (`#11161F`, `#1A2230`), xanh Q One `#10C572` cho nút chính và mục đang chọn, hàng tiêu đề bảng `#173F35`. Đỏ, vàng, xanh dương chỉ dùng cho mức độ cảnh báo. Vẫn đổi được sang giao diện sáng.
- **Chữ:** Lato (gói `lato-font`) giống ảnh mẫu, cỡ gọn, đủ dấu tiếng Việt, đóng gói sẵn trong web nên chạy được khi không có Internet.
- **Điểm nhận ra:** bốn góc khung ngắm lấy từ logo, dùng cho khung camera. Khung màu xanh là đang giám sát, mất khung là không giám sát.
- **Bố cục:** thanh trên chạy hết chiều ngang, menu trái theo nhóm gập được và có ô tìm, hàng thẻ chuyển trang trên nội dung; điện thoại có thanh chuyển trang ở cạnh dưới.
- **Chữ trên màn hình:** nói theo việc người dùng làm. Số kỹ thuật (FPS, p50, mã hành vi) nằm trong phần "Thông số kỹ thuật" bấm mới mở.
- **Trạng thái:** mọi trang có đủ đang tải, trống, lỗi kèm nút thử lại.

## Thứ tự làm

| # | Phần | Gồm | Kiểm tra |
|---|---|---|---|
| 1 | Khung chung và màn hình mẫu | Màu, chữ, thành phần dùng chung, menu, đăng nhập, Giám sát camera | Build qua. Người dùng xem và chốt hướng |
| 2 | Camera và vùng | Thêm camera theo từng bước (chọn hãng, tự ghép địa chỉ, thử kết nối), vẽ vùng ngay trên trang, báo vùng trùng | Test phép tính vùng trùng và ghép địa chỉ. Tạo, sửa, xóa vùng thử trên camera thử rồi dọn |
| 3 | Cảnh báo và khắc phục | Danh sách cạnh chi tiết, ảnh, clip, `dwellSec`, `repeat`, giao việc, đóng, ghi khắc phục | Mở cảnh báo thật, xem ảnh và clip |
| 4 | Báo cáo | Hai trang báo cáo, biểu đồ, xuất Excel, sửa `nginx.conf` | Số trên trang khớp API |
| 5 | Hành vi và hệ thống | Danh mục, lịch sử, tham số dạng ô nhập, tình trạng hệ thống | Mở, sửa thử, không lưu lên dữ liệu thật |
| 6 | Kiểm tra cuối | Cỡ 1440, 768, 375 px, sáng và tối, bàn phím; build lại container web | Danh sách đã thử và chưa thử |

## Quyết định đã chọn

| Quyết định | Lý do |
|---|---|
| Không dùng PrimeVue để dựng màn hình, giữ PrimeIcons | Hiện không trang nào dùng thành phần PrimeVue. Dựng bằng HTML chuẩn cho nhẹ và đúng bộ nhận diện |
| Ba trạng thái camera khi chưa có hình: đang dừng, đang kết nối, không kết nối được | API chỉ trả `running` và `connected`. Quá 15 giây chưa có hình thì web coi là không kết nối được và gợi ý cách kiểm tra |
| Công tắc "Hình mượt" đổi tốc độ lấy ảnh (10 lần/giây hoặc 1 lần/giây) | Trước đây công tắc này chỉ đổi hiệu ứng khi rê chuột |
| Người dùng chốt ngày 2026-12-23: làm mọi trang theo màn hình mẫu | Đã xem mẫu trang Giám sát camera |
| Người dùng chốt: 12 mục chưa có chức năng gom vào nhóm "Sắp có" thu gọn | Menu chỉ còn việc làm được |
| Người dùng chốt: thêm trang Địa điểm (`/places`) | API đã có sẵn, trước đây web không có chỗ quản lý |
| Người dùng chốt: giữ tên LV-Vision, dùng logo và màu Q One | |
| Người dùng đổi ngày 2026-12-25: tên hiển thị là "LV Vision", thêm chuyển động mượt | Tên thư mục và mã `lv-vision-*` giữ nguyên. Chuyển động ngắn, đặt ở `web/src/styles/motion.css`, tự tắt khi máy đặt chế độ giảm chuyển động |
| Camera có hình nhưng chưa có vùng hiện "Có hình, chưa có vùng" | Ghi "Đang giám sát" sẽ làm người trực tưởng đã được bảo vệ |
| Gỡ `primevue` và `@primeuix/themes` khỏi `package.json` | Không còn trang nào dùng |
| Người dùng chốt ngày 2026-12-23: nền tối và kiểu giao diện như Q ONE CRM PM | Người dùng gửi ảnh mẫu. Không thêm nút EN/VI, trợ giúp, chat vì chưa có chức năng phía sau |
| Test bằng `node --test` có sẵn trong Node 24 | Không thêm thư viện |

## Cần backend (ghi lại, không làm ở đây)

- `GET /detect/pose/streams` nên trả lý do lỗi gần nhất (sai mật khẩu, không tới được máy, sai đường dẫn). Hiện web chỉ đoán được theo thời gian chờ.
- Dịch vụ nhận diện khởi động lại nên tự chạy lại các camera đang bật.
- Hai vùng chồng nhau nên gộp thành một cảnh báo theo `trackId`.
- API báo cáo tính ngày theo UTC, nên cảnh báo từ 0 giờ đến 7 giờ sáng ở Việt Nam rơi vào ngày hôm trước. **Đã sửa ngày 2026-12-23**, giờ tính theo giờ Việt Nam.

## Không làm

- Các mục chưa có dịch vụ phía sau: FaceID, Pattern, PLC, quy trình, người dùng, vai trò, nhật ký.
- Xóa hay sửa camera, vùng `zone-2` và cảnh báo thật của người dùng.

## Tiến độ

| Phần | Trạng thái |
|---|---|
| 1. Khung chung và màn hình mẫu | Xong |
| 2. Camera, địa điểm và vùng | Xong. Đã thử thêm, sửa, xóa trên camera giả |
| 3. Cảnh báo và khắc phục | Xong. Đã thử giao việc, đóng, báo nhầm trên cảnh báo giả |
| 4. Báo cáo | Xong. Số trên trang khớp API |
| 5. Hành vi và hệ thống | Xong |
| 6. Kiểm tra cuối | Xong trên Chromium ở 1440, 768 và 390 px, sáng và tối |
| 7. Đổi sang nền tối kiểu Q ONE CRM PM | Xong. Đo tràn ngang và tương phản 10 trang: nền tối ở 1600, 1024, 800, 390 px; nền sáng ở 1600 px |

## Chưa thử

- Điện thoại thật và trình duyệt Safari, Firefox.
- Camera hãng khác EZVIZ: đường dẫn luồng điền sẵn theo tài liệu của hãng.
