# Kế hoạch nâng cấp luồng phân tích video

- **Trạng thái:** chờ duyệt, chưa sửa code
- **Ngày lập:** 2026-12-23
- **Ticket:** chưa có
- **Tham khảo:** tài liệu "Kiến trúc biên QOVA" (cập nhật 29/10/2026), [ROADMAP](../../docs/ROADMAP.md), [API-CONTRACT](../../docs/API-CONTRACT.md)

## Mục tiêu

1. Một người ngồi một lần tạo **một** cảnh báo, không phải một cảnh báo mỗi 5 giây.
2. AI luôn phân tích hình mới nhất, giờ ghi trên cảnh báo là giờ của khung hình.
3. Máy khởi động lại thì việc giám sát tự chạy tiếp.
4. Clip minh chứng xem được trên trình duyệt và không bị mất.
5. Thêm hành vi mới không phải kéo camera và chạy mô hình pose thêm lần nữa.
6. Luồng xử lý đi theo kiến trúc QOVA, để sau này chuyển phần AI xuống Jetson mà không phải viết lại hệ thống.

## Vấn đề tìm thấy

Mức chắc chắn: **Code** = đọc thấy rõ trong code. **Cần đo** = suy ra từ code, bước 1.1 sẽ xác nhận.

| # | Vấn đề | Ở đâu | Mức |
|---|---|---|---|
| V1 | Người ngồi liên tục sinh sự kiện mỗi 5 giây; mỗi sự kiện thành một cảnh báo. 10 phút có thể tới khoảng 120 cảnh báo cho mỗi người trong vùng | `streaming/reader.py`, `workers/consumer.py` | Code |
| V2 | Chỉ một khung hình nhận nhầm là đủ báo động | `application/detection_pipeline.py` | Code |
| V3 | Đọc camera, chạy AI, gọi HTTP báo trạng thái chung một luồng. AI chậm hơn camera thì hình có thể trễ dồn | `streaming/reader.py` | Cần đo |
| V4 | `detectedAt` lấy giờ sau khi AI chạy xong, không phải giờ của khung hình, nên clip có thể lệch | `application/detection_pipeline.py` | Code |
| V5 | Detector khởi động lại thì không camera nào tự chạy lại, phải bấm tay | `main.py`, `streaming/manager.py` | Code |
| V6 | `is_active` bị worker ghi đè theo tình trạng kết nối, nên hệ thống không nhớ người dùng muốn camera chạy hay dừng | `camera_service.update_status` | Code |
| V7 | Clip ghi bằng codec `mp4v`; trình duyệt thường không phát được. Test chỉ kiểm phần đầu file nên không phát hiện | `workers/clip_worker.py` | Cần đo |
| V8 | Việc cắt clip bị mất khi khởi động lại hoặc gặp lỗi, cảnh báo kẹt ở "Đang cắt clip" | `workers/clip_worker.py` (con trỏ `$`) | Code |
| V9 | Nếu copy service để làm detector thứ hai, bản không giữ camera trả `clipUrl: null` và có thể ghi đè clip đúng | `clip_worker.py`, `clip_result.py` | Code |
| V10 | Chưa xóa minh chứng cũ (`cleanupEnabled: false`), ổ đĩa sẽ đầy dần | `SystemService/app/main.py` | Code |
| V11 | Vùng lưu theo pixel, không kèm độ phân giải; đổi luồng camera là lệch vùng | `ScenarioWrite` | Code |
| V12 | Web xin ảnh JPEG tối đa 10 lần/giây cho mỗi camera, mỗi lần đều hỏi lại IdentityService. Detector vẽ và nén ảnh xem trước cả khi không có ai xem | `CameraMonitor.vue`, `streaming/reader.py`, `core/auth.py` | Code |
| V13 | Chưa có số đo độ chính xác nào trên video thật. Mọi ngưỡng hiện tại đều là đoán | cả hệ thống | Code |
| V14 | Luật ngồi phụ thuộc hướng quay của người (xem "Review computer vision") | `domain/posture.py` | Mô phỏng |
| V15 | Không thấy mắt cá chân thì trả `OTHER`, giống hệt "không ngồi" | `domain/posture.py` | Code |
| V16 | Vùng vẽ trên sàn nhưng vị trí người tính theo hông, nên lệch ra xa camera | `inference/detector.py` | Mô phỏng |
| V17 | Ảnh 1080p bị thu còn 416 px, dùng mô hình nhỏ nhất. Người ở xa còn quá ít điểm ảnh để thấy khớp | `core/config.py`, `Dockerfile` | Cần đo |

## Review computer vision

Mô phỏng ngày 2026-12-23: bộ xương 3D đơn giản, chiếu qua camera ở 3 vị trí (cao 2,5–3 m, cách 3–8 m) và 13 hướng quay, đưa vào đúng hàm `posture_metrics` của dự án. Giả định khớp xương được nhận **hoàn hảo**, nên thực tế sẽ kém hơn. Đây không thay cho đo trên video thật.

| Tư thế | Báo "ngồi" | Nhận xét |
|---|---|---|
| Ngồi ghế | 33/39 | Bỏ sót khi quay mặt thẳng vào camera. Dự án đã gặp đúng lỗi này với ảnh `seated-worker-frontal.png` (ghi trong `docs/learn/phase-2b-detection-sitting.md`) |
| Ngồi bệt duỗi chân | 0/39 | Bỏ sót hoàn toàn |
| Ngồi xổm | 37/39 | Tính là ngồi. Đúng hay sai tùy nghiệp vụ, xem Q6 |
| Đứng, cúi nhặt đồ | 0/78 | Đúng |
| Ngồi ghế, bị che cổ chân | Không nhận ra | |

- **Lệch vị trí:** điểm hông chiếu xuống sàn lệch khoảng 0,5 m (camera cao 3 m, cách 3 m) tới 1,8 m (cao 2,5 m, cách 8 m).
- **Theo dõi người đi ngang** (1,4 m/s, rộng 0,5 m): độ chồng giữa hai khung liên tiếp chỉ 0,28 ở 5 fps, 0,56 ở 10 fps. Chỉ dựa vào độ chồng thì dễ mất dấu ở 5 fps.
- **Kích thước người cao 1,7 m** (ống kính tiêu cự 1400 px): cách 8 m còn 64 px ở cỡ 416, 99 px ở cỡ 640.

## Đối chiếu với luồng QOVA

### Luồng đích

```text
Camera ──1 kết nối──► Cổng video ──► Đọc, giữ khung mới nhất ──► AI pose ──► Theo dõi người
                          │                                                      │
                          ├──► Ghi hình 1 giờ ──► Cắt clip                 Luật theo vùng
                          │                          │                 (ngồi, vào vùng cấm...)
                          └──► Web xem trực tiếp     │                           │
                                                     └──────► AlertService ◄── Sự kiện
                                                                   │
                                                        Thông báo, báo cáo, web
```

### Từng bước

| Luồng QOVA | LV-Vision hiện nay | Áp dụng | Bước |
|---|---|---|---|
| Gateway kéo mỗi camera một lần | Mỗi detector tự kéo | Lấy | 3.1, 3.2 |
| `gateway-control` đồng bộ danh sách camera | Chưa có | Lấy, đặt trong CameraService | 3.2 |
| Giữ khung mới nhất, đếm khung bỏ | Đọc và AI chung một luồng | Lấy | 1.2 |
| Giải mã bằng NVDEC, thu nhỏ bằng VIC | Giải mã bằng CPU | Chỉ có trên Jetson | 5.3 |
| Hai ngăn chạy chồng CPU–GPU | Làm tuần tự, chỉ có CPU | Để khi có GPU: trên CPU các khâu tranh nhau cùng số nhân | 5.3 |
| Mô hình 1a, chỉ khung người | YOLO11n-pose có khớp xương | **Giữ mô hình pose**, học cách tăng tốc | 4.4, 5.2 |
| Ngưỡng 0,40 / 0,50 / 0,15 | Một ngưỡng 0,40 | Lấy cách làm, **không lấy con số**: chúng chỉnh cho mô hình 1a | 1.3, 1.7 |
| Theo dõi người | Chưa có | Lấy | 1.3 |
| Sự kiện xuất hiện, di chuyển, rời đi | Báo lặp mỗi 5 giây | Lấy ý, gộp thành lượt | 1.4 |
| Luật vùng cấm, đếm, lưu lại | Chỉ có luật ngồi | Lấy vùng cấm và lưu lại; đếm để sau | 1.4, 4.3 |
| Luồng xem `ai/<camera>` qua WebRTC | Ảnh JPEG liên tục | Lấy WebRTC, trình duyệt tự vẽ khung | 3.4 |
| `/v1/health` có khung vào, bỏ, nối lại, thời gian từng bước | Chỉ có FPS, p50, p95 | Lấy | 1.2 |
| Tự áp dụng cấu hình khi thay đổi | Web phải dừng rồi bật lại worker | Lấy | 2.2 |
| Tự chạy lại, nhớ vị trí sự kiện | Mất camera và việc cắt clip | Lấy | 1.5, 2.1, 2.2 |
| Tự xóa dữ liệu cũ (7 ngày) | Chưa có | Lấy, dùng 30 ngày theo ROADMAP | 2.3 |
| `edge.yaml` là cấu hình gốc | CameraService + PostgreSQL | Không lấy; trên Jetson chỉ là bản sao | 5.3 |
| Trang web và `logic` riêng | Web, AlertService | Không lấy vì trùng | |
| Gửi cảnh báo qua email/Zalo | NotificationService chỉ báo trong web | Để sau, cần chọn kênh và tài khoản gửi | Chưa xác định |

## Các giai đoạn

Thứ tự ưu tiên: sửa sai trước, thêm hạ tầng sau. Mỗi giai đoạn dùng được độc lập.
Kích cỡ: S = 1–2 file, M = 3–5 file.

### Giai đoạn 1: Cảnh báo đúng, không lặp

**Đạt khi:** chạy luồng RTSP mẫu có người ngồi 5 phút chỉ có 1 cảnh báo, và clip của nó phát được trong Chrome.

#### 1.1 Đo mốc hiện tại (S)
- Đếm cảnh báo trong 5 phút với luồng mẫu; ghi độ trễ khung hình; mở một clip bằng Chrome.
- Ghi kết quả vào mục "Số đo" cuối file này.
- Kiểm tra: `python DetectionSittingService/tests/verify_phase2b_rtsp.py`
- Blocked by: không

#### 1.2 Tách luồng đọc camera (M)
- Một luồng chỉ đọc và giữ **khung mới nhất kèm giờ đọc**; luồng khác chạy AI. Khung bị bỏ được đếm là `dropped`.
- `detectedAt` lấy theo giờ của khung hình. Báo trạng thái qua HTTP chạy ngoài luồng AI.
- Theo mẫu `/v1/health` của QOVA, `GET /streams` trả thêm: khung vào, đã phân tích, bỏ, số lần nối lại, thời gian từng bước.
- Tiêu chí: giả lập AI mất 500 ms với camera 25 fps, tuổi khung hình đưa vào AI luôn dưới 200 ms.
- File: `streaming/reader.py`, `streaming/latest_frame.py` (mới), `application/detection_pipeline.py`, `tests/test_latest_frame.py` (mới)
- Kiểm tra: `python -m unittest discover -s DetectionSittingService/tests -p "test_*.py"`
- Blocked by: 1.1

#### 1.3 Theo dõi người (S)
- Gắn số cho từng người trong từng camera. Nối bằng độ chồng **sau khi dự đoán vị trí theo vận tốc**, kèm khoảng cách tâm khi người đi nhanh.
- Hai ngưỡng như ByteTrack; 0,5 và 0,15 chỉ là mức khởi đầu, chỉnh lại ở 1.7. Hộp điểm thấp không được dùng để xét tư thế.
- Tiêu chí: người đi ngang 1,4 m/s ở 5 fps và hai người đi cắt nhau vẫn giữ đúng số.
- Mất hình tối đa 3 giây vẫn là cùng một người.
- Hộp dưới 0,4 chỉ dùng để theo dõi, không hiện trong `/detect` và ảnh xem trước.
- File: `domain/tracker.py` (mới, Python thuần), `inference/model_loader.py`, `inference/detector.py`, `tests/test_tracker.py` (mới)
- Kiểm tra: lệnh unittest ở 1.2
- Blocked by: 1.1

#### 1.4 Gộp thành "lượt ngồi" (M)
- Ba trạng thái: ngồi, không ngồi, **không rõ** (thiếu khớp). "Không rõ" không làm kết thúc lượt.
- Báo khi ngồi trong vùng ở ít nhất 70% số khung thấy rõ trong 10 giây, để tư thế chập chờn không làm đếm lại. Mỗi người, mỗi vùng, mỗi lượt có 1 sự kiện; còn ngồi thì nhắc lại sau 10 phút. Lượt kết thúc khi không ngồi quá 5 giây.
- Nếu mất dấu rồi hiện số mới ở gần đúng chỗ cũ trong 30 giây thì nối tiếp lượt cũ.
- Thêm `trackId`, `episodeId`, `dwellSec` vào `metrics`. Khuôn sự kiện và AlertService giữ nguyên; panel chi tiết tự hiện các số này.
- Tiêu chí: mô phỏng ngồi 9 phút ra 1 sự kiện, 21 phút ra 3 sự kiện; một khung nhận nhầm ra 0 sự kiện.
- File: `domain/episode.py` (mới), `domain/posture.py`, `streaming/reader.py`, `application/detection_pipeline.py`, `core/config.py`, `tests/test_episode.py` (mới)
- Kiểm tra: lệnh unittest ở 1.2, sau đó `python NotificationService/tests/verify_phase2d.py`
- Blocked by: 1.2, 1.3

#### 1.5 Clip xem được và không bị mất (S)
- Ghi clip H.264 bằng FFmpeg. Nhớ vị trí đã xử lý trong Redis thay cho `$`. Lỗi vẫn trả `lv.clip.done` với `clipUrl: null`.
- Tiêu chí: `ffprobe` báo `h264`; khởi động lại giữa chừng không còn cảnh báo kẹt "Đang cắt clip".
- File: `workers/clip_worker.py`, `Dockerfile`, `tests/verify_phase2b_rtsp.py`
- Kiểm tra: `python DetectionSittingService/tests/verify_phase2b_rtsp.py`
- Blocked by: 1.1

**Điểm dừng:** bạn thử với camera thật và quay video cho Giai đoạn 1B. Đây cũng là phần còn thiếu để đóng Phase 2D trong ROADMAP.

### Giai đoạn 1B: Đo và nâng độ chính xác

**Đạt khi:** trên bộ kiểm tra đã khóa, đạt mục tiêu ở Q8.

#### 1.6 Bộ video đánh giá và công cụ chấm (M)
- **Video có nhãn:** ít nhất 60 lượt ngồi từ 2 camera trở lên, đủ hướng quay, xa gần, sáng tối, bị che; kèm ngồi xổm, cúi, đi ngang, ngồi sát ngoài vùng. Nhãn là giờ bắt đầu, giờ kết thúc và vùng.
- **Video thường ngày:** ít nhất một ca 8 giờ mỗi camera để đếm báo sai. Vài chục phút không đủ để biết mỗi ngày báo sai mấy lần.
- **Công cụ:** chạy mô hình một lần, lưu khớp xương ra file, rồi chấm lại luật và bộ theo dõi trong vài giây. Báo số bắt được, bỏ sót, báo sai, báo trùng, đổi số người. Chia video thành phần để chỉnh và phần khóa để kiểm tra, không trộn cùng camera cùng ngày.
- Video có hình người: lưu ngoài git, giới hạn người xem, báo cho người được quay.
- File: `DetectionSittingService/tools/evaluate.py` (mới), `tests/test_evaluate.py` (mới), `.gitignore`
- Kiểm tra: `python DetectionSittingService/tools/evaluate.py --help` và lệnh unittest ở 1.2
- Blocked by: 1.4, có video

#### 1.7 Chọn mô hình, cỡ ảnh và ngưỡng (S)
- So YOLO pose cỡ n và s, ở 416, 640 và 960, trên cùng bộ video: độ chính xác, thời gian mỗi khung, khoảng cách xa nhất còn dùng được.
- Chọn cấu hình nhẹ nhất đạt mục tiêu, rồi chỉnh ngưỡng của 1.3 và 1.4 trên phần để chỉnh.
- File: `core/config.py`, `docker-compose.dev.yml`, `Dockerfile`
- Kiểm tra: công cụ ở 1.6
- Blocked by: 1.6

#### 1.8 Sửa luật ngồi và vị trí trong vùng (M)
- Người quay mặt vào camera: thêm dấu hiệu tỉ lệ đùi so với thân và cẳng chân, vì góc 2D không còn đáng tin.
- Bị che cổ chân: xét bằng vai, hông, gối với độ tin cậy thấp hơn.
- Tiêu chí: ảnh `seated-worker-frontal.png` được nhận là ngồi, và kết quả trên bộ khóa ở 1.6 đạt Q8.
- Vị trí tính theo điểm chạm sàn (cổ chân); không thấy thì ước lượng từ đáy khung. Người bị cắt ở mép ảnh được đánh dấu.
- Nếu luật hình học vẫn không đạt, thay bằng bộ phân loại nhỏ học từ chuỗi khớp xương, dữ liệu lấy từ 1.6.
- Đổi vị trí xét vùng có thể làm vùng cũ cần vẽ lại; so trước và sau trên từng camera.
- File: `domain/posture.py`, `inference/detector.py`, `tests/test_geometry.py`
- Kiểm tra: lệnh unittest ở 1.2, sau đó công cụ ở 1.6
- Blocked by: 1.7, Q6

### Giai đoạn 2: Tự chạy lại, không đầy ổ đĩa

**Đạt khi:** `docker compose restart detection-sitting` xong, camera đang giám sát tự chạy lại trong 30 giây.

#### 2.1 Nhớ ý định của người dùng (M)
- Thêm cột `monitoring_enabled` (mặc định `false`), tách khỏi `is_active`. Bấm Bắt đầu/Dừng sẽ cập nhật cột này. API web giữ nguyên.
- File: CameraService `db/models.py`, `db/bootstrap.py`, `services/camera_service.py`, `routers/cameras.py`; detector `infrastructure/camera_client.py`
- Kiểm tra: `python CameraService/tests/verify_phase2a.py`
- Blocked by: 1.4

#### 2.2 Detector tự đồng bộ (M)
- Mỗi 10 giây so danh sách camera cần chạy với camera đang chạy; chỉ khởi động lại camera có cấu hình thay đổi.
- CameraService tạm lỗi thì camera đang chạy vẫn tiếp tục.
- File: `streaming/manager.py`, `streaming/reconciler.py` (mới), `main.py`, `tests/test_reconciler.py` (mới)
- Kiểm tra: lệnh unittest ở 1.2, rồi khởi động lại container
- Blocked by: 2.1

#### 2.3 Dọn minh chứng cũ (S)
- Xóa ảnh và clip quá 30 ngày. Mặc định **chỉ liệt kê**, bật xóa thật bằng biến môi trường sau khi bạn xem danh sách.
- Màn sức khỏe hiện đúng trạng thái dọn dẹp.
- File: `workers/retention.py` (mới), `main.py`, `SystemService/app/main.py`, `tests/test_retention.py` (mới)
- Kiểm tra: lệnh unittest ở 1.2
- Blocked by: không

#### 2.4 Chạy test tự động trên GitHub (S)
- Chạy unit test Python, test .NET và build web ở mỗi lần push.
- File: `.github/workflows/test.yml` (mới)
- Blocked by: 1.4

### Giai đoạn 3: Cổng video dùng chung (MediaMTX)

**Đạt khi:** hai chương trình cùng xem một camera nhưng camera chỉ thấy một kết nối, và clip lấy từ bản ghi gốc.

#### 3.1 Thử trước (S)
Tài liệu MediaMTX xác nhận có ghi hình, tự xóa bản ghi, tải clip theo giờ (`/get?path=&start=&duration=`) và xác thực qua HTTP. Các điểm **chưa xác nhận**, phải thử với phiên bản được ghim:
- nhiều người xem có dùng chung một kết nối camera không;
- thêm, sửa, xóa camera qua API và có còn sau khi khởi động lại không;
- tải được clip từ đoạn đang ghi dở không;
- video có được giữ nguyên, không nén lại không.

Một điểm không đạt thì dừng và xem lại Giai đoạn 3. Blocked by: 1.5

#### 3.2 CameraService quản lý cổng video (M)
- CameraService đưa danh sách camera vào cổng và trả địa chỉ của cổng trong `/runtime`. Detector không phải đổi code và không còn nhận mật khẩu camera.
- Biến `VIDEO_GATEWAY_URL` để trống thì quay về cách cũ.
- File: CameraService `infrastructure/video_gateway.py` (mới), `services/camera_service.py`, `core/config.py`, `main.py`; `docker-compose.dev.yml`
- Kiểm tra: `verify_phase2a.py` và `verify_phase2b_rtsp.py`
- Blocked by: 2.2, 3.1

#### 3.3 Cắt clip từ bản ghi (M)
- Giữ bản ghi 1 giờ. Ước tính khoảng 1,8 GB mỗi camera nếu luồng 4 Mbit/s. Clip mượt theo fps gốc và không mất khi detector khởi động lại.
- Bỏ bộ đệm 30 giây ảnh JPEG trong RAM.
- Kiểm đồng hồ: lệch giữa giờ sự kiện và giờ bản ghi dưới 1 giây, để clip đúng lúc vi phạm.
- Chỉ một nơi cắt clip cho mọi detector (sửa V9).
- File: `workers/clip_worker.py`, `streaming/buffer.py`, `streaming/reader.py`, `docker-compose.dev.yml`
- Kiểm tra: `python NotificationService/tests/verify_phase2d.py`
- Blocked by: 3.2

#### 3.4 Xem trực tiếp bằng WebRTC (M)
- Web xem video gốc qua cổng; trình duyệt vẽ khung người, xương và vùng lên trên. QOVA nén lại video bằng NVENC, còn máy chủ hiện tại dùng CPU nên cách này nhẹ hơn.
- Camera H.265 mà trình duyệt không phát được thì dùng lại ảnh JPEG. JPEG chỉ được tạo khi có người xem.
- Người không có quyền `Camera.Read` không xem được luồng.
- Rủi ro cần thử trước: khung vẽ có thể lệch vài khung so với video.
- File: `CameraMonitor.vue`, `web/src/core/video/` (mới), CameraService `api/routers/` (xác thực luồng), detector `streaming/reader.py`, `docker-compose.dev.yml`
- Kiểm tra: `npm.cmd --prefix web run build`, rồi mở màn Giám sát camera
- Blocked by: 3.2

### Giai đoạn 4: Một mô hình pose, nhiều hành vi

**Đạt khi:** có thêm hành vi "vào vùng cấm" mà không thêm mô hình, và số khung AI xử lý mỗi giây tăng so với số đo ở 1.1.

#### 4.1 Tách luật khỏi mô hình (M)
- Chạy pose một lần mỗi khung, rồi đưa cho từng luật (ngồi, sau này là ngã và nằm). Luật ngồi cho kết quả như trước.
- File: `domain/rules/` (mới), `application/detection_pipeline.py`, `application/scenario_runtime.py`, `streaming/reader.py`, test
- Kiểm tra: lệnh unittest ở 1.2 và công cụ ở 1.6
- Blocked by: 1.8

#### 4.2 Trạng thái theo từng detector (M)
- Một camera ghi được FPS và worker của nhiều detector, để sau này thêm PPE.
- File: CameraService `db/models.py`, `schemas/camera.py`, `services/camera_service.py`; `CameraMonitor.vue`
- Kiểm tra: `python CameraService/tests/verify_phase2a.py`
- Blocked by: 2.1

#### 4.3 Hành vi "vào vùng cấm" (M)
- Lấy từ luật `forbidden` và `dwell` của QOVA: người đứng trong vùng quá số giây đã đặt thì báo. Mô hình pose đã có khung người nên không cần mô hình mới.
- Vị trí tính theo điểm chạm sàn đã làm ở 1.8, vì một người đứng ngoài vẫn có thể có thân trên nằm trong vùng trên ảnh.
- Bổ sung video đi qua vùng vào bộ đánh giá.
- Hiện trong Kịch bản & Camera AI như hành vi ngồi.
- File: `domain/rules/` (thêm một file), CameraService `services/scenario_service.py`, AlertService `store.py` (danh mục), test
- Kiểm tra: lệnh unittest ở 1.2 và `python CameraService/tests/verify_phase2a.py`
- Blocked by: 4.1

#### 4.4 Tăng tốc AI (S)
- Thử mô hình pose dạng ONNX hoặc OpenVINO trên CPU, TensorRT nếu máy có GPU NVIDIA. Chỉ đổi khi nhanh hơn và không kém trên bộ kiểm tra ở 1.6.
- Thu nhỏ ảnh trước khi vẽ và nén ảnh xem trước.
- File: `inference/model_loader.py`, `streaming/reader.py`, `core/config.py`, `Dockerfile`
- Kiểm tra: `verify_phase2b.py`, `verify_phase2b_rtsp.py`, so với mục Số đo
- Blocked by: 4.1

### Giai đoạn 5: Jetson (chỉ làm khi có thiết bị)

**Đạt khi:** rút mạng máy chủ 10 phút, Jetson vẫn giám sát và gửi bù đủ cảnh báo khi có mạng lại.

#### 5.1 Vùng không phụ thuộc độ phân giải (M)
- Lưu thêm kích thước ảnh lúc vẽ vùng; detector tự quy đổi. Vùng cũ chưa có kích thước vẫn chạy như hiện nay.
- File: CameraService `db/models.py`, `db/bootstrap.py`, `schemas/scenario.py`; `domain/zone.py`; `ScenarioManager.vue`
- Blocked by: không

#### 5.2 Đo mô hình pose trên Nano (S)
- Dựng YOLO pose bằng TensorRT, đo tốc độ và so kết quả với máy chủ bằng bộ kiểm tra ở 1.6.
- Làm tiếp khi đạt ít nhất 5 fps mỗi camera và không bỏ sót nhiều hơn máy chủ. Không đạt thì dừng.
- Blocked by: 4.1, 5.1, có Jetson

#### 5.3 Tác nhân biên (chia nhỏ khi tới lượt)
Dùng lại các phần đã làm ở Giai đoạn 1–4, thay phần đọc hình và chạy AI:

```text
Trên Jetson:  Cổng video → NVDEC → VIC → GPU (pose TensorRT) → Theo dõi → Luật → Hàng chờ trên đĩa
Về máy chủ:   Hàng chờ ──HTTPS──► API nhận sự kiện + ảnh + clip ──► AlertService
Từ máy chủ:   CameraService ──► bản sao cấu hình trên Jetson
```

- Máy chủ cần một API nhận dữ liệu có xác thực; không mở Redis ra ngoài.
- Mất mạng thì sự kiện nằm trong hàng chờ, có mã riêng để gửi lại không tạo cảnh báo trùng.
- Ảnh và clip minh chứng được gửi về máy chủ, video liên tục ở lại Jetson.
- Theo khuyến nghị QOVA: camera đi dây, IP tĩnh, ưu tiên H.264, đặt fps thấp hơn fps camera gửi, nguồn 5 V 4 A.
- Blocked by: 3.3, 4.4, 5.2 đạt

## Quyết định

| Quyết định | Chọn | Vì sao |
|---|---|---|
| Lấy gì từ QOVA | Xem bảng "Đối chiếu với luồng QOVA" | Giải quyết vấn đề có thật trong code hiện tại, đồng thời dọn đường cho Jetson |
| Không lấy gì | Mô hình 1a, `edge.yaml` làm cấu hình gốc, web và `logic` riêng | Mô hình 1a không có khớp xương; phần còn lại trùng CameraService, AlertService, web |
| Bộ theo dõi | Tự viết bản nhỏ | Bản ByteTrack của Ultralytics dùng chung bộ đếm số người giữa các camera, và tạo bộ theo dõi mới có thể đặt lại bộ đếm. Phải có dự đoán vận tốc vì bước 4.3 theo dõi người đang đi. Nếu số người bị đổi quá nhiều khi chấm ở 1.6 thì chuyển sang thư viện có giấy phép phù hợp |
| Khuôn sự kiện | Giữ nguyên, dữ liệu mới nằm trong `metrics` | AlertService và báo cáo không phải sửa |
| Đồng bộ camera vào cổng video | Đặt trong CameraService | Nơi duy nhất giữ địa chỉ và mật khẩu camera |

## Cần bạn quyết định

| # | Câu hỏi | Đề xuất | Cần trước |
|---|---|---|---|
| Q1 | Người ngồi mãi thì nhắc lại sau bao lâu? | 10 phút | 1.4 |
| Q2 | Ngồi bao lâu mới báo? | 10 giây. Mức 2 giây trước đây quá ngắn: buộc dây giày cũng báo | 1.4 |
| Q3 | Xóa minh chứng quá 30 ngày, kể cả cảnh báo chưa xử lý? | Có, sau khi xem danh sách chạy thử | 2.3 |
| Q4 | Gom ngồi, ngã, nằm vào một service pose? Khác quy tắc "mỗi năng lực một service" trong ROADMAP | Có: chung mô hình thì chung service. Riêng nằm và ngã phải thử trước, vì mô hình pose thường kém với người nằm. PPE và FaceID vẫn tách riêng | 4.1 |
| Q5 | Có Jetson chưa, dự kiến bao nhiêu camera? | Chưa có thì hoãn Giai đoạn 5 | 5.2 |
| Q6 | Ngồi xổm và ngồi bệt có tính là vi phạm không? | Ngồi bệt: có. Ngồi xổm: có nếu quá 30 giây, vì công nhân hay ngồi xổm khi làm việc | 1.8 |
| Q7 | Sản phẩm có bán hoặc triển khai cho khách không? | Nếu có, xét giấy phép AGPL-3.0 của Ultralytics (mua giấy phép hoặc đổi mô hình) trước khi tốn công chỉnh mô hình | 1.7 |
| Q8 | Mục tiêu độ chính xác? | Bắt được ít nhất 90% lượt ngồi, tối đa 2 báo sai mỗi camera mỗi ngày, tối đa 5% lượt bị báo trùng | 1.7 |

## Giả định

- Tối đa 2 camera mỗi detector như cấu hình hiện tại, chạy bằng CPU.
- Mỗi giai đoạn làm trên một nhánh riêng; chỉ commit hoặc push khi bạn yêu cầu.
- Code sửa đến đâu thì cập nhật bài học tương ứng trong `docs/learn/` đến đó.

## Chưa xác định

- Ngưỡng nhận ra ngã và nằm: cần video thật, lập kế hoạch riêng.
- Camera bị xoay, che, mờ hoặc quá tối: vùng sẽ sai mà không ai biết. Cần cách tự phát hiện.
- Dùng cảnh báo bị "Đánh dấu sai" để bổ sung bộ đánh giá: cần quy trình duyệt.
- Mô hình cho PPE và FaceID: chưa chọn.
- Số luồng giải mã đang là 2 (mặc định theo số nhân CPU làm trễ 0,68 giây). Camera 4K hoặc H.265 có thể cần đo lại.
- Đếm người trong vùng: cần thêm cách lưu và báo cáo số đếm, khác với cảnh báo.
- Gửi cảnh báo qua email/Zalo: dùng kênh nào, ai nhận, có kèm ảnh không?
- Tham số trong Danh mục hành vi hiện chưa tác động tới detector: làm cùng 4.1 hay tách riêng?

## Luôn / Không

- **Luôn:** mỗi bước có test, có đường quay lại, giữ API web hiện có.
- **Không, trong kế hoạch này:** detector ngã/nằm/PPE/FaceID, PLC, viết lại IdentityService, chép code từ Q-OneVA-Runtime.

## Tiến độ

| Giai đoạn | Trạng thái |
|---|---|
| 1. Cảnh báo đúng, không lặp | Xong ngày 2026-12-23, chưa commit. 52 unit test, ba script `verify_*` và thử với camera thật (EZVIZ C6N) đều chạy |
| 1B. Đo và nâng độ chính xác | Chờ video thật |
| 2. Tự chạy lại, không đầy ổ đĩa | Chưa bắt đầu |
| 3. Cổng video dùng chung | Chưa bắt đầu |
| 4. Một mô hình, nhiều hành vi | Chưa bắt đầu |
| 5. Jetson | Hoãn tới khi có thiết bị |

## Số đo

Đo ngày 2026-12-23: image cũ và mới chạy cùng lúc trong Docker, model thật, RTSP 25 fps, mỗi bên 4 CPU, 60 giây.

| Chỉ số | Trước | Sau |
|---|---|---|
| Số sự kiện khi một người ngồi 60 giây | 12 | 1 |
| Số sự kiện khi một người ngồi 9 phút / 21 phút (mô phỏng) | Chưa đo, code cũ báo lại mỗi 5 giây | 1 / 3 |
| Tuổi khung hình đưa vào AI: p95 / cuối phép đo | 50,9 / 53,4 giây, còn tăng | 0,12 / 0,09 giây |
| Clip phát được trong Chrome | Không (`mpeg4`, Chrome báo không hỗ trợ) | Có (H.264, 720x540, 16 giây) |
| Camera thật 1080p H.264, 12 hình/giây, FPS mục tiêu 10 | Chưa đo | 8,9 hình/giây, AI 40 ms mỗi hình, không phải nối lại |
| Tỉ lệ bắt được lượt ngồi (từ 1.6) | | |
| Báo sai mỗi camera mỗi ngày (từ 1.6) | | |

### Ghi nhận từ camera thật (2026-12-23)

- **Bỏ sót khi ngồi ngả lưng.** Một người ngồi ghế xoay suốt khoảng 60 giây, thấy đủ khớp, độ chắc chắn 0,81–0,85, nhưng cả 10 lần lấy mẫu đều ra `OTHER`. Góc hông đo được 127–144° trong khi luật đòi tối đa 125°; góc gối 102–107° thì đạt. **Đã sửa cùng ngày**, xem bảng dưới.
- **Ngồi thẳng thì báo đúng.** Cảnh báo có ảnh, khung xương khớp người và clip H.264, `dwellSec` khoảng 10.
- **Hai vùng chồng nhau sinh hai cảnh báo** cho cùng một lần ngồi, vì lượt ngồi tính theo từng vùng. Đúng thiết kế, nhưng web nên cảnh báo khi vẽ vùng trùng.
- **Sai mật khẩu camera thì worker vẫn thử lại mỗi 2 giây**, có thể làm camera tự khóa, và web không cho biết lý do. Đưa vào 2.2: gặp lỗi 401 thì chờ lâu dần và báo ra web.
- **Đổi kịch bản làm camera chạy lại**, nên lượt ngồi đang có bị quên và người đang ngồi được báo thêm một lần.

### Luật ngồi mới, làm sớm một phần của 1.8 (2026-12-23)

Video 5 phút từ camera thật, 1.843 khung, gắn nhãn bằng mắt theo từng giây. Bỏ qua các giây chuyển tư thế. Video và nhãn nằm trong `DetectionSittingService/eval-data/`, Git bỏ qua.

| Tỉ lệ khung bị gọi là "ngồi" | Luật cũ | Luật mới |
|---|---|---|
| Ngồi, nửa đầu video | 66% | 88% |
| Ngồi, nửa sau video | 71% | 74% |
| Đứng, đi lại | 0% | 0% |
| Đứng chống tay lên bàn | 0% | 0% |
| Cúi nhặt đồ | 56% | 0% |
| Ngồi xổm | 69% | 100% |
| Mô phỏng 3D, ngồi ngả lưng | 54% | 82% |
| Mô phỏng 3D, ngồi bệt | 0% | 88% |

- Luật mới: thân nghiêng không quá 60° và gối thấp hơn hông không quá 0,45 lần chiều dài thân.
- **Còn bỏ sót:** ngồi duỗi thẳng chân về phía camera (20 giây cuối video, 0%). Trên ảnh giống hệt người đứng, cần bộ phân loại học từ dữ liệu.
- **Còn báo nhầm:** người nằm đắp chăn bị gọi là ngồi ở cuối video, cả luật cũ và mới. Tránh vẽ vùng trùm lên giường.
- Ngồi xổm và quỳ vẫn tính là ngồi, chờ quyết định Q6.
- Ngưỡng 0,45 chọn trên chính video này, nên các số trên không phải độ chính xác chung. Vẫn cần bộ video ở 1.6.
