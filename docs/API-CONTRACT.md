# LV Vision — Hợp đồng API & Sự kiện (API-CONTRACT)

> **Nói đơn giản:** đây là "nội quy khu chợ". Mọi sạp (microservice) dù viết bằng Python hay C# đều phải nói đúng khuôn này thì mới hiểu nhau. Ghi từ Phase 0 để sau này .NET và Python không cãi nhau.
> **Phiên bản:** 1.0 — 2026-10-10 (Phase 0, dùng cho Phase 2 trước).

---

## 1. Quy tắc chung (áp cho mọi service Python mới)

### 1.1 Chuẩn API

- Base path: `/api/...` cho nghiệp vụ, `GET /health` cho docker hỏi thăm.
- Luôn trả JSON. Lỗi trả đúng khuôn:
  ```json
  { "code": "ten_loi_viet_thuong", "message": "Câu tiếng Việt cho người đọc" }
  ```
  Ví dụ: `{ "code": "camera_not_found", "message": "Không tìm thấy camera cam-07" }`.
- Phân trang mọi danh sách: `GET /api/alerts?page=1&pageSize=10` → trả:
  ```json
  { "items": [...], "page": 1, "pageSize": 10, "total": 194 }
  ```
  *(giống bảng ảnh 2+3 có "10 / trang", "Trang 1/1")*.
- Thời gian: chuẩn ISO có múi giờ Việt Nam, ví dụ `2026-09-27T17:45:16+07:00`.
- ID: chuỗi dễ đọc, có tiền tố: `cam-07`, `alert-000388`, `zone-aisle-01`, `beh-person-sitting-v2`.

### 1.2 Xác thực (Auth)

- Web đăng nhập qua Gateway `:8888/identityservice/api/auth/login` để lấy JWT; Gateway chuyển tới IdentityService C# :5000 trong mạng Docker.
- Mọi request tới service Python phải kèm header `Authorization: Bearer <jwt>`.
- Service Python tự kiểm chữ ký JWT bằng **chung 1 `LV_JWT_KEY`** (xem `.env.example`). JWT Identity hiện không chứa danh sách quyền, và có thể bật quy tắc mỗi tài khoản một phiên (`SingleClientLoginEnabled`, đang tắt); để quyết định `Camera.Read`/`Camera.Manage`, camera-service còn gọi IdentityService nội bộ `/api/auth/me` bằng chính Bearer token. Chỉ kiểm chữ ký JWT sẽ không đủ để áp quyền hiện hành.
- Tài khoản và vai trò: `/identityservice/api/users`, `/identityservice/api/roles`. Xem danh sách người dùng (kể cả `/users/lookup`) cần quyền `Users.Read` hoặc `Users.Manage`. Không có đường tự đăng ký: chỉ người quản trị thêm được người. Thêm, sửa, xóa phải kèm header `X-Reauth-Password` là mật khẩu của người đang thao tác (sai trả 401 với `code` bắt đầu bằng `reauth`, phiên vẫn còn). Không ai tự khóa, tự xóa hay tự bỏ quyền quản lý tài khoản của mình; vai trò `Admin` không sửa hay xóa được (409). Khóa hoặc đặt lại mật khẩu của người khác thì phiên của họ kết thúc.
  - Quyền của một người là quyền của các vai trò cộng với quyền riêng `directPermissions` (danh sách mã như `Alert.Read`). Quyền riêng chỉ thêm, không bớt được quyền có từ vai trò. Khi gửi `PUT /users/{id}`, bỏ trống `directPermissions` (hoặc `null`) là giữ nguyên, danh sách rỗng là bỏ hết.
  - `PUT` của người dùng và vai trò nhận thêm `reason` (không bắt buộc, tối đa 300 ký tự), được ghi vào lịch sử.
  - `POST /users/{id}/sign-out` (quyền `Users.Manage`, kèm `X-Reauth-Password`): đăng xuất người đó khỏi mọi thiết bị, trả 204.
  - `GET /users/{id}/changes` (quyền `Users.Manage`) và `GET /roles/{id}/changes` (quyền `Roles.Manage`): lịch sử thay đổi, mới nhất trước.
- Service gọi nhau (nội bộ) kèm thêm `X-Internal-Key: <SPC_INTERNAL_API_KEY>`.

### 1.3 WebSocket (đường dây nóng)

- Mỗi service Python mở WebSocket ở `/ws/<tên>`, ví dụ `alert-service` mở `/ws/alerts`.
- Gateway chuyển tiếp: web gọi `:8888/ws/alerts` → tới `alert-service:5102/ws/alerts`.
- `/ws/cameras` nhận tin đầu `{ "type": "auth", "token": "<jwt>" }` rồi mới gửi `CameraSnapshot` và các tin `CameraStatus`; không đặt JWT vào query URL.
- 3 tin nhắn chuẩn của alert: `NewAlert` (có dòng mới), `AlertUpdate` (đổi trạng thái), `ClipReady` (cắt clip xong, cập nhật ảnh 2 "Đang cắt clip minh chứng..." thành có clip).

---

## 2. Khuôn EVENT chuẩn (mọi detector phải gửi đúng khuôn này)

> File Python tương ứng: `<DetectorName>Service/app/events.py`. Khuôn này GIỮ NGUYÊN cho mọi detector (ngồi, ngã, PPE, xe, ngoại quan...) — chỉ đổi `behaviorCode` và `metrics`.

### 2.1 `lv.behavior.detected` (Redis `analytics:events`)

Detector hét lên khi bắt được hành vi. `alert-service` nghe và ghi 1 dòng vào Sự kiện & cảnh báo (ảnh 2+3).

Triển khai từ 2B dùng Redis Stream `XADD analytics:events payload <JSON>`; consumer 2C đọc field `payload`. Không đưa frame/base64 vào Redis. Tương tự, `vision:clip:jobs` chứa `payload` JSON cho `lv.clip.requested` và `lv.clip.done`.

```json
{
  "event": "lv.behavior.detected",
  "cameraId": "cam-07",
  "behaviorCode": "PERSON_SITTING",
  "behaviorVersion": "v2",
  "confidence": 0.88,
  "posture": "SITTING",
  "bbox": [120, 80, 200, 300],
  "skeleton": [[100, 50], [110, 90]],
  "zoneId": "zone-aisle-01",
  "inZone": true,
  "snapshotUrl": "/evidence/2026-09-27/cam07-174516.jpg",
  "detectedAt": "2026-09-27T17:45:16+07:00",
  "metrics": { "torsoAngleDeg": 64.4, "hipKneeAngleDeg": 65.9, "motionPx": 5 }
}
```

| Trường | Nói đơn giản |
|--------|--------------|
| `behaviorCode` | Mã hành vi (tra bảng Danh mục ảnh 4: `PERSON_SITTING`, `RESTRICTED_AREA`, `FALL`, `NO_HELMET`...) |
| `confidence` | Độ chắc chắn 0→1 (0.88 = chắc 88%, hiện ở panel ảnh 2+3 "Độ tin cậy 88%") |
| `bbox` | Hộp khoanh `[x, y, rộng, cao]` (hộp cam #388 ảnh 3) |
| `skeleton` | Tọa độ các khớp xương (hình que ảnh 2+3) |
| `inZone` | Có nằm trong ô xanh lối đi không (true mới báo động) |
| `snapshotUrl` | Link ảnh minh chứng (KHÔNG gửi ảnh thô qua hàng đợi — chỉ gửi link) |
| `metrics` | Số đo thêm: góc thân, góc gối, độ chuyển động (hiện ở lưới thông số panel phải). Luồng camera gửi thêm `trackId` (số của người trong camera), `episodeId` (mã lượt vi phạm), `dwellSec` (đã ngồi hoặc đã ở trong vùng bao nhiêu giây), `repeat` (0 = lần báo đầu, 1, 2... = nhắc lại) |
| `detectedAt` | Giờ khung hình tới detector, không phải giờ AI chạy xong |

### 2.2 `lv.inspection.result` (Redis `analytics:events`)

`inspection-visual` (:8021) gửi khi soi xong 1 sản phẩm (Phase 4, ghi trước để thống nhất):

```json
{
  "event": "lv.inspection.result",
  "cameraId": "cam-line1",
  "result": "FAIL",
  "defectType": "SCRATCH",
  "confidence": 0.91,
  "bbox": [50, 60, 120, 90],
  "snapshotUrl": "/evidence/2026-10-01/line1-120501.jpg",
  "detectedAt": "2026-10-01T12:05:01+07:00"
}
```
*`result` chỉ có 2 giá trị: `PASS` (đạt) hoặc `FAIL` (lỗi). `defectType`: `SCRATCH` (xước), `DENT` (móp), `COLOR` (lệch màu).*

### 2.3 `lv.clip.requested` / `lv.clip.done` (Redis `vision:clip:jobs`)

```json
// alert-service nhờ cắt clip:
{ "event": "lv.clip.requested", "alertId": "alert-000388", "cameraId": "cam-07",
  "from": "2026-09-27T17:45:10+07:00", "to": "2026-09-27T17:45:26+07:00" }
// worker cắt xong trả (clipUrl=null nếu không có frame ghi hình):
{ "event": "lv.clip.done", "alertId": "alert-000388", "clipUrl": "/evidence/2026-09-27/cam07-174516.mp4" }
```
*(Tương ứng dòng "Đang cắt clip minh chứng..." ở ảnh 2 → khi có `clip.done` thì hiện video.)*

### 2.4 `lv.alert.created` (cho notification-service)

Từ Phase 2C, alert-service ghi `XADD notifications:events payload <JSON>`; notification-service ở 2D sẽ đọc field `payload`.

```json
{ "event": "lv.alert.created", "alertId": "alert-000388",
  "severity": "WARNING", "title": "Người đang ngồi — Camera 7",
  "behaviorCode": "PERSON_SITTING", "behaviorName": "Người đang ngồi",
  "cameraId": "cam-07", "cameraName": "Camera 7", "placeName": "Xưởng 1",
  "detectedAt": "2026-09-27T10:45:16+00:00", "snapshotUrl": "/detect/pose/evidence/2026-09-27/sitting-174516.jpg" }
```
Bảy trường từ `behaviorCode` trở đi có từ 2026-12-24, dùng cho tin gửi ra điện thoại; `placeName` có thể là `null`. Sự kiện cũ chỉ có bốn trường đầu vẫn được nhận.
*`severity`: `INFO` (Thông tin) < `WARNING` (Cảnh báo) < `CRITICAL` (Nghiêm trọng) — đúng 3 mức ở ảnh 2+3+4.*

---

## 3. API từng service (Phase 2, chi tiết code ở ROADMAP mục 7)

```
camera-service :5101
  GET    /health
  GET    /api/cameras?page=1&pageSize=10
  POST   /api/cameras
  GET    /api/cameras/{id}
  PUT    /api/cameras/{id}
  PATCH  /api/cameras/{id}          # sửa từng trường, bỏ rtspUrl để giữ URL cũ
  DELETE /api/cameras/{id}
  GET    /api/cameras/{id}/status
  GET    /api/cameras/{id}/runtime      # nội bộ, X-Internal-Key; trả RTSP + scenario đang bật;
                                        # probeUrl (khi đi qua cổng video): địa chỉ camera thật để thử trước
  PUT    /api/cameras/{id}/status       # worker gửi FPS/p50/p95 với X-Internal-Key
  POST   /api/cameras/{id}/reset-reference  # chỉ xóa referenceFrameUrl; web dùng /streams/{cameraId}/accept-view
  GET    /api/scenarios | POST /api/scenarios
  GET    /api/scenarios/detectors  # hành vi đã có detector và worker hoạt động
  GET    /api/scenarios/{id} | PUT /api/scenarios/{id} | DELETE /api/scenarios/{id}
  GET    /api/places   | POST /api/places
  WS     /ws/cameras

detection-pose :8001 (mẫu cho mọi detector)
  GET    /health
  POST   /detect              # nhận 1 ảnh → trả bbox+pose (test không cần camera)
  POST   /streams/start       # { "cameraId": "cam-07" }; worker lấy RTSP qua camera-service /runtime;
                              # được nhớ lại, nên service khởi động lại thì camera tự chạy tiếp.
                              # Camera đang chạy thì nhận vùng mới ngay (nếu không gọi, tự nhận trong 10 giây)
  POST   /streams/stop        # { "cameraId": "cam-07" }; quên camera này, không tự chạy lại
  GET    /streams             # mỗi camera: running, connected, bufferedFrames, framesReceived, framesAnalyzed,
                              # framesDropped, reconnects, stepMs { inference, rules, preview },
                              # problem: null | wrong_credentials | wrong_path | unreachable | unknown,
                              # retryInSec: số giây tới lần thử sau, null khi không có lỗi,
                              # blind: true khi vẫn có hình nhưng hình không có chi tiết nào suốt 10 giây (bị che, tối đen)
                              # moved: true khi góc nhìn khác góc đã ghi nhớ suốt 30 giây; hết khi camera về chỗ cũ 10 giây
  POST   /streams/{cameraId}/accept-view  # Camera.Manage; quên góc nhìn cũ, ghi nhớ lại trong khoảng 1 phút

alert-service :5102
  GET    /health
  GET    /api/alerts?status=&cameraId=&behaviorCode=&severity=&from=&to=&q=&page=&pageSize=
  GET    /api/alerts/{id}
  PUT    /api/alerts/{id}/assign       # { "assignee": "ten-nguoi" } (nút Giao ảnh 2+3)
  PUT    /api/alerts/{id}/acknowledge
  PUT    /api/alerts/{id}/close        # { "reason": "lý do" } (ô Lý do)
  PUT    /api/alerts/{id}/mark-false
  GET    /api/behaviors | POST /api/behaviors
  GET    /api/behaviors/{id} | PUT /api/behaviors/{id} | DELETE /api/behaviors/{id}
  POST   /api/behaviors/{id}/clone     # Nhân bản (nút ảnh 4)
  GET    /api/behaviors/{id}/history   # Lịch sử version (nút ảnh 4)
  POST   /api/alerts/{id}/remediation  # Hành động khắc phục
  WS     /ws/alerts
```

Response cảnh báo có `clipStatus` (`PENDING`, `READY`, `UNAVAILABLE`) cùng `clipUrl` nullable. WebSocket nhận tin auth đầu tiên `{ "type": "auth", "token": "<JWT>" }`, rồi server gửi `{ "type": "NewAlert" | "AlertUpdate" | "ClipReady", "alert": { ... } }`. Tạo version mới trong danh mục không tự đổi tham số suy luận của detector; sự kiện mang version cũ vẫn được nhận khi mã hành vi còn ít nhất một version đang bật.

---

## 4. Thêm microservice mới (checklist copy-paste)

1. Copy folder detector mẫu (`detection-pose` → `detection-<món>`), đổi `behaviorCode` + `model.pt` + port mới.
2. Giữ nguyên `events.py` (khuôn mục 2.1) — không đổi tên trường.
3. Thêm 1 block vào `docker-compose.dev.yml` + 1 dòng route `/detect/<món>/` ở `ocelot.json`.
4. Seed thêm dòng Danh mục qua `POST /api/behaviors` (không sửa code alert-service).
5. Test: `POST :8001/detect` detector mới → bảng alerts có dòng mới → tắt container detector → các món khác vẫn chạy.

## Phase 2D API bổ sung

Các đường dưới đây đi qua Gateway `:8888`, dùng Bearer JWT trừ `/health` và endpoint nội bộ:

| Service | Endpoint | Tác dụng |
|---|---|---|
| detection-pose | `GET /detect/pose/streams/{cameraId}/preview` | JPEG khung hình mới nhất của worker; cần quyền đọc camera. |
| notification-service | `GET /notificationservice/notifications?page=&pageSize=&unreadOnly=` | Hộp thư và `unreadCount` riêng cho tài khoản. |
| notification-service | `PUT /notificationservice/notifications/{id}/read` | Đánh dấu đã đọc của chính người dùng. |
| notification-service | `GET /notificationservice/phones` | `bot` (`ready`, `name`, `problem`, `setup`: cần người cài lại), `usage` (`sent`, `limit` của tháng), `people`. Không trả mã trò chuyện Zalo hay mã bí mật. |
| notification-service | `POST`, `GET`, `DELETE /notificationservice/phones/pairing` | Tạo mã ghép 6 số từ `{ "name", "minSeverity": "CRITICAL" hoặc "WARNING", "withPhoto" }`, xem trạng thái (`WAITING`, `PAIRED`, `EXPIRED`, `REFUSED`, `NONE`), hủy mã. Chưa có bot thì trả 409. |
| notification-service | `PATCH`, `DELETE /notificationservice/phones/{id}`, `POST .../{id}/test` | Sửa, xóa người nhận, gửi tin thử. Mọi đường `phones` đều cần `Alert.Manage`, trừ `GET .../internal/status` (`rejected`: Zalo có từ chối bot không) cần khóa nội bộ. |
| notification-service | `WS /ws/notifications` | Gửi tin đầu `{ "type":"auth", "token":"<JWT>" }`, nhận `NewNotification`. |
| system-service | `GET /systemservice/system/health` | Sức khỏe service, tài nguyên, camera, worker, hàng đợi, dung lượng và `outside` (`configured`, `problem`, `broken`, `lastSentAt`: việc báo ra ngoài khi máy tắt; không bao giờ có địa chỉ báo). |
| alert-service | `GET /alertservice/remediations?page=&pageSize=` | Danh sách hành động khắc phục. |

`camera-service` mã hóa `rtsp_url` khi lưu PostgreSQL. Chỉ `/cameraservice/cameras/{id}/runtime` với `X-Internal-Key` trả URL đã giải mã cho worker; API camera công khai không trả credential. Khi bật cổng video cho camera, `rtspUrl` là địa chỉ của cổng còn `probeUrl` là địa chỉ camera thật: worker thử `probeUrl` trước để biết đúng lý do lỗi (sai mật khẩu, không tìm thấy). Cổng không trả lời thì `rtspUrl` là camera thật như khi không có cổng. Trong system health, `cleanupEnabled` cho biết detector có tự xóa ảnh, clip quá `retentionDays` (30) ngày không; `expiredFiles` và `expiredBytes` là phần quá hạn còn trên ổ đĩa, `null` khi chưa có báo cáo dọn.

Camera mới không tự tạo scenario. Một camera có thể có nhiều scenario/vùng và có thể chạy worker chỉ để cung cấp preview trước khi chọn hành vi; khi đó worker không suy luận. `GET /api/scenarios/detectors` công bố `PERSON_SITTING` (người ngồi, xét điểm hông), `RESTRICTED_AREA` (vào vùng cấm, xét chỗ chân chạm sàn), `FALL` (người bị ngã) và `LYING_MOTIONLESS` (nằm bất động), với `zoneMode=ANY`; gửi `ALL` trả 422 vì pipeline chưa hỗ trợ. `dwellSeconds` là số giây vi phạm trước khi báo, từ 1 đến 600; bỏ trống thì dùng mặc định của hành vi (ngồi 10, vùng cấm 3, ngã 3, nằm bất động 30). `frameWidth` và `frameHeight` là kích thước hình lúc vẽ vùng: khi camera đổi độ phân giải, detector và web tự co giãn vùng theo; gửi thì phải gửi cả hai, `null` với vùng vẽ trước khi có hai trường này (giữ nguyên tọa độ). `schedule` là giờ giám sát theo giờ Việt Nam, dạng `{"days": [1..7], "start": "22:00", "end": "06:00"}` với 1 là thứ Hai; `null` là suốt ngày đêm. `end` sớm hơn `start` nghĩa là tới sáng hôm sau và tính cho ngày bắt đầu; hai giờ bằng nhau là đủ 24 giờ. Ngoài giờ detector không xét vùng đó nhưng vẫn giữ kết nối camera. Bật scenario với mã hành vi chưa có detector cũng trả 422; vẫn có thể lưu hoặc tắt một vùng ở trạng thái `enabled=false` khi detector được tháo ra. Khi thêm một detector ở phase sau, cần có cả worker RTSP và pipeline sự kiện thực sự trước khi công bố capability cho UI.

## Phase 3 API báo cáo (đang triển khai)

`alert.report_alerts` là phần duy nhất trong dữ liệu của `AlertService` mà `ReportService` được đọc. `AlertService` tạo view này mỗi lần khởi động, gồm đúng 11 cột theo thứ tự: `id`, `detected_at`, `camera_id`, `camera_name`, `place_name`, `behavior_code`, `behavior_name`, `severity`, `status`, `zone_id`, `confidence`. PostgreSQL không cho xóa hay đổi kiểu một cột mà view đang dùng. Cột mới chỉ được thêm vào cuối; đổi view thì sửa cả bài kiểm tra của hai service. Đây là quy ước giữa hai service, chưa phải khóa quyền, vì các service Python còn dùng chung một tài khoản PostgreSQL.

`GET /reportservice/statistics?from=YYYY-MM-DD&to=YYYY-MM-DD&cameraId=&behaviorCode=&severity=` trả `total`, `open`, `critical`, `handled`, `falsePositive`, `daily`, `bySeverity`, `byStatus`, `byBehavior`, `byCamera`. `handled` là số cảnh báo đã có kết luận (`CLOSED` hoặc `FALSE_POSITIVE`); tỉ lệ báo nhầm là `falsePositive / handled`, mỗi dòng của `byBehavior` và `byCamera` cũng có hai số này. File Excel có thêm trang "Báo nhầm". Ngày tính theo **giờ Việt Nam** (`timezone` là `Asia/Ho_Chi_Minh`), hai đầu ngày đều bao gồm; mặc định 30 ngày gần nhất, tối đa 366 ngày. `GET /reportservice/statistics/export` nhận cùng bộ lọc và tải `.xlsx` tối đa 10.000 dòng. Cả hai yêu cầu Bearer JWT còn hiệu lực và `Alert.Read` hoặc `Alert.Manage`. Dữ liệu lấy trực tiếp, chỉ đọc, từ khung nhìn (view) `alert.report_alerts`; FaceID chưa có nguồn sự kiện/model nên không trộn vào cảnh báo hay trả lịch sử giả.

## API quản lý model AI

Đọc cần `Model.Read` hoặc `Model.Manage`, các việc khác cần `Model.Manage`. Chưa service nhận diện nào lấy model từ đây.

| Gọi | Kết quả |
|---|---|
| `GET /modelservice/models` | `items` (mọi bản, mới nhất trước trong từng mục đích), `builtIn` (model nằm sẵn trong phần mềm), `maxBytes` |
| `POST /modelservice/models` | `multipart/form-data`: `file` (.onnx, tối đa 200 MB), `purpose`, `learnedFrom`, `license`, và nếu có `note`, `foundPercent`, `rightPercent` (0–100, do người nhập ghi). Trả 201 |
| `POST /modelservice/models/{id}/use` | Chọn bản này; bản đang chọn chuyển thành bản cũ. Cũng dùng để quay lại bản cũ. File mất hoặc sai mã kiểm tra thì trả 409 và không đổi gì |
| `POST /modelservice/models/{id}/try` | `file` (JPG, PNG, WebP, tối đa 15 MB) và `confidence` (0.01–1, mặc định 0.25). Trả `width`, `height`, `ms`, `boxes[]` gồm `name`, `confidence`, `box` `[x1, y1, x2, y2]` theo điểm ảnh gốc. Ảnh không được lưu |
| `DELETE /modelservice/models/{id}` | 204. Bản đang chọn hoặc đang được AI dùng để khoanh, để chấm thì trả 409 |

`state` là `WAITING` (chờ duyệt), `ACTIVE` (đang chọn, mỗi mục đích nhiều nhất một bản) hoặc `RETIRED` (bản cũ). `exam` là lần chấm gần nhất do hệ thống tự đo (`foundPercent`, `rightPercent`, `confidence`, `releaseId`, `release`, `dataset`), `null` khi chưa chấm; nó tách riêng với hai số do người nhập. Hai cách viết như "Điện thoại" và "điện thoại" là cùng một mục đích. Lỗi: 409 trùng file, 411 thiếu `Content-Length`, 413 quá lớn, 422 file hoặc thông tin chưa đúng, `message` nói rõ lý do.

## API bộ ảnh huấn luyện

Quyền như phần model: `Model.Read` để xem, `Model.Manage` cho việc khác. Khung là `{kind, box: [x1, y1, x2, y2], by: "AI" | "PERSON", confidence}`, `kind` là vị trí trong danh sách loại của bộ ảnh, tọa độ theo điểm ảnh.

| Gọi | Kết quả |
|---|---|
| `GET /modelservice/datasets` | `items` (kèm `counts`), `usedBytes`, `maxBytes` |
| `POST /modelservice/datasets` | `name`, `classes` (1–20), `origin`, `license`. Trả 201 |
| `GET /modelservice/datasets/{id}` | Bộ ảnh, `sourceNames`, `releases` (các bản đã chốt), `labelling` (lần AI khoanh gần nhất), `exams` |
| `POST /modelservice/datasets/{id}` | Sửa thông tin. Đổi tên và thêm loại được, bớt loại thì trả 409 |
| `DELETE /modelservice/datasets/{id}` | 204, xóa cả file ảnh. AI đang làm việc với bộ này thì trả 409 |
| `GET /modelservice/datasets/{id}/pictures` | `filter` (`all`, `new`, `doubt`, `unsure`, `approved`), `after` hoặc `before` là `position`, `limit` tới 200 |
| `POST /modelservice/datasets/{id}/pictures` | Mỗi lần một ảnh: `file` (JPG, PNG, WebP, tối đa 15 MB) và `source`. Trả `duplicate` và `picture`. Ảnh được thu về cạnh dài 1920 điểm, bỏ vị trí chụp |
| `GET /modelservice/pictures/{id}`, `/pictures/{id}/file?small=` | Nhãn của ảnh; file JPEG |
| `POST /modelservice/pictures/{id}` | `revision`, `state` (`NEW`, `APPROVED`, `UNSURE`), `boxes`. `revision` cũ thì trả 409 và không ghi gì |
| `DELETE /modelservice/pictures/{id}` | 204. Bản đã chốt có ảnh này vẫn giữ file |
| `POST /modelservice/datasets/{id}/label` | AI khoanh sẵn: `modelId`, `mapping` (tên loại của model → `kind`), `confidence`. Trả 202 và việc vừa tạo. Chỉ đụng ảnh chưa ai xem |
| `POST /modelservice/datasets/{id}/releases` | Chốt bản từ ảnh đã duyệt. Dưới 3 nguồn thì trả 409. `parts` gồm `LEARN`, `CHECK`, `EXAM` |
| `POST /modelservice/releases/{id}/exams` | Chấm model trên phần `EXAM`, nội dung như `label`. Trả 202 |
| `POST /modelservice/releases/{id}/download` | `path` để tải zip kiểu YOLO. Đường này dùng một lần, trong 60 giây, và không cần token |
| `GET /modelservice/jobs/running`, `POST /modelservice/jobs/{id}/stop` | Việc AI đang làm; dừng việc. Cả hệ thống mỗi lúc một việc, đang bận thì trả 409 |
| `POST /modelservice/datasets/{id}/import` | Nhiều ảnh có nhãn sẵn: `file` là một dòng JSON rồi tới các ảnh nối liền nhau. Mỗi phần tử có `size`, `source`, `part`, `sure`, `labels` (loại, tâm và cỡ theo tỉ lệ, hoặc `null` nếu chưa ai xem). Tối đa 50 ảnh, 60 MB. Trả `added`, `same`, `unsure`, `otherPart`, `refused` |
| `GET /modelservice/trainings` | `items` (50 lần gần nhất, kèm `rounds`, `secondsLeft`, `exam`, `before`), `worker` (`on`, `card`), `speeds` |
| `POST /modelservice/trainings` | `releaseId`, `purpose`, `size` (416 hoặc 640), `rounds` (1–300). Trả 201; đang có lần khác chưa xong thì trả 409 |
| `POST /modelservice/trainings/{id}/pause`, `/resume`, `/stop` | Tạm dừng khi hết vòng đang học; học tiếp; dừng hẳn. Trạng thái không hợp thì trả 409 |
