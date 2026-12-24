# Kế hoạch: bỏ tên "sitting" ở mọi chỗ dùng chung, và tách báo cáo khỏi bảng cảnh báo

- **Trạng thái:** đã duyệt ngày 2026-12-24, đang làm
- **Ngày lập:** 2026-12-24, sửa lần 2 cùng ngày: đổi cả đường dẫn, không giữ tên cũ
- **Ticket:** chưa có
- **Nối tiếp:** [ROADMAP](../../docs/ROADMAP.md), mục "Tách service theo model AI, không theo từng hành vi"

## Mục tiêu

1. **Phần A:** service nhận diện đang làm cả ngồi, vùng cấm, ngã và nằm bất động, nên mọi tên dùng chung đổi từ "sitting" sang "pose" (khung xương). Sau khi xong không còn lối cũ nào phải giữ.
2. **Phần B:** `ReportService` thôi đọc thẳng bảng `alert.alerts` của `AlertService`, để sửa bảng cảnh báo không làm hỏng báo cáo mà không ai biết.

Người dùng web không thấy gì khác. Luật báo động giữ nguyên.

## Đổi gì, giữ gì

| Tên cũ | Tên mới |
|---|---|
| Thư mục `DetectionSittingService` | `DetectionPoseService` |
| Tên trong Docker `detection-sitting`, container `lv-detection-sitting-dev` | `detection-pose`, `lv-detection-pose-dev` |
| Đường dẫn `/detect/sitting/...` | `/detect/pose/...` |
| Địa chỉ đã lưu trong 51 ảnh và 46 clip cảnh báo | Tự đổi sang `/detect/pose/...` |
| Địa chỉ bộ nhận diện lưu trong 2 vùng | Tự đổi sang `http://detection-pose:8001/detect` |
| Khóa Redis `detection-sitting:clip:last_id` | `detection-pose:clip:last_id`, chuyển cả giá trị |
| Lớp `SittingDetector` | `PoseDetector` |
| Cài đặt `SITTING_REPEAT_SECONDS` (đang dùng cho mọi hành vi) | `REPEAT_SECONDS` |
| Mã máy xử lý `sitting-<tên máy>` | `pose-<tên máy>` |
| Tài liệu `phase-2b-detection-sitting.md` | `phase-2b-detection-pose.md` |

**Giữ nguyên, vì đúng là nói về việc ngồi:** hành vi `PERSON_SITTING`, tư thế `SITTING`, luật ngồi trong `rules.py`, `SITTING_CONFIRM_SECONDS`, tên file ảnh `sitting-...jpg` (các hành vi khác có `area-`, `fall-`, `lying-`).

## Chỗ dễ hỏng

| Chỗ | Nếu làm sót | Cách tránh |
|---|---|---|
| `.gitignore` che `eval-data` theo tên thư mục cũ (2,2 GB, có video phòng thật) | **Video riêng tư có thể bị đưa lên GitHub công khai** | Sửa `.gitignore` trước khi đổi tên thư mục, kiểm tra trước khi commit |
| Địa chỉ ảnh, clip trong cảnh báo cũ | Mất ảnh của mọi cảnh báo cũ | `AlertService` tự đổi khi khởi động, có bài kiểm tra |
| Địa chỉ trong vùng cũ | Lỗi 422 khi bật lại hoặc sửa vùng | `CameraService` tự đổi khi khởi động, có bài kiểm tra |
| Cảnh báo, clip còn nằm trong hàng đợi lúc chuyển | Lưu địa chỉ cũ sau khi đã đổi xong | Dừng bộ nhận diện trước, chờ `AlertService` nhận hết rồi mới chuyển |
| Container cũ không tự mất | Hai bản cùng đọc camera, cảnh báo bị lặp | Gỡ hẳn trước khi bật bản mới |
| Bản sao lưu làm trước khi đổi tên | Khôi phục xong thì địa chỉ cũ quay lại | Khôi phục có khởi động lại các service nên sẽ tự đổi; thử thật ở bước A5 |
| `scripts/backup.py` dừng service theo tên | Khôi phục trong lúc bộ nhận diện vẫn ghi | Sửa tên cùng lúc, thử ở bước A5 |

## Quyết định

| # | Câu hỏi | Chọn | Vì sao |
|---|---|---|---|
| 1 | Tên mới? | `DetectionPoseService` | Đúng với model khung xương. Thêm hành vi khung xương mới không phải đổi tên nữa |
| 2 | Có đổi đường dẫn không? | **Đổi hết sang `/detect/pose/...`** (người dùng quyết định 2026-12-24) | Tên theo một hành vi thì lâu dài không ổn |
| 3 | Có giữ thêm đường cũ không? | Không | Địa chỉ đã lưu được đổi hết nên không còn ai dùng đường cũ. Giữ lại thì phải nuôi hai đường mãi |
| 4 | `ReportService` lấy dữ liệu cách nào? | Qua một **view** do `AlertService` tạo và giữ | View là "cửa sổ" chỉ hiện đúng các cột báo cáo cần. Gọi qua API phải chuyển hàng nghìn dòng mỗi lần xem |
| 5 | Commit thế nào? | Phần đang có commit trước; sau đó phần A một commit, phần B một commit, trên `main` | Trộn chung thì Git không nhận ra là đổi tên và mất lịch sử từng file |

## Các bước

### A1. Chuẩn bị (XS)
- Commit phần đang có. `git status` sạch.
- **Chờ:** người dùng đồng ý cho commit

### A2. Đổi tên thư mục (S)
- Sửa `.gitignore` trước, rồi đổi tên bằng `git mv`.
- Sửa đường dẫn thư mục trong `.github/workflows/test.yml`, hai file compose, `scripts/test_stack.py`, `AlertService/tests/verify_phase2c.py`, chú thích trong `SystemService/Dockerfile`, `README.md` và tài liệu đang dùng. Đổi tên tài liệu Phase 2B và các liên kết tới nó.
- Đạt khi: `git check-ignore` xác nhận `eval-data` ở chỗ mới vẫn bị che; danh sách file của Git không có video hay model; 182 bài kiểm tra của bộ nhận diện vẫn đạt; mọi liên kết trong tài liệu mở được.
- **Chờ:** A1

### A3. Đổi tên dùng chung bên trong service (S)
- `SittingDetector`, `SITTING_REPEAT_SECONDS`, mã máy xử lý, tên trong `/health` và README.
- Khóa Redis: lần chạy đầu thấy khóa cũ thì đổi tên khóa, không cắt lại và không bỏ sót clip. Viết bài kiểm tra trước.
- Đạt khi: kiểm tra của bộ nhận diện đạt; chữ "sitting" còn lại trong service đều nói về việc ngồi.
- **Chờ:** A2

### A4. Đổi đường dẫn và các service gọi tới (M)

| Service | Sửa |
|---|---|
| `DetectionPoseService` | Địa chỉ ảnh và clip tạo mới dùng `/detect/pose/` |
| `ApiGateway` | `ocelot.json`: đường `/detect/pose/{everything}` tới `detection-pose` |
| `AlertService` | Khi khởi động, đổi phần đầu của `snapshot_url` và `clip_url` cũ. Không đụng cột khác, kể cả giờ cập nhật |
| `CameraService` | Địa chỉ mặc định của bộ nhận diện; khi khởi động đổi `detector_url` cũ của các vùng |
| `SystemService` | Địa chỉ kiểm tra sức khỏe |
| `web` | `fleet.ts`, `usePreviews.ts`, `ConnectionCheck.vue`, `ScenarioManager.vue`, `services.ts` |
| Ngoài service | Hai file compose, `scripts/backup.py`, các bài kiểm tra trọn luồng, `docs/API-CONTRACT.md` |

- Viết bài kiểm tra trước cho hai việc tự đổi địa chỉ: đổi đúng, chạy hai lần vẫn đúng, không đụng địa chỉ khác.
- Đạt khi: trong code chỉ còn tên cũ ở đúng ba chỗ chuyển đổi dữ liệu; kiểm tra của Alert, Camera, System, Gateway và web đạt.
- **Chờ:** A3

### A5. Thử trọn luồng trên bộ thử riêng (S)
- Dựng dữ liệu bằng bản cũ (cảnh báo có ảnh, có clip, có vùng), làm một bản sao lưu, rồi nâng lên bản mới.
- Đạt khi: ảnh và clip của cảnh báo cũ mở được; vùng cũ bật, tắt, sửa được; cảnh báo mới có ảnh và clip; bảy bài của `scripts/test_stack.py` đạt; khôi phục bản sao lưu cũ xong ảnh vẫn mở được; lệnh quay lại bản cũ đã được thử.
- **Chờ:** A4

### A6. Đưa lên máy thật (S)
- Thứ tự: build sẵn, dừng bộ nhận diện cũ, chờ hàng đợi hết, sao lưu dữ liệu, gỡ container cũ, bật các service mới. Không có giám sát trong lúc chuyển.
- Đạt khi: chỉ có một bộ nhận diện chạy; số camera, vùng, cảnh báo không đổi; 51 ảnh và 46 clip cũ đều tải được (kiểm bằng mã trả về, không mở xem hình); camera thật có hình.
- Người dùng tự chạy, lần lượt từng lệnh trong thư mục dự án. `docker-compose.local.yml` chỉ có trên máy này, giữ cổng và giới hạn bộ nhớ đang dùng:

```powershell
docker stop lv-detection-sitting-dev
python scripts/backup.py backup
docker rm lv-detection-sitting-dev
docker compose -f docker-compose.dev.yml -f docker-compose.local.yml up -d --no-deps --wait identityservice detection-pose camera-service alert-service system-service apigateway web
```

- Quay lại khi hỏng: dừng và gỡ `lv-detection-pose-dev`, dừng `lv-alert-dev` và `lv-camera-dev`, chạy lệnh dưới trong PostgreSQL, rồi bật các image nhãn `before-rename` bằng file compose của commit `7793320`. Đã thử ở A5.

```sql
BEGIN;
UPDATE alert.alerts SET snapshot_url = '/detect/sitting/' || substr(snapshot_url, length('/detect/pose/') + 1) WHERE snapshot_url LIKE '/detect/pose/%';
UPDATE alert.alerts SET clip_url = '/detect/sitting/' || substr(clip_url, length('/detect/pose/') + 1) WHERE clip_url LIKE '/detect/pose/%';
UPDATE camera.scenarios SET detector_url = 'http://detection-sitting:8001/detect' WHERE detector_url = 'http://detection-pose:8001/detect';
COMMIT;
```
- **Chờ:** A5. Camera mất mạng vẫn đưa lên được, nhưng phải kiểm tra hình thật khi cắm lại dây

### B1. Tách báo cáo khỏi bảng cảnh báo (S)
- `AlertService` tạo view `alert.report_alerts` khi khởi động, gồm đúng 11 cột: `id`, `detected_at`, `camera_id`, `camera_name`, `place_name`, `behavior_code`, `behavior_name`, `severity`, `status`, `zone_id`, `confidence`.
- `ReportService` chỉ đọc view này, kể cả khi kiểm tra sức khỏe. Ghi view vào `docs/API-CONTRACT.md`.
- Viết bài kiểm tra trước: báo cáo chạy được khi chỉ có view; PostgreSQL chặn việc xóa một cột mà view đang dùng.
- Đạt khi: cùng dữ liệu thì báo cáo và nội dung file Excel giống trước khi sửa; `ReportService` không còn `alert.alerts`.
- **Chờ:** A6, để mỗi lần chỉ đổi một thứ

### B2. Đưa lên máy thật (XS)
- Bật `AlertService` trước, `ReportService` sau.
- Đạt khi: số liệu trên trang Báo cáo giống trước khi đưa lên.
- **Chờ:** B1

## Không làm trong kế hoạch này

- Không tách ngồi, ngã, nằm, vùng cấm thành các service riêng.
- Không đổi luật báo động, model, giao diện hay cổng 8001.
- Không tạo tài khoản cơ sở dữ liệu riêng cho từng service. Hiện các service Python dùng chung một tài khoản, nên view là quy ước chứ chưa phải khóa cứng. Nên làm khi đưa hệ thống ra ngoài máy này.
- Không viết lại nội dung các kế hoạch cũ, chỉ sửa liên kết bị hỏng.

## Tiến độ

| Bước | Trạng thái |
|---|---|
| A1 | Xong. Commit `7793320` |
| A2 | Xong. 187 file trong `eval-data` vẫn được che, không liên kết nào hỏng |
| A3 | Xong. 183 bài kiểm tra đạt |
| A4 | Xong. Tên cũ chỉ còn ở ba chỗ chuyển dữ liệu và bài kiểm tra của chúng |
| A5 | Xong. Nâng từ bản cũ: ảnh, clip, vùng cũ dùng được. Khôi phục bản sao lưu cũ và quay về bản cũ đều được. Bảy bài trọn luồng đạt |
| A6 | Đã đưa lên lúc 10:11 ngày 2026-12-24. Số liệu không đổi, 51 ảnh và 46 clip cũ tải được. Còn chờ xem hình camera thật khi có mạng |
| B1 | Xong. Báo cáo và Excel giống hệt trước khi sửa. Khôi phục bản sao lưu cũ và quay về bản cũ đều được. Bảy bài trọn luồng đạt |
| B2 | Đã đưa lên lúc 10:38 ngày 2026-12-24. Báo cáo và nội dung Excel trên dữ liệu thật giống hệt trước khi đưa lên |
