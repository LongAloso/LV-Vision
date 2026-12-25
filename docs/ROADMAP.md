# LV Vision — Lộ Trình Phát Triển Chi Tiết

> **Phiên bản tài liệu:** 2.2 — 2026-10-11 (thư mục service PascalCase ở gốc; tên service Docker/API giữ nguyên)
> **Đối tượng đọc:** cả người chưa biết code. Mỗi giai đoạn đều giải thích: nghiệp vụ là gì, luồng chạy ra sao, từng file code để làm gì, từ chuyên ngành nghĩa đơn giản là gì.
> **Nguyên tắc của tài liệu này:** mỗi giai đoạn / mỗi phần nhỏ đều có 6 mục cố định: (1) Nói cho người thường hiểu, (2) Nghiệp vụ, (3) Luồng, (4) File sẽ code + mục đích từng file, (5) Kiến thức liên quan giải thích đơn giản, (6) Cách kiểm tra (verify).
> **Nguyên tắc kiến trúc chốt (đọc kỹ trước khi code):**
> - Chỉ 2 thứ viết bằng C# (.NET 8): `ApiGateway` (lễ tân Ocelot) + `IdentityService` (đã có sẵn, giữ nguyên).
> - Mọi service còn lại viết bằng **Python + FastAPI**: `camera-service`, `alert-service`, `notification-service`, `report-service`, `process-service`, `inspection-service`, `system-service`.
> - Mỗi **model AI là 1 microservice Python riêng** có Dockerfile + port riêng: ví dụ `detection-pose` (model khung xương: ngồi, ngã, nằm bất động, vùng cấm), `detection-ppe` (mũ/áo/giày), `inspection-visual` (kiểm tra ngoại quan)... Các hành vi **dùng chung một model thì nằm chung một service**, xem mục "Tách service theo model AI". Muốn thêm/bỏ 1 model chỉ cần bật/tắt container đó + thêm route API tương ứng ở Gateway, không sửa code service khác.
> - Tên **thư mục mã nguồn** theo PascalCase (`CameraService/`, `DetectionPoseService/`) và nằm ngang cấp `IdentityService/`. Tên Compose/DNS/API vẫn dạng `camera-service`, `detection-pose` để giữ hợp đồng đang chạy.

---

## 0. Cách đọc tài liệu này (đọc 2 phút)

- Bạn không cần biết code vẫn đọc được. Cứ đọc mục **"Nói cho người thường hiểu"** ở mỗi bước.
- Khi gặp chữ in nghiêng trong ngoặc, ví dụ *API (cái "cửa gọi món" của phần mềm)* — đó là giải thích từ chuyên ngành bằng câu đơn giản.
- Thứ tự đọc: Mục 1 (từ điển) → Mục 2 (ảnh mục tiêu) → Mục 3 (kiến trúc) → rồi đọc từng Giai đoạn 0→5 theo thứ tự.
- Checklist cuối (Mục 10) là nơi tick tiến độ.

---

## 1. Từ điển nhanh — từ chuyên ngành nói đơn giản

| Từ | Nói đơn giản là gì |
|----|--------------------|
| *API (cửa gọi món)* | Nơi frontend "gọi món", backend "trả món". Ví dụ `GET /api/cameras` nghĩa là "cho tôi danh sách camera". |
| *API Gateway (lễ tân duy nhất)* | Mọi cuộc gọi từ web đều qua 1 cửa lễ tân (port 8888), lễ tân chuyển tiếp đến đúng phòng ban (service) phía sau. |
| *Microservice (chia phòng ban)* | Thay vì 1 chương trình khổng lồ, chia thành nhiều chương trình nhỏ, mỗi cái lo 1 việc, mỗi cái có Docker riêng. Hỏng cái này, cái kia vẫn chạy. |
| *Ocelot (bảng chỉ đường của lễ tân)* | Thư viện .NET đọc file `ocelot.json` để biết "đường `/alertservice/...` thì dẫn tới máy `alert-service:5102`". |
| *SignalR / WebSocket (đường dây nóng)* | Thay vì web phải hỏi liên tục "có cảnh báo mới chưa?", server chủ động "đẩy" tin mới xuống ngay khi có. Dùng cho cảnh báo real-time, camera live. |
| *RTSP (đường truyền của camera)* | Địa chỉ dạng `rtsp://...` để lấy hình trực tiếp từ camera, giống link YouTube live nhưng của camera giám sát. |
| *FPS (số ảnh mỗi giây)* | Camera 20 FPS nghĩa là mỗi giây có 20 tấm ảnh. Ảnh 1 ghi `16.2 / 20` nghĩa là thực tế xử lý được 16.2 trên 20. |
| *Độ trễ p50 / p95 (tốc độ phục vụ)* | p50 = một nửa số lần xử lý nhanh hơn con số này; p95 = 95% số lần nhanh hơn con số này. Ảnh 1 ghi p50=44ms, p95=70ms nghĩa là hầu hết xử lý dưới 70ms — rất nhanh. |
| *YOLO (mắt AI)* | Mô hình AI nhìn 1 tấm ảnh và khoanh hộp (bbox) quanh người/vật + dán nhãn ("người đang ngồi", "không đội mũ"). YOLOv8/v11 là các đời mắt AI. |
| *Pose / Skeleton (bộ xương)* | AI chấm các khớp (vai, hông, gối...) rồi nối thành hình que như ảnh 2+3. Nhìn tư thế bộ xương để biết đang đứng/ngồi/nằm/ngã. |
| *bbox (hộp khoanh)* | Hình chữ nhật AI vẽ quanh đối tượng, ví dụ hộp cam `#388 PERSON_SITTING` ở ảnh 3. |
| *Vùng / Zone (hàng rào vẽ trên ảnh)* | Người dùng vẽ đa giác xanh trên ảnh (ảnh 3) để định nghĩa "lối đi lại". AI chỉ báo động khi hành vi xảy ra **trong** vùng đó. |
| *Kịch bản & CameraAI (món AI gán cho camera)* | Một "kịch bản" = công thức "camera này + hành vi này + vùng này + model này". Ví dụ: "Camera 7 + Người đang ngồi + Vùng lối đi + model posture v2". |
| *Danh mục hành vi (từ điển lỗi)* | Bảng liệt kê mọi hành vi cần bắt (ảnh 4): mã (`FALL`, `LYING_WRONG_PLACE`...), tên Việt/Anh, mẫu phát hiện, mức độ, loại vùng, phiên bản v1/v2, bật/tắt. Sửa tham số là sinh phiên bản mới, có nút Lịch sử/Nhân bản. |
| *Sự kiện & cảnh báo (sổ trực ban)* | Bảng ảnh 2+3: mỗi dòng là 1 lần AI bắt được, có thời gian, camera, địa điểm, mức độ, bấm vào xem ảnh + clip minh chứng + thông số (độ tin cậy 86-88%, posture `SITTING/LYING`, góc thân `torsoAngleDeg`...). |
| *Clip minh chứng (video bằng chứng)* | Đoạn video ngắn vài giây quanh lúc vi phạm, tự cắt từ video gốc. Ảnh 2 ghi "Đang cắt clip minh chứng...". Lưu 30 ngày, có đồng hồ dung lượng ("đang dùng 1.0 GB - còn trống 47.2 GB"). |
| *Hành động khắc phục (sổ xử lý)* | Sau khi có cảnh báo, người phụ trách ghi "đã nhắc nhở / đã di dời / giao cho ai / lý do" — chính là 2 ô "Người phụ trách + Giao" và "Lý do" ở ảnh 2+3. |
| *Worker (đầu bếp)* | Chương trình chạy ngầm, mỗi worker "ôm" 1-2 camera để đọc stream + chạy AI. Ảnh 1: worker #2 đang ôm 1 camera, FPS 16.2; #1, #3 đang rảnh. |
| *camera_analysis (quản bếp)* | Chương trình chia việc: quyết định camera nào giao cho worker nào, theo dõi FPS/độ trễ từng camera (bảng Camera ở ảnh 1). |
| *Redis hàng đợi (băng chuyền)* | Hàng đợi việc giữa các chương trình, ví dụ `analytics:events`, `vision:clip:jobs` (việc cắt clip), `behavior:dryrun:jobs` (chạy thử), `plc:commands` (lệnh gửi PLC). Ảnh 1 bảng Hàng đợi Redis. |
| *RabbitMQ (loa phát thanh nội bộ)* | Kênh phát sự kiện giữa các service .NET. AI hét lên "có người ngồi lối đi!", AlertService nghe thấy và ghi sổ. |
| *PLC (bộ điều khiển máy móc)* | Hộp điều khiển ngoài xưởng (ảnh 1+5 ghi `S7-1200`, `MITSUBISHIFX`). Hệ thống có thể gửi lệnh tới PLC (dừng băng chuyền, bật đèn...) khi vi phạm quy trình. |
| *FaceID (điểm danh bằng mặt)* | AI nhận mặt người, lưu lịch sử ai xuất hiện ở camera nào lúc nào. |
| *Pattern (mẫu đối chiếu)* | Ảnh chuẩn của sản phẩm/quy trình đúng. Hệ thống so sánh thực tế với mẫu để cho Pass/Fail ("Kết quả Pattern"). |
| *Tổng quan an toàn (bảng điểm)* | Màn hình tóm tắt: hôm nay bao nhiêu cảnh báo, mức nào nhiều, camera nào vi phạm nhiều nhất. |
| *Docker (thùng container)* | Đóng gói mỗi service + mọi thứ nó cần vào 1 "thùng", mang đi đâu chạy cũng giống nhau. `docker-compose.yml` là bản đồ xếp các thùng lại với nhau. |
| *PostgreSQL / MongoDB (2 loại sổ)* | PostgreSQL = sổ kẻ bảng ngay ngắn (camera, user, cảnh báo...). MongoDB = kho chứa đồ linh tinh (log, ảnh, clip). |
| *JWT (thẻ ra vào)* | Chuỗi ký tự server cấp sau khi đăng nhập, frontend đeo theo mỗi lần gọi API để chứng minh "tôi là ai". |

---

## 2. Giao diện mục tiêu của LV Vision

5 ảnh thiết kế là **đích đến của giao diện**. Mô tả lại để khi code không sót:

**Ảnh 1+5 — Tình trạng hệ thống (System Health) + Giám sát camera:**
- Bảng Dịch vụ: `api, postgres, redis, camera_analysis, camera_worker-1/2/3` + Trạng thái (Bình thường) + Chi tiết (pid, ms) + Tín hiệu cách đây (0.4s, 0.5s...).
- Thẻ Máy chủ / Máy phân tích: thanh CPU/RAM/Đĩa, riêng máy phân tích có thêm GPU (RTX 2060, 7%, VRAM 15.8%, nhiệt độ 54°C).
- Bảng Camera: tên (Camera cổng bảo vệ), Trạng thái (Hoạt động), FPS thực tế/mục tiêu (16.2/20), Độ trễ p50/p95 (44ms/70ms), Worker phụ trách (#2), nút "Đặt lại ảnh tham chiếu".
- Bảng Worker và phân bổ camera: worker nào ôm camera nào, luồng, FPS.
- Bảng Hàng đợi Redis: `analytics:events, vision:clip:jobs, behavior:dryrun:jobs, plc:commands` + độ dài + tồn đọng + ngưỡng cảnh báo.
- Bảng Thiết bị PLC: tên, trạng thái, tín hiệu.
- Màn Giám sát camera (dark mode ảnh 5): lưới video live (3 hàng x 4 cột), thanh công cụ (Hàng 3, Cột 4, Mượt/Định gốc, Số cảnh báo 10, Sắp xếp, Thêm Camera), sidebar phải "Cảnh báo hành vi trực tiếp" chạy liên tục.

**Ảnh 2+3 — Sự kiện & cảnh báo:**
- Dòng quota lưu trữ: "Lưu trữ minh chứng 30 ngày - đang dùng 1.0 GB - còn trống 47.2 GB - ước tính cần 13.1 GB (194 cảnh báo/ngày)".
- Bộ lọc: trạng thái (Mới), camera, địa điểm, danh mục hành vi, mức độ, từ ngày/đến ngày, ô tìm kiếm.
- Bảng: #, Bắt đầu, Danh mục hành vi (Nằm bất động, Ngã, Nằm sai vị trí, Không mặc áo phản quang, Không đội mũ bảo hộ, Người đang ngồi/đứng...), Tên vùng, Camera, Địa điểm, Mức độ (Nghiêm trọng/Cảnh báo/Thông tin).
- Panel chi tiết phải: tiêu đề (`Nằm bất động v1`, `Người đang ngồi v2`), camera + khung giờ, ảnh có bbox + skeleton, dòng "Đang cắt clip minh chứng..." hoặc "Camera không bật ghi video nên không có clip", lưới thông số (Trạng thái, Độ tin cậy 86-88%, Số người, posture `LYING/SITTING`, `motionPx`, `scenario`, `template MOTIONLESS/POSTURE_STATE`, `zoneMode ANY`, `torsoAngleDeg 64.4`, `hipKneeAngleDeg 65.9`, `edgeClipped`, `maxMotionPx`...), ô Người phụ trách + nút Giao, ô Lý do.

**Ảnh 4 — Danh mục hành vi:**
- Cột: Mã hành vi (`CLIMB_RAILING, CROWD_EMERGENCY_EXIT, FALL, LYING_MOTIONLESS, LYING_WRONG_PLACE...` — khoảng 29 dòng), nhãn Hệ thống, Tên Việt, Tên Anh, Mẫu phát hiện (Vượt lên trên vạch, Tụ tập trong vùng, Bất động, Tư thế...), Mức độ (Nghiêm trọng/Cảnh báo/Thông tin), Loại vùng áp dụng (Lan can, Lối thoát hiểm, Vùng cấm, Vùng máy, Thang, Khu nghỉ...), Phiên bản (v1), Trạng thái bật/tắt, Thao tác (Sửa, Lịch sử, Nhân bản). Nút "Thêm hành vi", "Loại vùng", "Hướng dẫn".

**Menu trái (ảnh 3+4+5) — LV Vision phải có đủ:**
- GIÁM SÁT: Giám sát camera, Sự kiện & cảnh báo, Hành động khắc phục, Giám sát quy trình.
- BÁO CÁO & TRA CỨU: Tổng quan an toàn, Báo cáo thống kê, Lịch sử FaceID, Kết quả Pattern.
- CẤU HÌNH PHÂN TÍCH: Kịch bản & Camera AI, Danh mục hành vi, Thiết kế quy trình.
- THIẾT BỊ & VỊ TRÍ: Camera, Địa điểm, Thiết bị PLC.
- AI & NHẬN DIỆN: Nền tảng phân tích AI, Nhận dạng nhân viên, Mẫu Pattern.
- QUẢN TRỊ HỆ THỐNG: Tình trạng hệ thống, Người dùng, Vai trò & Quyền hạn, Nhật ký thao tác, Trung tâm hướng dẫn.

---

## 3. Tổng quan kiến trúc (chốt: 2 khối C# + còn lại Python microservice cắm/rút)

**Nói cho người thường hiểu:** cả hệ thống giống khu chợ có 1 cổng lễ tân (Gateway C#). Bên trong là các sạp nhỏ (microservice Python), mỗi sạp bán đúng 1 món: sạp camera, sạp cảnh báo, sạp ngồi-lối-đi, sạp kiểm-tra-ngoại-quan... Muốn bán thêm món mới thì dựng thêm 1 sạp + treo thêm 1 bảng chỉ đường ở cổng, không phải đập chợ xây lại. Muốn dẹp 1 món thì dỡ đúng sạp đó, các sạp khác vẫn bán bình thường.

```
┌──────────────────────────────────────────────────────┐
│              Vue 3 Frontend (web/)                   │
│  Sakai + PrimeVue — port 3000 dev / 3001 như mẫu     │
└───────────────────┬──────────────────────────────────┘
                    │ HTTP + WebSocket (qua Gateway duy nhất)
┌───────────────────▼──────────────────────────────────┐
│   API Gateway (C# Ocelot) — port 8888 [C# #1]        │
│   Khung chính: Program.cs, ocelot.json,              │
│   SecurityHeaders, CORS preflight, Kestrel tuning    │
│   Mỗi microservice Python = thêm 1 route ở đây       │
└───┬────────┬────────┬────────┬────────┬────────┬─────┘
    │        │        │        │        │        │
    ▼        ▼        ▼        ▼        ▼        ▼
Identity  camera-  alert-  notifi-  report-  system-  + detectors/inspection/process/faceid (mỗi cái 1 route)
 :5000    service  service service  service  service
 [C# #2]  :5101    :5102   :5103    :5104    :5105
 (có sẵn, (Python) (Python)(Python) (Python) (Python)
 giữ nguyên)
┌──────────────────────────────────────────────────────┐
│  TẦNG NGHIỆP VỤ PYTHON (mỗi ô = 1 container riêng)   │
│  camera-service :5101 — sổ camera, kịch bản, vùng,   │
│    địa điểm, PLC, FPS/p50/p95, phân worker (ảnh 1+5) │
│  alert-service :5102 — sổ cảnh báo, danh mục hành vi │
│    version/clone, hành động khắc phục (ảnh 2+3+4)    │
│  notification-service :5103 — chuông + sidebar live  │
│  report-service :5104 — tổng quan an toàn, báo cáo,  │
│    FaceID lịch sử (làm ở Phase 3)                    │
│  process-service :5105 — quy trình + PLC (Phase 4)   │
│  inspection-service :5106 — ngoại quan + Pattern     │
│  faceid-service :5107 — nhận mặt (Phase 3-4)         │
│  system-service :5108 — gom /system/health (ảnh 1+5) │
└──────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────┐
│  TẦNG AI DETECTOR PYTHON (mỗi model AI 1 microservice│
│  riêng — cắm/rút tự do, mỗi cái 1 Dockerfile+port)   │
│  detection-pose :8001 — KHUNG XƯƠNG (YOLO pose):  │
│    NGỒI, VÙNG CẤM, NGÃ, NẰM BẤT ĐỘNG                 │
│  detection-ppe :8013 — MŨ/ÁO/GIÀY/HÚT THUỐC         │
│  detection-vehicle :8014 — PHƯƠNG TIỆN + BIỂN SỐ     │
│  inspection-visual :8021 — KIỂM TRA NGOẠI QUAN       │
│    (xước/móp/lệch màu, Pass/Fail + ảnh annotated)    │
│  recognition-face :8031 — NHẬN DIỆN MẶT (FaceID)     │
│  recognition-pattern :8032 — ĐỐI CHIẾU PATTERN       │
│  camera_analysis + camera_worker — chia việc đọc RTSP│
│  Redis: analytics:events, vision:clip:jobs,          │
│    behavior:dryrun:jobs, plc:commands                │
│  Snapshot/clip → đĩa + MongoDB (không gửi ảnh thô    │
│  qua hàng đợi — chỉ gửi URL + bbox + pose)           │
└────────────────────────────────────────────────────┘
  Postgres (sổ chính) + MongoDB (ảnh/log/clip) + Redis (hàng đợi)
```

### Vì sao tách nhỏ như vậy? (người mới đọc kỹ)

1. **Muốn thêm món mới không đụng món cũ.** Ví dụ mai muốn thêm "phát hiện xe nâng" thì tạo folder `DetectionForkliftService/`, copy khung của `DetectionPoseService/`, đổi model + port 8015, thêm route API Gateway. `AlertService` không cần sửa code — vì nó chỉ nghe event theo hợp đồng chung (xem mục 11), không quan tâm AI nào gửi.
2. **Muốn tắt 1 món không sập hệ thống.** Tắt container `detection-ppe` thì chỉ mất cảnh báo mũ/áo, camera live + cảnh báo ngồi/ngã vẫn chạy. Các hành vi chung một service thì tắt cùng nhau.
3. **Mỗi detector chạy độc lập GPU/CPU.** Con nặng (pose) cho 1 worker riêng, con nhẹ (PPE) gom chung — chỉnh trong `docker-compose.yml` bằng `deploy.resources`, không sửa code.
4. **Hợp đồng chung (contract) là keo dính.** Mọi detector dù khác model đều phải trả đúng 1 khuôn JSON (cameraId, behaviorCode, confidence, bbox, snapshotUrl...) — `alert-service` chỉ đọc khuôn đó. Khuôn này ghi ở `docs/API-CONTRACT.md` từ Phase 0.

### Tách service theo model AI, không theo từng hành vi (chốt 2026-12-24)

Bản đầu của tài liệu này định làm `DetectionFallService` và `DetectionLyingService` riêng. Nay ngồi, ngã, nằm bất động và vùng cấm nằm chung trong `DetectionPoseService`.

- **Lý do:** bốn hành vi dùng cùng một kết quả AI (vị trí người và khung xương). Chạy AI là phần nặng, mỗi luật chỉ là vài phép tính. Tách làm bốn thì mỗi hình phải chạy AI bốn lần: một camera 10 hình/giây cần 40 lượt, trong khi máy thử chỉ được khoảng 20–22 lượt/giây.
- **Đánh đổi:** service này hỏng hoặc khởi động lại thì mất cả bốn loại cảnh báo trong lúc đó.
- **Thêm hành vi dùng khung xương:** viết thêm một luật trong `app/domain/rules.py`, thời gian mặc định trong `app/application/scenario_runtime.py`, rồi khai báo ở CameraService, danh mục của AlertService và `web/src/core/behaviors.ts`.
- **Thêm model khác** (mũ/áo, phương tiện, khuôn mặt): tạo service mới.
- **Tên:** service này từng tên là `DetectionSittingService`, đổi ngày 2026-12-24 vì nó không chỉ nhận diện ngồi.

### Stack chốt (đã sửa: C# chỉ 2 khối, còn lại Python)

| Tầng | Công nghệ | Nói đơn giản |
|------|-----------|--------------|
| Frontend | Vue 3 + TypeScript + PrimeVue + Vite (bố cục Sakai) | Khung web có sẵn menu, bảng, theme sáng/tối như ảnh 5 |
| Gateway [C# #1] | ASP.NET Core 8 + Ocelot, port 8888 | Lễ tân duy nhất |
| Identity [C# #2] | Giữ nguyên IdentityService :5000 | Thẻ ra vào JWT, phân quyền, không viết lại |
| Service nghiệp vụ | **Python 3.11 + FastAPI** (camera/alert/notification/report/process/inspection/system/faceid) | Mỗi service 1 folder PascalCase ở gốc, ví dụ `CameraService/`, 1 Dockerfile và 1 port 51xx; service lưu dữ liệu sở hữu trong schema riêng |
| Detector AI | **Python 3.11 + FastAPI + Ultralytics YOLO** | Mỗi model AI 1 folder PascalCase ở gốc, ví dụ `DetectionPoseService/`, 1 port 80xx; cắm/rút độc lập |
| Video/worker | Python + OpenCV/FFmpeg (`camera_analysis`, `camera_worker`) | Đầu bếp đọc RTSP 5-10fps, đo FPS/p50/p95 |
| DB/hàng đợi | PostgreSQL + MongoDB + Redis (+ RabbitMQ giữ lại cho notification nội bộ nếu cần) | Sổ bảng + kho ảnh + băng chuyền việc |
| Real-time | WebSocket của FastAPI qua Gateway (route WebSocket, không có SignalR negotiate) | Đường dây nóng đẩy cảnh báo live |
| Auth | JWT của IdentityService, mọi service Python tự verify JWT + hỏi quyền | Đeo thẻ khi gọi API |
| Container | Docker + docker-compose, **mỗi microservice 1 Dockerfile** | Mỗi sạp 1 thùng riêng |

### Quy ước quan trọng (rút từ mẫu thật)

1. **Phân biệt SignalR và FastAPI WebSocket.** Một hub SignalR cần 3 route Ocelot (`ws /hubs/x`, `ws /hubs/x/{everything}`, `POST negotiate`). Các service Python ở roadmap này dùng FastAPI WebSocket `/ws/...`, không có endpoint `negotiate` nếu không tự xây giao thức SignalR. Gateway phải có route WebSocket đúng path và kiểm tra handshake thực tế.
2. **Không gửi ảnh/clip qua RabbitMQ.** AI lưu file xuống đĩa/Mongo rồi chỉ gửi `snapshotUrl + clipUrl + bbox + pose` (vài KB). Ví dụ sai `frameBase64` trong bản 1.0 đã bỏ.
3. **Frontend theo cấu trúc Sakai:** `web/src/modules/... + core/ + stores/ + router/`, không dùng `views/dashboard` như bản 1.0.
4. **Port theo dải cố định** để khỏi lệch (bảng mục 9).

---

## 4. Gom chức năng vào module (mỗi dòng = 1+ microservice Python riêng)

| Module | Microservice Python (folder + port) | Chức năng gom vào đây | Màn hình (ảnh) |
|--------|-------------------------------------|----------------------|----------------|
| Camera & stream | `CameraService/` :5101 | Thu thập dữ liệu, Camera, live grid, Kịch bản & CameraAI, Địa điểm, PLC kết nối, FPS/p50/p95, Worker phân bổ, Hàng đợi Redis | Ảnh 1, 5 |
| Cảnh báo hành vi | `AlertService/` :5102 | Sự kiện & cảnh báo (filter + chi tiết + clip), Danh mục hành vi version/nhân bản, Hành động khắc phục (Người phụ trách + Giao + Lý do) | Ảnh 2, 3, 4 |
| Detector khung xương (làm trước) | `DetectionPoseService/` :8001 | `PERSON_SITTING` trong vùng lối đi (hộp cam #388, posture SITTING, template POSTURE_STATE), `RESTRICTED_AREA`, `FALL`, `LYING_MOTIONLESS`; `LYING_WRONG_PLACE` chưa làm | Ảnh 2, 3 |
| Detector PPE | `DetectionPpeService/` :8013 | `NO_HELMET`, `NO_VEST`, `NO_SHOES`, `SMOKING` | Ảnh 2 |
| Detector phương tiện | `DetectionVehicleService/` :8014 | Nhận diện phương tiện + biển số (làm sau, Phase 4+) | Mở rộng |
| Kiểm tra ngoại quan | `InspectionVisualService/` :8021 | Soi xước/móp/lệch màu, Pass/Fail + ảnh annotated; `InspectionService/` :5106 giữ kết quả | Phase 4 |
| Đối chiếu Pattern | `RecognitionPatternService/` :8032 | So ảnh thực tế với mẫu chuẩn → Kết quả Pattern | Phase 4 |
| FaceID | `RecognitionFaceService/` :8031 + `FaceIdService/` :5107 | Nhận mặt → Lịch sử FaceID, Nhận dạng nhân viên | Phase 3-4 |
| Quy trình + PLC | `ProcessService/` :5105 (+ detector quy trình nếu cần) | Giám sát + Thiết kế quy trình, Thiết lập PLC, `plc:commands` | Phase 4 |
| Báo cáo | `ReportService/` :5104 | Tổng quan an toàn, Báo cáo thống kê | Phase 3 |
| Thông báo | `NotificationService/` :5103 | Chuông + sidebar "Cảnh báo trực tiếp" | Ảnh 5 |
| Sức khỏe hệ thống | `SystemService/` :5108 | Gom /system/health: service + CPU/RAM/Đĩa/GPU + Redis + PLC | Ảnh 1, 5 |
| Quản lý model AI | `ModelService/` :5109 | Các bản model, điểm thi, thử trên ảnh, chọn và quay lại bản cũ; bộ ảnh, AI khoanh sẵn, sửa nhãn, chấm model; nhận lệnh huấn luyện | Nền tảng phân tích AI |
| Auth (C# giữ nguyên) | `IdentityService/` :5000 | User, Role, Permission, Nhật ký thao tác | Menu Quản trị |

**Module làm trước (vertical slice): `DetectionPoseService/` + `CameraService/` + `AlertService/`.**
"Người ngồi ở lối đi lại" = `PERSON_SITTING` trong vùng lối đi (ảnh 3: `#388 PERSON_SITTING`, posture SITTING, zoneMode ANY). Làm xong 3 microservice này + Gateway route là có hệ thống hoàn chỉnh: camera live → AI bắt → sự kiện → clip → xử lý. Sau đó thêm `detection-ppe`, `detection-vehicle`... chỉ là copy folder detector + đổi model + thêm route — `alert-service` không sửa dòng nào.

---

## 5. GIAI ĐOẠN 0 — Nền tảng & chuẩn bị *(Tuần 1-2)*

**Nói cho người thường hiểu:** dọn mặt bằng, dựng biển tên, kéo điện nước (docker, env, docs) trước khi xây nhà. Chưa code AI vội.

### 5.1 Nghiệp vụ
- Chốt cấu trúc thư mục, file môi trường `.env`, docker chạy được IdentityService + hạ tầng (Postgres, Mongo, Redis, RabbitMQ).
- Verify đăng nhập IdentityService còn sống.

### 5.2 Luồng
Dev mở `docker-compose.dev.yml` → `docker compose up` → Postgres/Mongo/Redis/RabbitMQ chạy → IdentityService login trả JWT → Gateway (sau này) dùng JWT đó.

### 5.3 File sẽ làm + từng file để làm gì

```
LV_Vision/
├── IdentityService/        # C# — GIỮ NGUYÊN (Auth, User, Role, JWT)
├── ApiGateway/             # C# — Giai đoạn 1 (Ocelot)
├── CameraService/          # Python :5101 — camera, kịch bản, vùng
│   ├── app/                # FastAPI, router, schema, lưu trữ
│   ├── tests/              # kiểm thử camera và Gateway
│   ├── requirements.txt
│   └── Dockerfile
├── DetectionPoseService/ # Python :8001 — ngồi, vùng cấm, ngã, nằm bất động (chung model khung xương)
│   ├── app/                # YOLO, polygon, RTSP, snapshot, clip
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── AlertService/           # Python :5102 — cảnh báo, danh mục, khắc phục
├── NotificationService/    # Python :5103 — thông báo live
├── SystemService/          # Python :5108 — tình trạng hệ thống
├── ReportService/          # Python :5104 — tổng quan, thống kê, xuất Excel
├── ModelService/           # Python :5109 — các bản model AI, bộ ảnh huấn luyện
├── TrainingWorker/         # Python, không có cổng — dạy model bằng card đồ họa, chỉ chạy khi bật
├── DetectionPpeService/    # Phase 3, chưa tạo
├── ProcessService/         # Phase 4, chưa tạo
├── InspectionService/      # Phase 4, chưa tạo
├── InspectionVisualService/ # Phase 4, chưa tạo
├── RecognitionFaceService/ # Phase 3-4, chưa tạo
├── RecognitionPatternService/ # Phase 4, chưa tạo
├── FaceIdService/          # Phase 3-4, chưa tạo
├── DetectionVehicleService/ # Phase 4+, chưa tạo
├── web/                    # Vue 3 (bố cục Sakai)
├── docs/ROADMAP.md         # File này
├── docs/ARCHITECTURE.md    # Sơ đồ chi tiết
├── docs/API-CONTRACT.md    # Hợp đồng JSON chung cho mọi detector + service
├── docker-compose.yml      # Mỗi microservice 1 block service + 1 Dockerfile
├── docker-compose.dev.yml
└── .env.example
```

> **Cách thêm 1 detector dùng model mới (ví dụ xe nâng):** copy folder `DetectionPoseService` → `DetectionForkliftService`, đổi model + `behaviorCode`, đổi port 8015, thêm 1 block compose + route API Gateway. `AlertService`, web bảng cảnh báo **không sửa gì** vì đã đọc theo khuôn chung. Các thư mục Phase 3–4 trong sơ đồ là kế hoạch, chưa tạo trong repo.

- `.env.example`: liệt kê `JWT_KEY, SQL_CONNECTION, MONGO_*, RABBITMQ_USER/PASS, REDIS_*`. *Biến môi trường (công tắc cấu hình)* nghĩa là chỗ để mật khẩu/địa chỉ mà không cần sửa code.
- `docker-compose.dev.yml`: chạy Postgres, Mongo, Redis, RabbitMQ + identityservice. Mỗi hạ tầng có `healthcheck` (mongo ping, rabbitmq-diagnostics).
- `docs/API-CONTRACT.md`: ghi trước hợp đồng sự kiện (tên exchange, key, schema JSON) để .NET và Python không cãi nhau sau này.
- `docs/learn/phase-0-foundation.md`: đọc code Compose, Dockerfile, cấu hình Identity và tự kiểm tra Phase 0 theo sáu mục của roadmap.

### 5.4 Kiến thức liên quan (đơn giản)
- *Docker Compose (bản đồ thùng hàng)*: 1 file điều khiển nhiều container cùng chạy, ai cũng `up` là có môi trường giống nhau.
- *Healthcheck (khám sức khỏe)*: docker tự hỏi "mày sống chưa?" trước khi cho service khác nối vào.

### 5.5 Cách kiểm tra
- [x] `docker compose -f docker-compose.dev.yml up -d --build` → postgres, mongo, redis, rabbitmq, sqlserver, identityservice đều `healthy` (2026-10-11).
- [x] `POST http://localhost:5000/api/auth/login` trả JWT (2026-10-11).
- [x] `docs/ARCHITECTURE.md`, `docs/API-CONTRACT.md`, `.env.example` tồn tại.
- [x] `docs/learn/phase-0-foundation.md` giải thích code Phase 0 và lệnh verify cho người mới.

> Phạm vi các dấu tick trên là **dev hiện tại**. Vấn đề migration, bí mật trong cấu hình kế thừa và phép thử volume SQL trống độc lập còn ghi ở [biên bản Phase 0](phase-0-foundation.md#vấn-đề-còn-tồn-đọng-sau-kiểm-tra).

---

## 6. GIAI ĐOẠN 1 — API Gateway *(Tuần 2-3)*

**Nói cho người thường hiểu:** dựng "lễ tân" duy nhất. Từ nay web chỉ gọi `localhost:8888/...`, lễ tân tự chuyển vào phòng ban đúng. Khung Gateway dùng lại, phần cần làm là bảng định tuyến.

### 6.1 Nghiệp vụ
- Mọi API và WebSocket đều qua Gateway. Chặn đường nội bộ `/identityservice/config` (ConfigCenter chỉ service gọi nhau, không cho web gọi — rule nằm trong `Program.cs`).
- Có `/health` để docker/k8s hỏi thăm, log request chậm >1000ms, nén Brotli+Gzip cho nhẹ.

### 6.2 Luồng (ví dụ đăng nhập + nhận cảnh báo live)
1. Web gọi `POST :8888/identityservice/api/auth/login` → Ocelot tra `ocelot.json` route `identityservice` → chuyển tới `identityservice:5000/api/auth/login` → trả JWT.
2. Web mở WebSocket `GET :8888/ws/alerts` → Ocelot chuyển tới `ws alert-service:5102/ws/alerts` → giữ đường dây nóng, cảnh báo mới tự đẩy về.

### 6.3 File sẽ code + mục đích từng file (`ApiGateway/`)

```
ApiGateway/
├── ApiGateway.sln
├── ApiGateway.Api/
│   ├── ApiGateway.Api.csproj      # Khai báo dùng Ocelot + Swashbuckle. *csproj (danh sách vật liệu)*: ghi thư viện cần tải.
│   ├── Program.cs                 # Kestrel 2000 conn/1000 WS, ConfigCenterBootstrap,
│   │                              # Ocelot + reload dev, ResponseCompression, CORS, ForwardedHeaders KnownNetworks,
│   │                              # X-Forwarded-For, HSTS prod, SecurityHeaders, slow-log, CORS preflight OPTIONS,
│   │                              # UseWebSockets 30s, /health, chặn /identityservice/config, UseOcelot.
│   ├── ocelot.json                # Bảng chỉ đường. Mỗi service 1 route /api/{everything} + route WebSocket FastAPI khi service có /ws/...
│   ├── Configuration/
│   │   └── DownstreamRouteOverrides.cs  # COPY: cho phép đổi địa chỉ downstream bằng biến môi trường khi deploy.
│   ├── ConfigCenter/
│   │   └── ConfigCenterBootstrap.cs     # Lấy cấu hình chung từ IdentityService lúc khởi động.
│   ├── Middleware/
│   │   └── SecurityHeadersMiddleware.cs # COPY: gắn mũ bảo hiểm cho mọi response (X-Content-Type-Options, CSP...).
│   ├── Dockerfile                 # Build .NET 8, chạy port 8888.
│   ├── appsettings.json           # Cors AllowedOrigins, ForwardedHeaders KnownNetworks 172.16.0.0/12, BaseUrl http://localhost:8888.
│   └── appsettings.Development.json # Dev: log Information; proxy vẫn chỉ tin KnownNetworks.
└── ApiGateway.Tests/
    └── RoutingTests.cs            # Test cấu hình route Identity giữ /api và luật chặn ConfigCenter; thử HTTP thật qua Docker.
```

### 6.4 Routing Map (mỗi microservice Python = 1 route API + detector = 1 route)

| Upstream (web gọi) | Downstream (microservice Python/C# thật) | Ghi chú |
|--------------------|------------------------------------------|---------|
| `/identityservice/{everything}` | `identityservice:5000/{everything}` | Giữ nguyên `/api` trong URL đăng nhập `/identityservice/api/auth/login`; C# có sẵn — GET POST PUT PATCH DELETE OPTIONS |
| `/cameraservice/{everything}` | `camera-service:5101/api/{everything}` | Python Phase 2A |
| `/alertservice/{everything}` | `alert-service:5102/api/{everything}` | Python Phase 2C |
| `/notificationservice/{everything}` | `notification-service:5103/api/{everything}` | Python Phase 2D |
| `/systemservice/{everything}` | `system-service:5108/api/{everything}` | Python Phase 2D/5 (ảnh 1+5) |
| `/reportservice/{everything}` | `report-service:5104/api/{everything}` | Python Phase 3 (khai báo trước cũng được) |
| `/modelservice/{everything}` | `model-service:5109/api/{everything}` | Quản lý model AI và bộ ảnh huấn luyện; riêng đường thêm model cho phép file tới 200 MB |
| `/detect/pose/{everything}` | `detection-pose:8001/{everything}` | Detector khung xương — web test `POST /detect` trực tiếp |
| `/ws/alerts` (ws GET) | `alert-service:5102/ws/alerts` | Đường dây nóng cảnh báo (FastAPI WebSocket qua Gateway) |
| `/ws/cameras` (ws GET) | `camera-service:5101/ws/cameras` | Trạng thái camera live (FPS/p50/p95) |
| `/ws/notifications` (ws GET) | `notification-service:5103/ws/notifications` | Chuông/sidebar ảnh 5 |

> Thêm detector mới (fall/ppe/vehicle...) = thêm 1 dòng `/detect/<món>/{everything}` trỏ tới port mới. Không đụng route cũ.

### 6.5 Kiến thức liên quan (đơn giản)
- *CORS preflight (xin phép trước)*: trình duyệt hỏi "server có cho web khác域名 gọi không?" bằng request OPTIONS. Gateway mẫu đã có middleware trả lời riêng — không được xóa.
- *ForwardedHeaders (ghi địa chỉ thật)*: khi qua lễ tân, phải ghi lại IP thật của khách để rate-limit (chống spam login 5 lần/phút của IdentityService) hoạt động đúng.

### 6.6 Cách kiểm tra
- [x] `GET :8888/health` trả `{status: OK, service: ApiGateway}`.
- [x] Login qua Gateway OK; gọi `GET :8888/identityservice/config` bị 404 (đã chặn). Endpoint thật `/identityservice/api/config/latest` cũng bị 404.
- [x] `docs/phase-1-api-gateway.md` giải thích từng lệnh có tác dụng trong `Program.cs` + từng route `ocelot.json` cho người mới.
- [x] `docs/learn/phase-1-api-gateway.md` dẫn từng phần code Gateway tới lệnh verify thực tế.

> Đã kiểm tra ngày 2026-10-11: `dotnet test ApiGateway/ApiGateway.sln` pass 7/7; Compose có 7 container healthy. Route WebSocket/FastAPI mới được khai báo và sẽ kiểm tra tích hợp khi service Python của Phase 2/3 được triển khai.

---

## 7. GIAI ĐOẠN 2 — Module đầu tiên: Người ngồi ở lối đi lại *(Tuần 3-6, trọng tâm)*

**Nói cho người thường hiểu:** làm 1 món mẫu chạy suốt từ camera đến màn hình: camera thấy người ngồi trong ô xanh lối đi → AI khoanh hộp cam + vẽ xương → sổ cảnh báo có dòng mới → bấm vào xem ảnh + clip → giao việc xử lý. Chia 4 bước nhỏ, bước nào cũng demo được.

```
Camera RTSP ──► camera_worker (đọc frame 5-10fps) ──► detection-pose :8001 (YOLO pose)
   │  snapshot + clip lưu đĩa/Mongo
   │  publish Redis analytics:events (event + snapshotUrl + bbox + pose, KHÔNG gửi ảnh thô)
   ▼
alert-service :5102 consumer ──► lưu Postgres ──► WebSocket /ws/alerts ──► Vue bảng + panel + sidebar live
   │  việc cắt clip ──► Redis vision:clip:jobs ──► clip worker ──► cập nhật clipUrl
   ▼
Người trực: Lọc → Xem → Giao việc (Người phụ trách + Lý do) → Đóng/đánh dấu sai
```

Chẻ nhỏ: **2A camera-service → 2B detection-pose → 2C alert-service → 2D Web + notification + system + Docker end-to-end.**

### 7.1 Bước 2A — camera-service (Python): sổ camera + kịch bản

**Nghiệp vụ:** quản lý danh sách Camera (tên, địa điểm, RTSP, trạng thái Hoạt động, FPS, worker), vẽ vùng (polygon lối đi), gán kịch bản "camera này bắt hành vi gì". Chính là bảng Camera ảnh 1 + menu Kịch bản & Camera AI + Địa điểm.

**File sẽ code + để làm gì (Python FastAPI, KHÔNG phải C#):**

```
CameraService/
├── app/main.py                        # App FastAPI: gắn router + GET /health. *FastAPI (khung web Python)*: viết API bằng Python nhanh hơn C#.
├── app/api/routers/                    # HTTP CRUD camera/scenario/place; router chỉ gọi service.
├── app/core/                          # Config, auth và mã hóa RTSP.
├── app/schemas/                       # Pydantic contract chia theo camera/scenario/place.
├── app/services/                      # Nghiệp vụ và transaction.
├── app/infrastructure/db/             # SQLAlchemy model/session/repository/bootstrap.
├── app/infrastructure/identity_client.py # Client kiểm quyền hiện hành.
├── app/realtime/camera_hub.py         # WebSocket FPS/p50/p95 + trạng thái.
├── requirements.txt                   # fastapi, uvicorn, sqlalchemy, redis, pydantic, python-jose...
└── Dockerfile                         # Python 3.11, chạy uvicorn port 5101. RIÊNG 1 Dockerfile.
```

**Kiến thức:** *CRUD (Thêm-Đọc-Sửa-Xóa)*; *Polygon (hàng rào vẽ tay)*: mảng tọa độ `[[x,y],...]` lưu ô xanh ảnh 3; *Reference frame (ảnh nền chuẩn)*: ảnh lúc lối đi trống để so sánh.

**Verify 2A:** tạo camera → gán kịch bản PERSON_SITTING + vẽ polygon → `GET /api/cameras` thấy dòng mới; WebSocket `/ws/cameras` đẩy trạng thái.

### 7.2 Bước 2B — detection-pose (Python): detector MẪU cho mọi model sau

**Nghiệp vụ:** đọc stream Camera 7/8, phát hiện `PERSON_SITTING` trong vùng lối đi, xuất đúng dòng như ảnh 3: hộp cam `#388 PERSON_SITTING`, skeleton, `confidence 88%, posture SITTING, torsoAngleDeg 64.4, hipKneeAngleDeg 65.9, zoneMode ANY, template POSTURE_STATE`.

> Đây là **khuôn mẫu**: sau này làm `detection-ppe`, `detection-vehicle`, `inspection-visual`... đều copy folder này rồi đổi `detector.py` + model + port. `events.py` (khuôn event) GIỮ NGUYÊN để `alert-service` không phải sửa.

**File sẽ code + để làm gì:**

```
DetectionPoseService/
├── app/main.py                  # FastAPI app + GET /health.
├── app/api/routers/             # POST /detect và /streams/start|stop.
├── app/core/                    # Config và auth.
├── app/domain/                  # Event, posture, zone thuần.
├── app/inference/               # Model loader và detector YOLO pose.
├── app/application/             # Detection pipeline và scenario runtime.
├── app/streaming/               # Reader, buffer, manager, preview.
├── app/infrastructure/          # Camera client, Redis publisher, evidence store.
├── app/workers/clip_worker.py   # Cắt clip theo vision:clip:jobs.
├── requirements.txt              # ultralytics, fastapi, uvicorn, opencv-python, redis, numpy...
└── Dockerfile                   # Python 3.11 + model.pt. Nhân bản container = camera_worker-1/2/3 ảnh 1.
```

**Event chuẩn (đã sửa — không còn frameBase64):**
```json
{
  "event": "lv.behavior.detected",
  "cameraId": "cam-07", "behaviorCode": "PERSON_SITTING", "behaviorVersion": "v2",
  "confidence": 0.88, "posture": "SITTING",
  "bbox": [120, 80, 200, 300], "skeleton": [[x, y], "..."],
  "zoneId": "zone-aisle-01", "inZone": true,
  "snapshotUrl": "/evidence/2026-09-27/cam07-174516.jpg",
  "detectedAt": "2026-09-27T17:45:16+07:00",
  "metrics": { "torsoAngleDeg": 64.4, "hipKneeAngleDeg": 65.9, "motionPx": 5 }
}
```

**Kiến thức:** *Pose estimation (đoán xương)*; *Confidence (độ chắc chắn)* 88% nghĩa là AI chắc 88/100; *Dry-run (chạy thử)*: bật chế độ chỉ ghi log không báo động để chỉnh ngưỡng (`behavior:dryrun:jobs` ảnh 1).

**Verify 2B:** `POST /detect` với ảnh mẫu trả bbox PERSON_SITTING; `GET /health` OK; Redis `analytics:events` có event mới khi giơ ảnh người ngồi trước camera test.

### 7.3 Bước 2C — alert-service (Python): sổ cảnh báo + hành động khắc phục + danh mục

**Nghiệp vụ:** nghe event từ Redis (do `detection-pose` hét) → ghi 1 dòng vào Sự kiện & cảnh báo (ảnh 2+3) → đẩy live qua WebSocket → lọc/xem chi tiết/clip → giao việc (Người phụ trách + Lý do) → đóng/đánh dấu sai. Kèm Danh mục hành vi (ảnh 4) version + nhân bản. Seed sẵn `PERSON_SITTING v1/v2`.
> Sau này `detection-ppe/vehicle` gửi event đúng khuôn `events.py` là tự vào sổ — **không sửa alert-service**.

**File sẽ code + để làm gì (Python FastAPI):**

```
AlertService/
├── app/main.py                        # FastAPI app + GET /health.
├── app/routers/alerts.py              # GET /api/alerts (lọc trạng thái/camera/địa điểm/behavior/mức/từ-ngày/đến-ngày/tìm kiếm, 10/trang),
│                                      # GET /{id} (chi tiết + snapshotUrl + clipUrl + metrics), PUT /{id}/assign|acknowledge|close|mark-false.
├── app/routers/behaviors.py           # CRUD Danh mục + POST /{id}/clone (nhân bản) + GET /{id}/history — đúng 3 nút ảnh 4.
├── app/routers/remediations.py        # POST /api/alerts/{id}/remediation (mô tả + người làm + kết quả).
├── app/ws.py                          # WebSocket /ws/alerts: đẩy NewAlert + AlertUpdate + ClipReady (sidebar ảnh 5).
├── app/workers/consumer.py            # *Worker (người trực kho)*: nghe Redis analytics:events → lưu DB.
├── app/workers/clip_result.py         # Nghe kết quả cắt clip → gắn clipUrl.
├── app/schemas.py                     # Pydantic: Alert, BehaviorCategory (Code, NameVi/En, DetectTemplate, Severity, ZoneType, Version, IsActive...), Remediation.
├── app/store.py                       # Postgres schema alert (SQLAlchemy).
├── app/auth.py                        # Verify JWT IdentityService.
├── requirements.txt
└── Dockerfile                         # Uvicorn port 5102.
```

**Kiến thức:** *Phân trang (xé sổ thành trang)* 10/trang như ảnh; *Severity (mức độ)*: Thông tin < Cảnh báo < Nghiêm trọng; *Version (phiên bản)*: mỗi lần đổi tham số sinh v1→v2 để còn đường quay lại, xem lịch sử.

**Verify 2C:** bật worker test → bảng alerts có dòng `Người đang ngồi - Camera 7` mới; mở chi tiết thấy ảnh bbox + thông số; bấm Giao + nhập Lý do → trạng thái đổi + sidebar live nhảy.

### 7.4 Bước 2D — Web Vue + Docker end-to-end (giống ảnh 2→5)

**Nghiệp vụ:** dựng đúng menu + 4 màn của Phase 2: Giám sát camera (lưới live), Sự kiện & cảnh báo (bảng + panel), Danh mục hành vi (bảng version), Tình trạng hệ thống (bảng service + camera + worker + Redis). Kèm dòng quota lưu trữ 30 ngày.

**File sẽ code + để làm gì (theo bố cục Sakai, không dùng views/):**

```
web/src/
├── modules/cameras/pages/CameraMonitor.vue   # Lưới live ảnh 5 (Hàng/Cột, Mượt, Thêm camera) + bảng Camera ảnh 1 (FPS, p50/p95, worker).
├── modules/behavior/pages/BehaviorEvents.vue # Màn ảnh 2+3: bộ lọc + bảng + panel chi tiết + ô Người phụ trách/Giao/Lý do + "Đang cắt clip...".
├── modules/behavior/pages/BehaviorTypes.vue  # Màn ảnh 4: bảng danh mục + Sửa/Lịch sử/Nhân bản + Thêm hành vi.
├── modules/behavior/components/EventDetail.vue# Ảnh bbox + lưới thông số (confidence, posture, góc...).
├── modules/system/pages/SystemHealth.vue      # Màn ảnh 1: bảng Dịch vụ, thẻ CPU/RAM/Đĩa/GPU, Worker, Redis, PLC.
├── modules/remediation/pages/RemediationList.vue # Danh sách việc đã giao/đã xử lý.
├── core/api/*.ts                              # *Axios (người đưa thư)*: gọi API qua Gateway :8888.
├── core/websocket/useWebSocket.ts             # Giữ đường dây nóng /ws/alerts + /ws/cameras.
├── core/auth/*.ts                             # Login JWT, gắn token, guard quyền.
└── router/index.ts                            # Khai báo đúng menu mục 2.
```

**Docker end-to-end (Phase 2):** `docker-compose.yml` chạy: gateway:8888 (C#), identity:5000 (C#), camera-service:5101, alert-service:5102, notification-service:5103, system-service:5108, detection-pose:8001 (+ nhân bản worker), web:3000, postgres, mongo, redis.

**Verify 2D:** mở web → xem lưới camera → gây sự kiện ngồi → sidebar + bảng có dòng mới trong 2s → mở chi tiết thấy ảnh/clip → giao việc OK. Chụp 4 màn đối chiếu ảnh mẫu.

**Tài liệu kèm:** `docs/phase-2-alert-module.md` — kể lại toàn bộ 2A→2D bằng lời đơn giản, mỗi file 1 đoạn "nó là gì + nếu xóa nó thì mất gì".

---

## 8. GIAI ĐOẠN 3 — Thêm detector + Báo cáo *(Tuần 7-10)*

**Nói cho người thường hiểu:** sạp mẫu đã chạy, giờ copy sạp mẫu để bán thêm món: ngã, nằm, không mũ/áo/giày, hút thuốc... + làm bảng điểm (Tổng quan an toàn, Báo cáo thống kê) và điểm danh mặt (FaceID). **Món dùng model mới = copy folder `detection-pose` → đổi model → thêm route, không sửa service cũ. Món dùng lại khung xương (ngã, nằm) = thêm luật vào `detection-pose`.**

### 8.1 Nghiệp vụ + file

- **Thêm hành vi vào `DetectionPoseService/` :8001 (dùng chung model khung xương):** `RESTRICTED_AREA`, `FALL`, `LYING_MOTIONLESS` đã có, ngã và nằm bất động còn đang thử nghiệm; `LYING_WRONG_PLACE` chưa làm.
- **Thêm detector dùng model khác (mỗi cái 1 microservice + 1 Dockerfile + 1 port riêng):**

| Folder mới (copy detection-pose) | Port | Mã | Mức |
|----|------|-----|-----|
| `DetectionPpeService/` | :8013 | `NO_HELMET`, `NO_VEST`, `NO_SHOES`, `SMOKING` | Cảnh báo |
| `RecognitionFaceService/` | :8031 | FaceID (nhận mặt → event `lv.faceid.detected`) | — |

  Mỗi folder giữ nguyên `events.py` (khuôn chung), chỉ đổi `detector.py` + `model.pt` + port. Gateway thêm 1 dòng `/detect/<món>/{everything}` mỗi detector. `alert-service` seed thêm dòng danh mục + version mới qua API đã có (nút Nhân bản/Lịch sử ảnh 4).

- **report-service (:5104, Python):** `app/routers/statistics.py` (đếm theo ngày/camera/mức/behavior cho Tổng quan an toàn + Báo cáo thống kê), `app/routers/faceid.py` (lịch sử FaceID). Query thống kê viết SQL trực tiếp (*nhanh, khỏi qua ORM*).
- **Web thêm:** Tổng quan an toàn (thẻ số + biểu đồ), Báo cáo thống kê (bộ lọc + xuất Excel), Lịch sử FaceID, Nhận dạng nhân viên.

**Verify:** bật 3 camera test 3 detector khác nhau → Tổng quan nhảy số đúng; Báo cáo xuất file được; Danh mục có thêm dòng version mới; tắt container `detection-ppe` thì chỉ mất cảnh báo PPE, các món khác vẫn chạy (chứng minh cắm/rút được).

---

## 9. GIAI ĐOẠN 4 — Quy trình + Ngoại quan + PLC *(Tuần 11-16)*

**Nói cho người thường hiểu:** từ "bắt lỗi người" sang "coi dây chuyền có làm đúng bước không" + "soi sản phẩm có sẹo không" + "điều khiển máy qua PLC". Vẫn quy tắc cũ: mỗi năng lực 1 microservice Python riêng.

- **process-service (:5105, Python):** `app/routers/processes.py` (Thiết kế quy trình: vẽ các bước), `workflows.py` (Giám sát live), `plc.py` (Thiết lập PLC S7-1200/MITSUBISHIFX, hàng đợi `plc:commands`), Kết quả Pattern.
- **inspection-visual (:8021, Python — microservice KIỂM TRA NGOẠI QUAN riêng):** copy khung `detection-pose`, đổi `detector.py` thành soi xước/móp/lệch màu → trả Pass/Fail + ảnh annotated; `inspection-service` (:5106) giữ kết quả + Mẫu Pattern (ảnh chuẩn).
- **recognition-pattern (:8032):** đối chiếu ảnh thực tế với mẫu.
- **detection-vehicle (:8014):** nhận diện phương tiện + biển số (microservice riêng, cắm khi cần).
- **Nền tảng phân tích AI + dry-run:** màn cấu hình model/ngưỡng + nút chạy thử (`behavior:dryrun:jobs`) trước khi bật báo động thật.
- **Web:** thêm Giám sát quy trình, Kết quả Pattern, Thiết kế quy trình, Thiết bị PLC, Camera/Địa điểm, Mẫu Pattern, Nền tảng phân tích AI.

**Verify:** dựng 1 quy trình 3 bước giả → cố tình làm sai bước 2 → có violation + lệnh PLC log trong `plc:commands`; chụp 1 sản phẩm lỗi → `inspection-visual` ra Fail + ảnh khoanh lỗi; tắt `inspection-visual` thì quy trình + hành vi vẫn chạy.

---

## 10. GIAI ĐOẠN 5 — Vận hành & Production *(Tuần 17-20)*

**Nói cho người thường hiểu:** hardening = "gia cố nhà trước bão": test, bảo mật, chạy thật, có bảng đồng hồ (ảnh 1+5) để trực.

- Chuẩn hóa **Tình trạng hệ thống** (ảnh 1+5): API `/system/health` gom trạng thái service + CPU/RAM/Đĩa/GPU/nhiệt độ + FPS/p50/p95 + Redis + PLC; ngưỡng cảnh báo (`110000/150000`...) thì đỏ chữ.
- CI/CD GitHub Actions (build + test + đóng docker), test đơn vị + tích hợp mỗi service.
- Lưu trữ minh chứng 30 ngày + job dọn + cảnh báo dung lượng (dòng quota ảnh 2).
- Phân quyền theo menu (Ai được xem Camera? Ai được Sửa danh mục?), Nhật ký thao tác, Trung tâm hướng dẫn.
- Monitoring Prometheus + Grafana (Gateway đã có route `/grafana` mẫu — tái dùng), load test 10 camera.

---

## 11. Bảng port + message contract (chốt: C# 5000/8888, Python 51xx/80xx)

| Nhóm | Service (folder) | Port | Ngôn ngữ | Ghi chú |
|------|-----------------|------|----------|---------|
| Cổng | ApiGateway | 8888 | C# | Cổng duy nhất |
| Auth | IdentityService | 5000 | C# | Có sẵn, giữ nguyên |
| Nghiệp vụ Python | camera-service | 5101 | Python | Camera + kịch bản + vùng |
| Nghiệp vụ Python | alert-service | 5102 | Python | Cảnh báo + danh mục + khắc phục |
| Nghiệp vụ Python | notification-service | 5103 | Python | Chuông + sidebar live |
| Nghiệp vụ Python | report-service | 5104 | Python | Thống kê + FaceID lịch sử |
| Nghiệp vụ Python | process-service | 5105 | Python | Quy trình + PLC |
| Nghiệp vụ Python | inspection-service | 5106 | Python | Giữ kết quả ngoại quan |
| Nghiệp vụ Python | faceid-service | 5107 | Python | Nhân sự mặt |
| Nghiệp vụ Python | system-service | 5108 | Python | /system/health (ảnh 1+5) |
| Nghiệp vụ Python | model-service | 5109 | Python | Các bản model AI, bộ ảnh huấn luyện |
| Detector Python | detection-pose | 8001 | Python | Khung xương: ngồi, vùng cấm, ngã, nằm bất động (Phase 2 mẫu) |
| Detector Python | detection-ppe | 8013 | Python | Mũ/áo/giày/thuốc |
| Detector Python | detection-vehicle | 8014 | Python | Phương tiện + biển số |
| Detector Python | inspection-visual | 8021 | Python | NGOẠI QUAN (xước/móp/màu) |
| Detector Python | recognition-face | 8031 | Python | Nhận mặt |
| Detector Python | recognition-pattern | 8032 | Python | Đối chiếu mẫu |
| Hạ tầng | PostgreSQL / MongoDB / Redis / RabbitMQ | 5432 / 27017 / 6379 / 5672+15672 | — | Sổ + kho ảnh + băng chuyền |
| Web | Vue | 3000 (dev) | Vue | Sakai |

> Quy tắc đặt port để khỏi loạn: nghiệp vụ Python `51xx`, detector AI `80xx`, C# giữ `5000/8888`. Thêm microservice mới = lấy số tiếp theo, thêm 1 dòng route Gateway.

| Kênh | Event key | Ai hét → Ai nghe | Chứa gì (khuôn chung `events.py`, nhỏ gọn) |
|------|-----------|------------------|---------------------------------------------|
| Redis `analytics:events` | `lv.behavior.detected` | mọi `detection-*` → `alert-service` | cameraId, behaviorCode+Version, confidence, bbox, skeleton, zoneId, snapshotUrl, detectedAt, metrics |
| Redis `analytics:events` | `lv.inspection.result` | `inspection-visual` → `inspection-service` + `alert-service` | cameraId, Pass/Fail, defectType, bbox, snapshotUrl |
| Redis `analytics:events` | `lv.faceid.detected` | `recognition-face` → `faceid-service` | cameraId, employeeId, confidence, snapshotUrl |
| Redis `vision:clip:jobs` / kết quả | `lv.clip.requested/done` | alert ↔ clip worker | cameraId, time range → clipUrl |
| Redis `behavior:dryrun:jobs` | `lv.dryrun.requested` | Web → detector | Chạy thử không báo động |
| Redis `plc:commands` | `lv.plc.command` | `process-service` → PLC connector | Lệnh máy |
| Redis/RabbitMQ | `lv.alert.created/acknowledged` | `alert-service` → `notification-service` | Đẩy chuông |

---

## 12. Tài liệu sẽ tạo dần (mỗi file dạy lại 1 giai đoạn bằng lời đơn giản)

- Mỗi giai đoạn code phải cập nhật bài học tương ứng trong `docs/learn/` **cùng lượt triển khai**: sáu mục cố định ở đầu roadmap, dẫn tới file/đoạn code thật và lệnh verify đã chạy. [Bắt đầu đọc](learn.md) · [Mục lục bài học](learn/README.md).
- `docs/learn/phase-0-foundation.md` — đọc Compose, Dockerfile, Identity startup, env, health và login.
- `docs/phase-1-api-gateway.md` — từng dòng `Program.cs`, từng route `ocelot.json` là gì.
- `docs/phase-2-alert-module.md` — toàn bộ 2A→2D, mỗi file 1 đoạn + ảnh chụp màn hình.
- `docs/phase-3-safety-behaviors.md` — thêm từng hành vi + báo cáo.
- `docs/phase-4-process-inspection.md` — quy trình + PLC + ngoại quan + pattern.
- `docs/ARCHITECTURE.md`, `docs/API-CONTRACT.md`, `docs/DATABASE-SCHEMA.md`, `docs/AI-ENGINE-GUIDE.md`, `docs/VUE-FRONTEND-GUIDE.md`, `docs/OPERATIONS.md` (trực hệ thống theo ảnh 1+5).

---

## 13. Checklist tổng (tick dần)

- [x] IdentityService C# có sẵn (JWT, RBAC, RateLimiter, health live/ready) — giữ nguyên.
- [x] Phase 0: compose dev + `.env.example` + ARCHITECTURE + API-CONTRACT (khuôn event chung) + `docs/learn/phase-0-foundation.md` + login OK (2026-10-11).
- [x] Phase 1: ApiGateway C# (Program.cs, ocelot route Python 51xx/80xx, chặn /config, /health) + `phase-1` doc. Route Python chờ service ở các phase sau để test end to end.
- [x] Phase 2A: `CameraService/` Python (camera + scenario + polygon + ws trạng thái). Đã kiểm tra qua Gateway; RTSP worker thuộc 2B.
- [x] Phase 2B: `DetectionPoseService/` Python (detector MẪU + zone + snapshot + Redis event + clip). Đã kiểm Docker, ảnh mẫu và RTSP test 5 fps qua Gateway/Redis; còn đánh giá độ chính xác trên dữ liệu site và xét giấy phép Ultralytics trước triển khai thực tế.
- [x] Phase 2C: `AlertService/` Python (consumer + filter + detail + assign + remediation + behaviors version/clone). Đã kiểm tích hợp qua Gateway/Redis/WS; tham số danh mục chưa tự điều chỉnh detector, cần hiệu chỉnh tại site.
- [ ] Phase 2D: Web 4 màn + notification + system + docker end-to-end + `phase-2` doc + ảnh đối chiếu giao diện mục tiêu.
- [ ] Phase 3: thêm luật ngã/nằm vào `detection-pose` + copy detector → ppe/face + `report-service` + Tổng quan/Báo cáo/FaceID. Test rút `detection-ppe` không sập.
  - [x] `ReportService/` + Tổng quan an toàn + Báo cáo thống kê/XLSX; kiểm qua Gateway và đối chiếu AlertService (2026-10-15).
  - [ ] Vùng cấm, ngã, nằm bất động trong `DetectionPoseService/`: đã viết và chạy được (2026-12-24); còn thử ngã, nằm và người đi trong bóng tối tại phòng thật. `LYING_WRONG_PLACE` chưa làm.
  - [ ] Detector PPE, FaceID và thử ba camera; cần model/dữ liệu thật và hợp đồng nhiều worker trên một camera.
  - [ ] `ModelService/` + trang Model AI: đã viết và đưa lên (2026-12-24); chưa service nhận diện nào lấy model từ đây.
  - [ ] Bộ ảnh huấn luyện: thêm ảnh và video, AI khoanh sẵn, sửa nhãn, chốt bản, chấm model. Đã viết và đưa lên (2026-12-25).
  - [ ] Huấn luyện model trên hệ thống và nhập bộ ảnh có nhãn sẵn: đã viết và đưa lên (2026-12-25), máy huấn luyện để tắt. Chưa có lần học thật nào chạy hết, vì laptop không đủ sức; chờ máy có card đồ họa mạnh hơn.
- [ ] Phase 4: `process-service` + PLC + `inspection-visual` (ngoại quan riêng) + `recognition-pattern` + `detection-vehicle` + dry-run.
- [ ] Phase 5: `system-service` full + quota 30 ngày + phân quyền + CI/CD + monitoring.
