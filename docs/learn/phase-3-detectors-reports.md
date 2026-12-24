# Học code Phase 3 — Báo cáo và các detector tiếp theo

## 1. Nói cho người thường hiểu

Trang **Tổng quan an toàn** đếm cảnh báo thật đã lưu. Trang **Báo cáo thống kê** lọc và xuất các cảnh báo đó thành Excel. Đây là phần đầu của Phase 3. Ngã, nằm, đồ bảo hộ, hút thuốc và FaceID chưa được công bố là đang phát hiện khi chưa có model/dữ liệu để kiểm chứng.

## 2. Nghiệp vụ

- Chỉ người có `Alert.Read` hoặc `Alert.Manage` mới xem/tải báo cáo. `ReportService` kiểm JWT và hỏi IdentityService về phiên hiện hành, giống `AlertService`.
- Ngày lọc theo giờ Việt Nam, mặc định 30 ngày gần nhất, tối đa 366 ngày. Mốc `to` bao gồm trọn ngày. `open` là `NEW`, `ASSIGNED`, `ACKNOWLEDGED`; `falsePositive` đếm riêng nhưng vẫn nằm trong `total`.
- Xuất Excel tối đa 10.000 cảnh báo mỗi yêu cầu. Nếu vượt, người dùng thu hẹp khoảng ngày hoặc camera. File chứa một dòng mỗi cảnh báo, không có tên người/ảnh/clip, và thời gian ghi theo giờ Việt Nam.
- Camera/behavior lấy từ bản ghi cảnh báo tại thời điểm phát hiện. Đổi tên camera về sau không sửa lịch sử. Báo cáo không cộng số camera không có cảnh báo.

## 3. Luồng

```text
AlertService → PostgreSQL alert.alerts → view alert.report_alerts
Web → Gateway /reportservice/* → ReportService :5104 → SQL chỉ đọc → JSON / XLSX
                                  ↘ IdentityService /api/auth/me kiểm phiên/quyền
```

`ReportService` chỉ đọc view `alert.report_alerts` do `AlertService` tạo, nên đổi bảng cảnh báo không làm hỏng báo cáo mà không ai biết; không ghi bảng của service khác. Gateway đã có route `/reportservice/{everything}`. Compose khởi động ReportService sau AlertService healthy.

## 4. File sẽ code và đoạn code chính

| File | Vai trò |
|---|---|
| `ReportService/app/routers/statistics.py` | Lọc ngày/camera/hành vi/mức độ; SQL `COUNT` theo nhóm; xuất XLSX. |
| `ReportService/app/auth.py`, `app/store.py`, `app/main.py` | Kiểm JWT/quyền, kết nối DB chỉ đọc theo nghiệp vụ, health. |
| `ReportService/Dockerfile`, `docker-compose.dev.yml` | Container port 5104; Gateway gọi trong mạng Docker. |
| `web/src/modules/reports/pages/SafetyOverview.vue` | Thẻ tổng số và biểu đồ theo ngày; nhận WebSocket cảnh báo để tải lại. |
| `web/src/modules/reports/pages/StatisticsReport.vue` | Bộ lọc, bảng tổng hợp và tải Excel. |
| `SystemService/app/main.py` | Theo dõi health của ReportService riêng; service khác vẫn chạy khi báo cáo lỗi. |

SQL dùng tham số, không ghép đầu vào người dùng thành tên cột hay điều kiện SQL. Ví dụ khoảng ngày dùng `detected_at >= :start AND detected_at < :end`, trong đó `end` là 00:00 giờ Việt Nam của ngày kế tiếp. Vì thế sự kiện lúc 23:59:59 của ngày `to` vẫn được tính.

## 5. Kiến thức liên quan

- Tổng số cảnh báo là số bản ghi **sau khi đã chống trùng** trong AlertService, không phải số frame detector phát hiện. Một người xuất hiện nhiều frame có thể chỉ thành một cảnh báo.
- Mỗi ngày trong biểu đồ được điền 0 nếu không có cảnh báo; nếu bỏ ngày trống, xu hướng có thể gây hiểu lầm.
- Model pose hiện tại chỉ phục vụ kịch bản ngồi. Copy `DetectionPoseService` rồi đổi `behaviorCode` không tạo ra detector ngã/PPE/FaceID. Những năng lực này cần model phù hợp, xác định ngưỡng, luồng RTSP riêng, event và bài đánh giá trên dữ liệu camera thật trước khi bật checkbox kịch bản.
- FaceID là dữ liệu nhân thân. Cần định nghĩa danh sách người, quyền truy cập và lưu giữ trước khi tạo lịch sử có ý nghĩa. Chưa có event `lv.faceid.detected` thực tế.
- Mỗi camera hiện có một ô `workerId`/FPS trong CameraService và màn giám sát điều khiển riêng worker ngồi. Nhiều detector cùng camera cần thay hợp đồng trạng thái thành nhiều worker và điều phối start/stop theo từng detector. Quy tắc “copy service rồi đổi model” trong roadmap chưa đủ để đáp ứng nhiều kịch bản trên một camera; không bật capability mới trước khi sửa luồng này.

## 6. Cách tự kiểm tra

```powershell
python -m compileall -q ReportService/app
npm.cmd --prefix web run build
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build report-service web
docker compose -f docker-compose.dev.yml ps report-service
python ReportService/tests/verify_phase3_reports.py
```

Đăng nhập tài khoản có `Alert.Read`, vào **Tổng quan an toàn** và **Báo cáo thống kê**. Chọn cùng ngày/camera với trang **Sự kiện & cảnh báo**, so sánh tổng số; xuất Excel, mở file và kiểm số dòng. Thử tài khoản không có `Alert.Read` phải nhận 403 từ ReportService. Thử khoảng ngày đảo ngược hoặc quá 366 ngày phải nhận 422. Với dữ liệu trống, tất cả số đếm bằng 0 và Excel chỉ có dòng tiêu đề.

Đã kiểm tra cú pháp Python, Compose config, build Vue/TypeScript, Docker healthy và API qua Gateway ngày 2026-10-15. Bài tích hợp đối chiếu 300 cảnh báo với AlertService, xuất 301 dòng Excel gồm tiêu đề, kiểm JWT và khoảng ngày sai đã đạt. Kiểm soát chuỗi bắt đầu bằng công thức Excel cũng đã chạy trong container. Phần detector/FaceID và kiểm tra ba camera ở roadmap vẫn mở.
