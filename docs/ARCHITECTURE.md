# LV-Vision — Kiến trúc chi tiết (ARCHITECTURE)

> **Nói đơn giản:** phóng to sơ đồ ở ROADMAP mục 3, ghi rõ mỗi thùng container là gì, nói chuyện với nhau bằng đường nào, lưu dữ liệu ở đâu.
> **Phiên bản:** 1.2 — 2026-10-11 (đã triển khai Phase 1 Gateway và Phase 2A camera-service; detector/alert/web trong sơ đồ còn thuộc các bước sau).

---

## 1. Sơ đồ container (Phase 0 → Phase 2)

```
                        ┌─────────────┐
                        │  web (Vue)  │ :3000 — GĐ 2D
                        └──────┬──────┘
                               │ HTTP :8888 + WS :8888/ws/...
┌──────────────────────────────▼──────────────────────────────┐
│ ApiGateway (C#, Ocelot) :8888 — GĐ 1                        │
│  ocelot.json: /identityservice/* → :5000 (C#)               │
│               /cameraservice/*   → camera-service :5101      │
│               /alertservice/*    → alert-service :5102      │
│               /detect/sitting/*  → detection-sitting :8001  │
│               /ws/alerts         → alert-service :5102      │
│  + chặn /identityservice/config (nội bộ), /health           │
└──┬──────────┬────────────┬────────────┬─────────────────────┘
   │          │            │            │
   ▼          ▼            ▼            ▼
Identity  camera-svc  alert-svc   detection-sitting
 :5000     :5101       :5102        :8001
 (C# sẵn)  (Py 2A)     (Py 2C)      (Py 2B)
   │          │            │            │
   │          └─────┬──────┴──────┬─────┘
   │                │  Redis :6379 (băng chuyền) — GĐ 0 có ngay
   │                │   analytics:events (detector → alert)
   │                │   vision:clip:jobs (cắt clip minh chứng)
   │                │   behavior:dryrun:jobs (chạy thử)
   │                │   plc:commands (GĐ 4)
   │                ▼
   │          ┌─────────────┐
   │          │  Postgres   │ :5432 — mỗi service 1 schema/db riêng
   │          │  MongoDB    │ :27017 — ảnh/log/clip
   │          │  RabbitMQ   │ :5672 — notification nội bộ
   │          └─────────────┘
```

## 2. Mỗi container để làm gì (1 dòng + file chính)

| Container | Làm gì (1 câu) | Code chính (GĐ làm) |
|-----------|---------------|---------------------|
| apigateway :8888 | Lễ tân duy nhất, chuyển đường | `ApiGateway/ApiGateway.Api/Program.cs`, `ocelot.json` (GĐ 1) |
| identityservice :5000 | Cấp thẻ JWT, phân quyền (CÓ SẴN) | Giữ nguyên (GĐ 0 verify) |
| camera-service :5101 | Sổ camera + kịch bản + vùng; lưu metadata PLC cho Phase 4 | `CameraService/app/` (GĐ 2A đã chạy) |
| detection-sitting :8001 | Mắt AI ngồi-lối-đi (MẪU) | `DetectionSittingService/app/` (GĐ 2B) |
| alert-service :5102 | Sổ cảnh báo + danh mục + khắc phục | `AlertService/app/` (GĐ 2C) |
| notification-service :5103 | Chuông + sidebar live | `NotificationService/app/` (GĐ 2D) |
| system-service :5108 | Gom /system/health (ảnh 1+5) | `SystemService/app/` (GĐ 2D/5) |
| postgres :5432 | Sổ bảng ngay ngắn | Không code, chỉ tạo schema mỗi service |
| mongo :27017 | Kho ảnh/clip/log | Không code |
| redis :6379 | Băng chuyền việc | Không code, contract ở `docs/API-CONTRACT.md` |
| rabbitmq :5672 | Loa nội bộ | Audit của IdentityService |

## 3. Luồng 1 cảnh báo đi qua đâu (ví dụ ngồi lối đi)

1. `camera_worker` đọc RTSP Camera 7 (5-10fps) → gửi frame cho `detection-sitting`.
2. `detection-sitting` chạy YOLO pose → thấy người ngồi trong polygon → lưu JPG vào đĩa/Mongo → hét lên Redis `analytics:events` (khuôn `lv.behavior.detected`, chỉ có URL + bbox, KHÔNG có ảnh thô).
3. `alert-service` nghe → lưu Postgres 1 dòng → tự đẩy WebSocket `/ws/alerts` cho bảng cảnh báo, đồng thời gửi `lv.alert.created` để `notification-service` cập nhật chuông qua `/ws/notifications` ở 2D. Mốc ~2s là tiêu chí nghiệm thu, chưa đo trên camera hiện trường.
4. `alert-service` nhờ cắt clip (Redis `vision:clip:jobs`) → worker cắt xong trả `clipUrl` → panel chi tiết hiện video (hết dòng "Đang cắt clip...").
5. Người trực bấm Giao + nhập Lý do → `PUT /api/alerts/{id}/assign|close` → WebSocket `AlertUpdate` → dòng đổi trạng thái.

## 4. Mạng & dữ liệu

- Mọi container chung 1 mạng docker `lv-vision-dev`, gọi nhau bằng **tên** (`http://alert-service:5102`), không gọi IP.
- Web ngoài docker gọi qua `localhost:8888` (Gateway) — không gọi thẳng service.
- Ảnh/clip: detector ghi vào volume `lv_evidence` → serve qua `snapshotUrl/clipUrl`. Mongo lưu metadata. Job dọn file quá 30 ngày (quota ảnh 2: "đang dùng X GB - còn trống Y GB").
- Thêm detector mới không đổi mạng, chỉ thêm container + route (xem API-CONTRACT mục 4).
