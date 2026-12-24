# Học code Phase 2B — Detector người ngồi trong lối đi

## 1. Nói dễ hiểu

Camera-service ở 2A lưu camera và vùng cần quan sát. Detection-sitting là worker đọc hình, tìm khớp xương người, xác định tư thế ngồi trong vùng đó, vẽ ảnh minh chứng và gửi một tin nhỏ cho alert-service ở bước 2C. Tin chỉ chứa đường dẫn ảnh, không chứa ảnh thô.

## 2. Nghiệp vụ

Một camera có kịch bản `PERSON_SITTING` với polygon lối đi. Worker lấy RTSP và kịch bản từ endpoint runtime nội bộ của camera-service, đọc frame mục tiêu 5–10 fps, chạy model pose, xét gối thấp hơn hông bao nhiêu rồi kiểm điểm hông thuộc polygon. Khi đủ điều kiện, nó lưu JPEG và `XADD` event `lv.behavior.detected` vào Redis `analytics:events`. Mỗi người ngồi liên tục là một **lượt ngồi**, và mỗi lượt chỉ báo một lần:

- Báo khi người đó ngồi trong vùng ở ít nhất 70% số khung hình nhìn rõ, suốt 10 giây. Một khung hình nhận nhầm không gây báo động.
- Vẫn ngồi thì nhắc lại sau mỗi 10 phút, dùng cùng `episodeId`, `repeat` tăng dần.
- Khớp bị che thì tư thế là `UNKNOWN` (chưa rõ). Trạng thái này không tính là ngồi, cũng không kết thúc lượt.
- Không ngồi quá 5 giây thì lượt kết thúc. Mất dấu rồi hiện lại đúng chỗ cũ trong 30 giây thì vẫn là lượt cũ.
- Redis hoặc ổ đĩa lỗi thì thử gửi lại sau 5 giây.

Mỗi vùng có thể đặt số giây riêng trên web; bỏ trống thì dùng `SITTING_CONFIRM_SECONDS`. Mốc nhắc lại là `SITTING_REPEAT_SECONDS`.

**Hành vi thứ hai, `RESTRICTED_AREA` (vào vùng cấm),** dùng chung mọi quy tắc về lượt ở trên, chỉ khác điều kiện: có người trong vùng, tư thế nào cũng tính, mặc định đủ 3 giây thì báo. Vị trí người là chỗ chân chạm sàn (trung bình hai cổ chân; không thấy cổ chân thì lấy giữa cạnh dưới khung người), nên người đứng ngoài mà thân trên che lên vùng thì không bị báo. Người đó còn phải **từng di chuyển** (ít nhất 1/4 chiều dài khung người) hoặc có độ chắc chắn từ 0,7, vì ban đêm AI có thể nhận nhầm một đồ vật đứng yên là người. Hành vi ngồi vẫn xét điểm hông. `POST /detect` chỉ có một ảnh nên không áp dụng lượt ngồi: `publish=true` phát event ngay.

**`FALL` (bị ngã) và `LYING_MOTIONLESS` (nằm bất động), đang thử nghiệm.** Vị trí xét theo điểm hông.

- Ngã: vai hạ xuống ít nhất 1,2 lần chiều dài thân trong 2 giây, rồi vẫn nằm hoặc rất thấp trong 3 giây. AI mất dấu người vừa ngã thì vẫn tính là còn nằm, tối đa 10 giây, trừ khi thấy có người ở đúng chỗ đó.
- Nằm bất động: nằm và gần như không dịch chuyển trong 30 giây.
- Hai luật này nhận cả khung người có độ chắc chắn từ 0,2, vì AI kém chắc chắn hơn nhiều với người nằm.
- Kết quả đo và giới hạn: [kế hoạch](../../plans/pending/nhan-nga-va-nam-bat-dong.md).

Preview giám sát vẽ khớp xương của mọi người được model nhận ra (độ chắc chắn từ 0,4) và đường vùng đang bật; khung màu cam là người đang vi phạm vùng nào đó. Camera chưa gán kịch bản vẫn trả ảnh gốc để không tự kích hoạt hành vi AI.

Model [YOLO11s pose](https://docs.ultralytics.com/models/yolo11) dự đoán người và 17 keypoint; nhãn `PERSON_SITTING` là quy tắc hình học trong code của dự án, **không phải class có sẵn của model**. Ảnh thử tạo trong repo giúp kiểm pipeline nhưng chưa xác định precision/recall của camera hiện trường. [Ultralytics trên PyPI](https://pypi.org/project/ultralytics/8.3.253/) công bố AGPL-3.0; cần xét giấy phép trước triển khai thương mại mã đóng.

Luật cũ dựa vào góc hông và góc gối, nên **bỏ sót** người ngồi quay mặt vào camera (ảnh [`seated-worker-frontal.png`](../../DetectionSittingService/tests/fixtures/seated-worker-frontal.png)) hoặc ngồi ngả lưng: góc trên ảnh thay đổi theo hướng quay. Luật hiện tại đo **gối thấp hơn hông bao nhiêu so với chiều dài thân**. Đứng thì đùi thả thẳng xuống (từ 0,6 trở lên), ngồi thì đùi đưa ra trước (thường 0,1–0,45), quay hướng nào cũng vậy. Cả ảnh trên và ảnh nhìn ngang [`seated-worker.png`](../../DetectionSittingService/tests/fixtures/seated-worker.png) nay đều ra `SITTING`.

Luật này vẫn **bỏ sót** người ngồi duỗi thẳng chân về phía camera, vì trên ảnh họ giống hệt người đứng, và có thể gọi nhầm người nằm đắp chăn là ngồi. Số đo mới lấy từ một camera; cần bộ video gắn nhãn của site và đo sai âm/sai dương trước khi dùng để cảnh báo vận hành.

## 3. Luồng

```text
POST /detect + ảnh thử → YOLO pose → luật tư thế → polygon → JSON bbox/skeleton
                                   ↘ JPEG annotated → /detect/sitting/evidence/...
POST /streams/start (internal key) → camera-service /runtime → RTSP → suy luận lặp
                                    → /streams/{cameraId}/preview (pose + vùng)
                                    → /streams/{cameraId}/preview?overlay=false (ảnh sạch để vẽ vùng)
                                    → Redis Stream analytics:events (payload JSON)
                                    → camera-service /status → /ws/cameras
alert-service (2C) → vision:clip:jobs lv.clip.requested → clip worker
                   → MP4 từ buffer 30 giây → lv.clip.done + clipUrl
```

`/detect` không phát event nếu không bật `publish=true`; thử ảnh sẽ không ghi cảnh báo ngoài ý muốn. `publish=true` và `/streams/start|stop` đòi `X-Internal-Key`. Người dùng thử ảnh cần Bearer JWT có `Camera.Read` hoặc `Camera.Manage`. URL minh chứng cần Bearer khi tải lại.

## 4. File và đoạn code chính

| File | Nó làm gì; nếu bỏ thì mất gì |
|---|---|
| [`main.py`](../../DetectionSittingService/app/main.py) | Tải model lúc startup, bật clip worker, `/health`, router và file minh chứng. |
| [`api/routers/detect.py`](../../DetectionSittingService/app/api/routers/detect.py) | Nhận ảnh multipart tối đa 10 MB, polygon, trả bbox/pose; có thể phát event nội bộ. |
| [`api/routers/streams.py`](../../DetectionSittingService/app/api/routers/streams.py) | Bắt đầu/dừng/xem RTSP worker theo cameraId, tối đa hai camera/container; preview có thể chọn ảnh chú thích hoặc ảnh sạch. |
| [`inference/detector.py`](../../DetectionSittingService/app/inference/detector.py) | Gọi YOLO11 pose và đọc bbox/keypoint; có lock để nhiều camera không dùng model cùng lúc. |
| [`domain/posture.py`](../../DetectionSittingService/app/domain/posture.py) | Luật tư thế: SITTING khi thân không nghiêng quá 60° và gối thấp hơn hông không quá 0,45 lần chiều dài thân. Không thấy vai, hông hoặc gối thì UNKNOWN. Đây là heuristic cần hiệu chỉnh hiện trường. |
| [`domain/rules.py`](../../DetectionSittingService/app/domain/rules.py) | Mỗi hành vi một luật: có, không, hoặc chưa rõ. AI chỉ chạy một lần mỗi khung hình rồi hỏi từng luật, nên thêm hành vi gần như không tốn thêm CPU. |
| [`domain/duplicates.py`](../../DetectionSittingService/app/domain/duplicates.py) | Bỏ khung thừa khi model vẽ hai khung lên cùng một người: các khớp trùng chỗ thì giữ khung chắc chắn hơn. Không có bước này, một người ngồi có thể bị báo hai lần. |
| [`domain/zone.py`](../../DetectionSittingService/app/domain/zone.py) | Kiểm điểm hông thuộc polygon, tính cả đường biên. |
| [`infrastructure/evidence_store.py`](../../DetectionSittingService/app/infrastructure/evidence_store.py) | Vẽ bbox/skeleton vào ảnh minh chứng và vẽ pose/vùng vào bản preview trong bộ nhớ. |
| [`application/detection_pipeline.py`](../../DetectionSittingService/app/application/detection_pipeline.py) | Gom kết quả AI, vùng, ảnh và event; cùng đường dùng cho `/detect` và RTSP. |
| [`domain/events.py`](../../DetectionSittingService/app/domain/events.py) | Khuôn event chung, giữ tên trường khi thêm detector khác. |
| [`infrastructure/redis_publisher.py`](../../DetectionSittingService/app/infrastructure/redis_publisher.py) | `XADD analytics:events` với field `payload` JSON, chỉ URL ảnh. |
| [`domain/tracker.py`](../../DetectionSittingService/app/domain/tracker.py) | Gán mỗi người một số giữ nguyên qua các khung hình; bỏ thì không phân biệt được ai đã ngồi bao lâu. |
| [`domain/episode.py`](../../DetectionSittingService/app/domain/episode.py) | Gộp các khung hình thành lượt vi phạm và quyết định lúc nào báo; bỏ thì một người ngồi sinh hàng loạt cảnh báo. |
| [`streaming/latest_frame.py`](../../DetectionSittingService/app/streaming/latest_frame.py) | Một luồng riêng đọc camera liên tục, chỉ đưa AI khung mới nhất; bỏ thì AI chậm sẽ xem hình ngày càng cũ. |
| [`streaming/status_reporter.py`](../../DetectionSittingService/app/streaming/status_reporter.py) | Gửi FPS cho camera-service ở luồng riêng, để mạng chậm không làm chậm AI. |
| [`streaming/manager.py`](../../DetectionSittingService/app/streaming/manager.py) | Bật, dừng worker; mỗi 10 giây nhận vùng vừa đổi mà không ngắt hình, và bật lại camera cần chạy mà đang không chạy (service vừa khởi động lại, worker bị lỗi). |
| [`workers/retention.py`](../../DetectionSittingService/app/workers/retention.py) | Mỗi giờ tìm ảnh, clip quá 30 ngày. Mặc định chỉ đếm; xóa hẳn khi `EVIDENCE_CLEANUP=delete`. Cảnh báo trong cơ sở dữ liệu vẫn còn, chỉ mất hình. |
| [`infrastructure/running_cameras.py`](../../DetectionSittingService/app/infrastructure/running_cameras.py) | Ghi ra ổ đĩa camera nào đang được bật. Bấm Dừng thì xóa khỏi danh sách; tắt service thì không. |
| [`infrastructure/stream_probe.py`](../../DetectionSittingService/app/infrastructure/stream_probe.py) | Hỏi lý do không vào được camera trước khi mở hình. Sai mật khẩu thì chờ 1, 5 rồi 15 phút mới thử lại, để camera không tự khóa. |
| [`streaming/`](../../DetectionSittingService/app/streaming) (còn lại) | Reader/reconnect RTSP, buffer, preview và FPS/p50/p95. |
| [`infrastructure/clip_encoder.py`](../../DetectionSittingService/app/infrastructure/clip_encoder.py) | Gọi FFmpeg ghi clip H.264; codec `mp4v` cũ không mở được trong Chrome. |
| [`infrastructure/`](../../DetectionSittingService/app/infrastructure) | Client CameraService, Redis publisher và kho evidence. |
| [`application/`](../../DetectionSittingService/app/application) | Pipeline detection và lọc scenario runtime. |
| [`workers/clip_worker.py`](../../DetectionSittingService/app/workers/clip_worker.py) | Đọc yêu cầu clip Redis, cắt MP4 từ buffer và phát `lv.clip.done`. Vị trí đã đọc lưu ở `detection-sitting:clip:last_id`, nên khởi động lại không mất việc và không trả lời hai lần. |
| [`core/auth.py`](../../DetectionSittingService/app/core/auth.py) | Kiểm JWT + quyền Identity cho người dùng, internal key cho worker. |
| [`Dockerfile`](../../DetectionSittingService/Dockerfile), [`requirements.txt`](../../DetectionSittingService/requirements.txt) | Đóng Python, PyTorch CPU, OpenCV và model `yolo11s-pose.pt` trong image cổng 8001. |
| [`convert_model.py`](../../DetectionSittingService/convert_model.py) | Chạy lúc build: đổi model sang OpenVINO cho nhẹ CPU, rồi so với bản gốc trên một ảnh mẫu; lệch thì dừng build. |
| [`tests/verify_phase2b.py`](../../DetectionSittingService/tests/verify_phase2b.py), [`tests/verify_phase2b_rtsp.py`](../../DetectionSittingService/tests/verify_phase2b_rtsp.py), [`tests/redis_fixture.py`](../../DetectionSittingService/tests/redis_fixture.py) | Kiểm ảnh một lần và RTSP end-to-end; xóa đúng event/clip fixture sau test để Phase 2C không đọc cảnh báo giả. |

`bbox` có dạng `[x, y, rộng, cao]`. `skeleton` có 17 cặp `[x,y]` theo COCO, khớp không thấy ghi `[0,0]`. `torsoAngleDeg` là góc thân với phương ngang; `hipKneeAngleDeg` là góc tại hông giữa vai và gối. Các số `88%`, `64.4°`, `65.9°` trong ROADMAP là ví dụ giao diện, không nên gán cứng vào code. `MODEL_IMGSZ=416` trong Compose cân bằng tốc độ CPU và độ chi tiết ảnh của bản thử; phải đo lại khi đổi model, camera hoặc GPU.

## 5. Kiến thức liên quan

| Từ | Giải thích |
|---|---|
| Pose estimation | Model tìm vị trí các khớp xương của người trong ảnh. |
| Heuristic | Quy tắc góc dễ đọc/sửa, cần đánh giá sai dương và sai âm trên dữ liệu thật. |
| RTSP | Luồng hình của camera; worker tự reconnect khi mất kết nối. |
| Redis Stream | Hàng sự kiện có ID; `payload` là JSON nhỏ. Phase 2C sẽ đọc hàng này. |
| Lượt ngồi (episode) | Quãng thời gian một người ngồi liên tục trong một vùng; mỗi lượt một cảnh báo. |
| Tracking | Nối hộp của cùng một người giữa các khung hình, dựa trên vị trí đoán trước từ tốc độ đi. |
| Buffer clip | Giữ frame JPEG gần đây trong RAM; không giữ vô hạn. |
| Preview chú thích | Pose/vùng chỉ có khi có vùng đang bật và camera đang chạy; nếu không có người được nhận ra thì chỉ thấy đường vùng. |

## 6. Cách tự kiểm tra

```powershell
python -m unittest discover -s DetectionSittingService/tests -p "test_*.py"
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml up -d --build detection-sitting
docker compose -f docker-compose.dev.yml ps
python DetectionSittingService/tests/verify_phase2b.py
python DetectionSittingService/tests/verify_phase2b_rtsp.py  # cần RTSP test source bên dưới
```

Ngày 2026-12-23, sau khi thêm theo dõi người và lượt ngồi: 52 unit test đạt; `verify_phase2b.py`, `verify_phase2b_rtsp.py` và `verify_phase2d.py` đạt trên Docker CPU (4,7–4,9 fps, p50 84,5 ms). Chạy image cũ và mới cùng lúc trên một luồng RTSP 25 fps, model thật, mỗi bên 4 CPU, trong 60 giây: khung hình đưa vào AI trễ **53 giây** ở code cũ và **0,09 giây** ở code mới; một người ngồi sinh **12** event ở code cũ và **1** event ở code mới. Clip thật mở được trong Chrome. Người trong video là ảnh tổng hợp đứng yên, nên đây chưa phải nghiệm thu độ chính xác.

Kết quả đã chạy ngày 2026-10-11, trước thay đổi trên: 5 unit test góc/vùng đạt; `GET :8888/detect/sitting/health` trả OK; [`verify_phase2b.py`](../../DetectionSittingService/tests/verify_phase2b.py) dùng ảnh nhìn ngang để kiểm `PERSON_SITTING`, JPEG qua Gateway và Redis tăng một event. [`verify_phase2b_rtsp.py`](../../DetectionSittingService/tests/verify_phase2b_rtsp.py) tạo/xóa camera và kịch bản thử, kiểm worker đọc RTSP, FPS, event, cắt/tải MP4. Bài chạy mới sau khi thêm pose preview kiểm cả `overlay=false` và ảnh chú thích qua Gateway; đo **4,8 fps** sau khởi động, p50 **101,5 ms** trên Docker CPU. Các lần đo trước nằm khoảng 5,0 fps và p50 66–99 ms; FPS phụ thuộc nguồn RTSP và tải máy. Script dùng mật khẩu seed Development; nếu đã đổi, đặt `LV_TEST_ADMIN_PASSWORD`.

Để dựng RTSP test source trên mạng Docker `lv-vision-dev`, chạy MediaMTX rồi phát lặp fixture bằng image FFmpeg. Ví dụ PowerShell (lần đầu tải image có thể mất vài phút):

```powershell
docker run -d --rm --name lv-rtsp-test --network lv-vision-dev -e MTX_RTSPTRANSPORTS=tcp bluenviron/mediamtx:latest
$fixturePath = (Resolve-Path -LiteralPath 'DetectionSittingService/tests/fixtures/seated-worker.png').Path
docker run -d --rm --name lv-rtsp-publisher --network lv-vision-dev --mount "type=bind,source=$fixturePath,target=/input.png,readonly" --entrypoint ffmpeg linuxserver/ffmpeg:latest -hide_banner -loglevel warning -re -loop 1 -framerate 5 -i /input.png -vf scale=720:-2 -c:v libx264 -pix_fmt yuv420p -preset ultrafast -tune zerolatency -g 5 -keyint_min 5 -sc_threshold 0 -f rtsp -rtsp_transport tcp rtsp://lv-rtsp-test:8554/seated
docker logs --tail 10 lv-rtsp-test
python DetectionSittingService/tests/verify_phase2b_rtsp.py
docker stop lv-rtsp-publisher lv-rtsp-test
```

Chờ log MediaMTX báo `stream is available and online` trước khi gọi script. Đây là phép thử pipeline với ảnh tổng hợp lặp, **chưa phải nghiệm thu độ chính xác trên camera hiện trường**. Clip và snapshot hiện lưu trên Docker volume `lv_evidence_dev`; chính sách giữ 30 ngày và thống kê dung lượng thuộc bước hệ thống ở 2D.
Hai script tự xóa message thử trong Redis sau khi đã xác nhận nội dung; chúng không xóa message của camera thật. Nếu lần chạy cũ đã để lại fixture, dùng `python DetectionSittingService/tests/redis_fixture.py` để dọn riêng các ID/zone test.
