# ReportService

Service FastAPI port 5104 tổng hợp cảnh báo đã lưu và xuất Excel. API đi qua Gateway tại `/reportservice/statistics` và `/reportservice/statistics/export`; yêu cầu `Alert.Read` hoặc `Alert.Manage`.

Service chỉ đọc khung nhìn (view) `alert.report_alerts` do `AlertService` tạo trong PostgreSQL, không đọc thẳng, tạo hay sửa bảng cảnh báo. Các cột được phép đọc ghi ở [API-CONTRACT](../docs/API-CONTRACT.md). Ngày báo cáo tính theo giờ Việt Nam, mặc định 30 ngày, tối đa 366 ngày; Excel giới hạn 10.000 cảnh báo mỗi lần tải. Chi tiết luồng và cách tự kiểm tra ở [bài học Phase 3](../docs/learn/phase-3-detectors-reports.md).
