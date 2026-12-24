# Kế hoạch làm trong đêm 24/12/2026

- **Trạng thái:** xong cả 14 bước ngày 2026-12-24. Chưa commit
- **Cách làm:** người dùng giao tự làm trong đêm. **Không commit, không push, không tạo nhánh**
- **Nối tiếp:** [ngã và nằm bất động](nhan-nga-va-nam-bat-dong.md), [nâng cấp luồng phân tích video](nang-cap-luong-phan-tich-video.md)

## Các bước

### D1. Luật ngã ổn định hơn (M)
- Vấn đề: cùng một lần ngã, có báo hay không còn tùy AI lấy trúng hình nào. Các tỉ lệ đã ghi đo ở 5 hình/giây, còn camera thật chạy 10 hình/giây.
- Đã đo lại 160 đoạn video với luật hiện tại. Số ở 5 hình/giây là hai cách lấy hình khác nhau:

| | 10 hình/giây | 5 hình/giây |
|---|---|---|
| Ngã xuống sàn, người 1 và 2 | 35/39 (90%) | 36 và 38/39 |
| Ngã xuống sàn, người 3 và 4 | **23/29 (79%)** | 24 và 23/29 |
| Báo nhầm, cả bốn người | **1/81** (một lần nằm xuống giường) | 0 và 1/81 |

- Tìm nguyên nhân bỏ sót và sửa luật **chỉ dựa trên người 1 và 2**; người 3 và 4 chỉ dùng để kiểm tra.
- Đạt khi: trên người 1 và 2 bắt được nhiều hơn hoặc bằng, ít phụ thuộc cách lấy hình hơn, và báo nhầm không nhiều hơn 1/81. Không đạt thì giữ luật cũ.
- File: `DetectionSittingService/app/domain/movement.py`, `app/domain/posture.py`, `app/streaming/reader.py`, test
- Kiểm tra: `python -m unittest discover -s tests -p "test_*.py"` và chạy lại các đoạn quay cũ của phòng
- Blocked by: không

### D2. Tự phát hiện camera bị che hoặc tối đen (M)
- Vấn đề: camera bị che, hoặc trời tối mà không có hồng ngoại, thì web vẫn ghi "Đang giám sát" dù AI không thấy gì.
- Hình gần như một màu trong 10 giây thì báo "không nhìn thấy gì", hết thì tự trở lại bình thường. Chỉ đổi trạng thái camera, không tạo cảnh báo.
- Đạt khi: camera giả bị che thì web đổi trạng thái; các đoạn quay phòng thật không bị nhận nhầm.
- File: `app/streaming/` (thêm một file), `streaming/reader.py`; `web/src/core/cameraProblems.ts`, `core/stores/fleet.ts`; test
- Blocked by: không

### D3. Vùng không lệch khi camera đổi độ phân giải (M)
- Vấn đề: vùng lưu theo điểm ảnh. Camera đổi từ luồng 1080p sang luồng nhẹ thì vùng nằm sai chỗ. Đây là bước 5.1 của kế hoạch chính.
- Lưu thêm kích thước hình lúc vẽ; bộ nhận diện và web tự quy đổi. Vùng cũ chưa có kích thước chạy như hiện nay.
- File: CameraService `db/models.py`, `db/bootstrap.py`, `schemas/scenario.py`, `services/camera_service.py`; Detection `application/scenario_runtime.py`, `streaming/reader.py`; web `ScenarioManager.vue`; test
- Kiểm tra: test của Camera với PostgreSQL thật, test Detection, test và build web
- Blocked by: không

### D4. Cảnh báo nghiêm trọng phải được chú ý (M)
- Vấn đề: người bị ngã hiện chỉ là một dòng trong danh sách như mọi cảnh báo khác. Đang mở trang khác thì dễ bỏ qua.
- Cảnh báo mức Nghiêm trọng hiện thành dải đỏ trên đầu **mọi trang**, kèm tên camera, vùng và nút mở. Dải ở lại tới khi có người mở hoặc bấm đã xem. Có tiếng chuông, tắt được.
- Đạt khi: cảnh báo ngã từ camera giả hiện ở trang bất kỳ; cảnh báo mức thường không hiện; tải lại trang vẫn còn nếu chưa ai xem.
- File: `web/src/layout/`, `web/src/core/websocket/live.ts`, `web/src/core/stores/` (thêm một file), test web
- Kiểm tra: test, kiểm kiểu và build web
- Blocked by: không

### D5. Biết hệ thống báo nhầm bao nhiêu (S)
- Vấn đề: nút "Đánh dấu sai" đã có nhưng không nơi nào tổng hợp, nên không biết hành vi hoặc vùng nào hay báo nhầm.
- Báo cáo thống kê thêm số bị đánh dấu sai và tỉ lệ theo hành vi, theo camera, có trong file Excel. Chỉ tính trên cảnh báo **đã có người xử lý**, để số chưa xem không làm đẹp tỉ lệ.
- File: `ReportService/app/routers/statistics.py`, `web/src/modules/reports/`, test
- Kiểm tra: test Report, test và build web
- Blocked by: không

### D6. Thử cổng video dùng chung (S), là bước 3.1 của kế hoạch chính
- Chỉ dùng **camera giả**. Dùng chương trình MediaMTX đã có sẵn trên máy.
- Trả lời bốn câu: nhiều người xem có chung một kết nối camera không; thêm, sửa, xóa camera qua API được không; lấy được clip từ đoạn đang ghi không; video có giữ nguyên không.
- Đạt khi: có câu trả lời đo được cho cả bốn. **Một câu không đạt thì dừng, không làm D7.**
- Blocked by: không

### D7. Hệ thống dùng được cổng video, nhưng để tắt (M), là bước 3.2
- CameraService đưa camera vào cổng và trả địa chỉ của cổng cho bộ nhận diện, nên bộ nhận diện không cần biết mật khẩu camera.
- Biến `VIDEO_GATEWAY_URL` để trống thì chạy như hiện nay. **Đêm nay để trống**, chỉ bật trong lần thử với camera giả.
- File: CameraService `infrastructure/video_gateway.py` (mới), `services/camera_service.py`, `core/config.py`, `main.py`; `docker-compose.dev.yml`; test
- Kiểm tra: test của Camera với PostgreSQL thật, chạy camera giả qua cổng
- Blocked by: D6 đạt

### D8. Chạy thử cả hệ thống (S), luôn làm sau cùng
- Dựng bản mới, giữ bản cũ để quay lại, cập nhật hệ thống tại máy, thử bằng camera giả rồi dọn dữ liệu thử.
- Chạy một lần sau D3, rồi chạy lại sau việc cuối cùng làm xong, kể cả D9–D14. Camera thật ngừng giám sát khoảng nửa phút mỗi lần.
- Blocked by: D3

### D9. Đo máy này chịu được bao nhiêu camera (S)
- Mô hình mới dùng khoảng 3–4 nhân CPU cho một camera. Chưa biết thêm camera thì tới đâu là quá tải.
- Phát 1, 2, 3 rồi 4 camera giả vào một bộ nhận diện chạy riêng, ở 5 và 10 hình/giây. Dừng tăng khi máy gần hết CPU, để camera thật không bị ảnh hưởng.
- Đạt khi: có bảng số camera, số hình/giây thật, CPU, và con số khuyên dùng.
- File: chỉ ghi kết quả vào kế hoạch chính
- Blocked by: D1

### D10. Sao lưu và khôi phục dữ liệu (S)
- Vấn đề: chưa có cách sao lưu. Hỏng ổ đĩa hoặc lỡ đặt lại Docker là mất camera, vùng, cảnh báo và tài khoản.
- Một lệnh để sao lưu PostgreSQL và SQL Server ra thư mục Git bỏ qua, và một lệnh để khôi phục. Lệnh khôi phục hỏi lại trước khi ghi đè. Kèm hướng dẫn giữ khóa `CAMERA_RTSP_KEY`, vì mất khóa thì địa chỉ camera không đọc lại được.
- Đạt khi: khôi phục vào **cơ sở dữ liệu tạm** và số dòng khớp bản gốc. Không khôi phục đè lên dữ liệu đang dùng.
- File: `scripts/` (thêm file), `.gitignore`, tài liệu
- Blocked by: không

### D11. Giám sát theo giờ (M)
- Vấn đề: vùng cấm hiện chạy suốt ngày đêm. Nhiều nơi chỉ cấm vào ban đêm hoặc ngoài giờ làm.
- Mỗi vùng đặt được khung giờ và ngày trong tuần, theo giờ Việt Nam, có thể qua nửa đêm (22:00–06:00). Để trống thì chạy suốt như hiện nay. Web ghi rõ vùng nào đang ngoài giờ.
- Đạt khi: ngoài giờ không báo, vào giờ thì báo lại mà camera không phải kết nối lại; vùng cũ không đổi.
- File: CameraService `db/models.py`, `db/bootstrap.py`, `schemas/scenario.py`, `services/camera_service.py`; Detection `application/scenario_runtime.py`, `streaming/reader.py`; web `ScenarioManager.vue`; test
- Kiểm tra: như D3
- Blocked by: D3, vì cùng sửa các file này

### D12. Hệ thống thử riêng (M)
- Vấn đề: các bài kiểm tra trọn luồng cần đăng nhập bằng tài khoản quản trị, việc đó đẩy người dùng ra khỏi web. Vì vậy đang ít chạy được.
- Dựng một bộ thứ hai, dữ liệu và tài khoản riêng, chỉ mở khi cần thử rồi tắt. Chạy đủ các script `verify_*` trên đó.
- Đạt khi: các script chạy qua mà hệ thống đang dùng không thay đổi gì.
- File: `docker-compose.test.yml` (mới), tài liệu
- Rủi ro: tốn thêm khoảng 2–3 GB bộ nhớ. Nếu máy thiếu bộ nhớ thì tắt ngay và dừng việc này.
- Blocked by: không

### D13. Trang Người dùng, Vai trò và quyền (L, chia hai phần)
- IdentityService đã có sẵn API, web chưa có màn hình nên hai mục này còn nằm ở "Sắp có".
- Phần 1: danh sách, thêm, sửa, khóa người dùng. Phần 2: vai trò và chọn quyền.
- Không cho tự khóa mình hoặc tự bỏ quyền quản trị cuối cùng. Chỉ thử trên hệ thống riêng ở D12, không đụng tài khoản thật.
- File: `web/src/modules/` (thêm một thư mục), `web/src/layout/navigation.ts`, `web/src/router/`, test web
- Blocked by: D12

### D14. Hướng dẫn sử dụng trong web (S)
- Trang hướng dẫn cho người mới: thêm camera, vẽ vùng, xử lý cảnh báo, camera mất hình thì làm gì. Thay mục "Trung tâm hướng dẫn" ở "Sắp có".
- Viết sau cùng để khớp với màn hình đã làm xong trong đêm.
- File: `web/src/modules/` (thêm một trang), `navigation.ts`
- Blocked by: D2, D4, D11 nếu làm kịp

**Thứ tự:** D1 → D2 → D3 → D8 lần đầu → D4 → D5 → D10 → D9 → D11 → D6 → D7 → D12 → D13 → D14 → D8 lần cuối.

Việc bảo vệ người và dữ liệu làm trước. Việc nào chưa xong khi trời sáng thì để nguyên chưa bật và ghi rõ trong báo cáo. **Ít khả năng xong cả 14 việc trong một đêm**; làm chắc từng việc, không làm vội cho đủ số.

## Sau đêm nay

| Việc | Cần gì từ người dùng |
|---|---|
| Thử ngã và nằm bất động tại phòng | Vẽ vùng trên sàn và nằm thử trên nệm |
| Bật cổng video cho camera thật, cắt clip từ bản ghi (3.3), xem trực tiếp mượt (3.4) | Có mặt lúc đổi, và đồng ý ghi hình liên tục 1 giờ gần nhất |
| Gửi cảnh báo ra ngoài: Zalo, Telegram hoặc email | Chọn kênh, người nhận, có kèm ảnh hay không |
| Tự xóa ảnh và clip quá 30 ngày | Đồng ý bật, vì xóa là mất hẳn |
| Tụ tập đông người, đếm người trong vùng | Video có nhiều người để đo |
| Nhật ký thao tác: ai đã sửa camera, vùng | Chọn ghi những gì và giữ bao lâu |
| Không đội mũ, không mặc áo phản quang | Chọn mô hình, đồng ý tải, và có video tại nơi dùng |
| Nhận diện khuôn mặt | Quyết định về quyền riêng tư và sự đồng ý của người được ghi hình |
| Jetson | Có thiết bị |

## Quyết định

| Vấn đề | Chọn | Vì sao |
|---|---|---|
| Đưa camera thật qua cổng video đêm nay? | Không, chỉ thử với camera giả và để tắt | Đổi đường đi của camera thật cần người dùng có mặt |
| Camera bị che có tạo cảnh báo không? | Không, chỉ đổi trạng thái | Báo động lúc nửa đêm vì phòng tắt đèn sẽ gây phiền. Người dùng có thể đổi sau |
| Chuông cho cảnh báo nghiêm trọng | Mặc định bật, có nút tắt | Người bị ngã cần được chú ý ngay. Trình duyệt chỉ cho phát tiếng sau khi người dùng đã bấm vào trang ít nhất một lần |
| Thêm hành vi mới? | Không | Ngã và nằm bất động còn chưa thử tại phòng |

Các quyết định tôi tự chọn trong lúc làm. Muốn đổi mục nào, bạn chỉ cần nói tên mục:

| Vấn đề | Chọn | Vì sao |
|---|---|---|
| Dải đỏ cảnh báo nghiêm trọng tắt khi nào? | Từng người bấm "Đã xem" thì tắt ở máy người đó; có người xử lý thì tắt ở mọi máy. Chỉ hiện cảnh báo mới trong 7 ngày | Một người bấm nhầm không làm mất cảnh báo của người khác |
| Chuông kêu bao lâu? | 20 giây một lần, tối đa 6 lần | Đủ để chú ý, không kêu cả đêm |
| Tỉ lệ báo nhầm tính trên gì? | Chỉ cảnh báo đã có kết luận | Cảnh báo chưa ai xem thì chưa biết đúng hay sai |
| Giờ giám sát | Mỗi vùng một khoảng giờ, chọn được ngày; ca đêm tính cho ngày bắt đầu. Vùng cũ vẫn theo dõi suốt ngày đêm | Đủ cho ca làm việc mà vẫn dễ hiểu |
| Camera ngoài giờ tính là gì? | Bình thường, ghi rõ "ngoài giờ" | Không báo động giả về camera |
| Vùng đã vẽ trước đêm nay | Giữ nguyên tọa độ, không tự đoán kích thước hình | Đoán sai sẽ làm lệch vùng đang dùng |
| Bản sao lưu gồm gì? | Hai cơ sở dữ liệu, không có ảnh, clip và file `.env`. Sao lưu xong tự khôi phục thử | Ảnh rất nặng; `.env` chứa mật khẩu nên phải tự cất riêng |
| Số camera chạy cùng lúc | Giữ mức 2 như cũ | Đo được tối đa khoảng 20–22 hình mỗi giây cho cả máy |
| Cổng video lỗi thì sao? | Tự quay về xem thẳng camera | Không để mất giám sát vì một phần phụ |
| Cổng video có ghi hình không? | Chưa | Cần bạn đồng ý ghi hình liên tục |
| Có nút xóa người dùng không? | Không, chỉ khóa | Khóa thì mở lại được và giữ lịch sử |
| Ai thấy trang tài khoản? | Chỉ người có quyền quản lý tài khoản | Người khác không cần thấy email của nhau |
| Xác nhận khi đổi tài khoản, vai trò | Phải nhập lại mật khẩu của mình | Máy chủ đã đòi sẵn, tôi giữ nguyên |
| Khóa tài khoản, đổi quyền | Khóa thì bị thoát ngay; đổi quyền của vai trò thì có hiệu lực trong khoảng 2 phút | Khóa là việc gấp, đổi quyền thì không |
| Người mới, hoặc vừa được đặt lại mật khẩu | Phải đổi mật khẩu ngay ở trang đăng nhập | Máy chủ vốn đã chặn cho tới khi đổi; trước đây web không báo gì nên người đó không vào được |

## Luôn / Không

- Luôn: có test, có đường quay lại, chỉ xóa dữ liệu do mình tạo.
- Không: sửa camera, vùng hay cảnh báo thật; quay hình phòng; tải thêm gì từ mạng ngoài các gói để dựng; bật tự xóa minh chứng; đăng nhập web bằng tài khoản người dùng.

## Tiến độ

| Bước | Trạng thái |
|---|---|
| D1 | Xong. 10 hình/giây: người 1, 2 bắt 39/39 (trước 35), người 3, 4 bắt 24/29 (trước 23), báo nhầm vẫn 1/81. Phòng thật 0 báo nhầm trên 7 đoạn quay |
| D2 | Xong. Camera giả bị che thì web đổi trạng thái, hết che thì tự trở lại |
| D3 | Xong. Vùng tự co giãn khi camera đổi độ phân giải; vùng cũ giữ nguyên |
| D4 | Xong. Dải đỏ hiện trên mọi trang, còn sau khi tải lại; chuông tắt được |
| D5 | Xong. Có bảng tỉ lệ báo nhầm theo hành vi và camera, có trong file Excel |
| D6 | Xong. Cả bốn câu hỏi đạt |
| D7 | Xong, **đang tắt**. Chạy trọn luồng qua cổng với camera giả; cổng chết thì 17 giây sau camera tự nối thẳng |
| D8 | Xong cả hai lần. Lần cuối: ngã, nằm bất động và camera bị che đều nhận ra với camera giả; camera, vùng, cảnh báo thật không đổi |
| D9 | Xong. Cả máy xử lý khoảng 20–22 hình/giây: 2 camera ở 10 hình/giây, hoặc 4 camera ở 5 hình/giây |
| D10 | Xong. Trên bộ thử: xóa dữ liệu rồi khôi phục, mọi thứ trở lại y nguyên |
| D11 | Xong. Đặt giờ ngay trong form vẽ vùng |
| D12 | Xong. Bảy bài trọn luồng đều đạt trên bộ thử |
| D13 | Xong. Đã bấm thử: tạo vai trò, tạo người, đổi mật khẩu lần đầu, người trực chỉ thấy trang được phép |
| D14 | Xong. Trang `/guide`, xem được trên điện thoại |

Còn một điểm chưa sửa: khi hai lần ngã xảy ra gần như cùng chỗ trong vòng 30 giây, thời gian "đã nằm" ghi trong cảnh báo có thể tính cả lần trước. Lúc báo thì vẫn đúng.

## Sau đêm: báo nhầm vùng cấm trong bóng tối

- Hiện tượng: cảnh báo 01:49 ngày 2026-12-24 là báo nhầm (người dùng xác nhận). Hai cảnh báo 06:14 cùng vị trí, rất có thể cùng lỗi.
- Nguyên nhân: camera chuyển sang hình đen trắng, AI nhận một đồ vật đứng yên là người, độ chắc chắn 0,41–0,60.
- Đã sửa: luật vùng cấm chỉ tính người từng di chuyển, hoặc có độ chắc chắn từ 0,7.
- Đo trên video của 9 cảnh báo thật: 6 cảnh báo còn lại vẫn báo đúng lúc như cũ. Ba video đêm phải hạ ngưỡng nhận người xuống 0,2 mới thử được, vì bản video đã nén: luật cũ báo nhầm 2/3, luật mới 0/3.
- Chưa thử: người thật đi vào vùng trong bóng tối. Người đứng im từ đầu và khó nhìn thì chỉ được báo khi họ cử động.

## Lỗi có sẵn tìm thấy và đã sửa trong đêm

| Lỗi | Ảnh hưởng |
|---|---|
| Cài mới hoàn toàn thì **mất mọi cảnh báo**: thư mục ảnh thuộc về dịch vụ khác nên bộ nhận diện không ghi được | Chỉ máy cài mới; máy này không bị |
| Tạo vai trò mới thì **mất hết quyền đã chọn** | Mọi vai trò tạo mới |
| Máy chủ bỏ qua kiểm tra khi tạo, sửa người dùng: mật khẩu `123` vẫn nhận | Mọi tài khoản tạo mới |
| Khóa một người thì phiên đang mở của họ **còn dùng được nhiều phút** | Giờ bị thoát ngay |
| Mật khẩu tạm, hoặc mật khẩu quá 90 ngày: web không vào được mà không nói vì sao | Giờ được mời đổi mật khẩu ngay ở trang đăng nhập |
| Cập nhật web lúc có người đang mở trang thì bấm menu **không phản ứng** | Giờ trang tự tải bản mới |

Còn lại, chưa sửa vì LV-Vision không dùng: `DepartmentService` và `PermissionService` trong IdentityService cũng bỏ qua kiểm tra dữ liệu nhập như trên.
