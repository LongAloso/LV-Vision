# Kế hoạch: quản lý model, gán nhãn và huấn luyện ngay trên hệ thống

- **Trạng thái:** đã duyệt ngày 2026-12-24. C1, M1, M2 đã xong và đưa lên máy đang chạy cùng ngày. M3 chờ model điện thoại
- **Ngày lập:** 2026-12-24
- **Ticket:** chưa có
- **Nối tiếp:** [ROADMAP](../../docs/ROADMAP.md), mục "Nền tảng phân tích AI"
- **Tham khảo:** 5 ảnh Q One VA người dùng gửi, tài liệu `docs/ai`, `docs/models`, `docs/nang-cap`

## Dự án tương tự làm thế nào

**Q One VA quản lý model trong hệ thống, nhưng không gán nhãn và không huấn luyện trong đó.** Tài liệu của họ ghi: ngày 2026-09-26 họ bỏ phần nối với Q One Vision, một sản phẩm riêng. Nay họ lấy ảnh và clip cảnh báo ra, gán nhãn và huấn luyện bên ngoài, rồi nhập file model vào trang *Nền tảng phân tích AI*. Năm ảnh gửi kèm không có màn hình gán nhãn nào.

Mình không có sản phẩm thứ hai như họ. Vì vậy đề xuất làm luôn trong hệ thống, nhưng gọn và tách thành service riêng để bỏ ra được khi cần.

| Họ có | Mình | Kết luận |
|---|---|---|
| Danh sách model, mỗi bản có mã kiểm tra, đổi và quay lại bản cũ | Model nằm cứng trong ảnh Docker, muốn đổi phải đóng gói lại | **Học, đợt 1** |
| Dùng cảnh báo bị đánh dấu sai làm ảnh học | Có nút báo nhầm, chưa dùng để học | **Học, đợt 4** |
| Ảnh cùng camera, cùng ngày phải nằm cùng một phần học hoặc thi | Chưa có | **Học, đợt 2** |
| Báo khi camera bị xê dịch, có nút "Đặt lại ảnh tham chiếu" | Chỉ biết mất kết nối và hình đen. Camera lệch thì vùng vẽ sai mà không ai biết | **Học, bước C1** |
| Cảnh báo ghi số người | Có trong [kế hoạch hành vi theo vùng](hanh-vi-theo-vung.md) | Giữ kế hoạch đó |
| Dung lượng lưu trữ, tốc độ và độ trễ từng camera, phiên bản hành vi | Đã có | Không cần làm |
| Nhiều model chạy cùng lúc trên một camera | Mỗi model một service, đã chốt | Không đổi |
| Quy trình, PLC, FaceID, Pattern | Chưa có | Để sau, là dự án riêng |
| Hiện tên thông số kỹ thuật như `edgeMarginPx`, hai cảnh báo cách nhau 2 giây cho cùng một người nằm | Thông số để ở mục kỹ thuật | **Không học** |

## Người dùng sẽ làm được gì

```text
1. Tạo bộ ảnh      2. AI gán nhãn trước     3. Bạn sửa         4. Chốt bản
   (ảnh, video,  ─►   AI vẽ sẵn khung    ─►  kéo, thêm, xóa ─►  chia phần học
   cảnh báo cũ)       quanh đồ vật            khung, duyệt       và phần thi
                                                                     │
7. Quay lại    ◄─  6. Bấm đưa lên dùng  ◄─  5. Huấn luyện, thi  ◄────┘
   bản cũ             nếu đạt điểm            có Tạm dừng và Học tiếp
```

Hai trang mới trong mục "Cài đặt": **Model AI** và **Bộ ảnh huấn luyện**.

## Kiến trúc

| Phần | Làm gì | Vì sao tách |
|---|---|---|
| `ModelService` :5109 (Python, FastAPI, schema `model` trong PostgreSQL) | Danh sách model, bộ ảnh, nhãn, lệnh huấn luyện, điểm thi | Hỏng thì camera và cảnh báo vẫn chạy |
| `TrainingWorker` (container có card đồ họa) | Gán nhãn trước, huấn luyện, thi. Mỗi lúc một việc, nhận việc qua Redis | Rất nặng (ảnh Docker 11,6 GB), chỉ cần ở máy có card. Tắt thì web báo "Máy huấn luyện đang tắt" |
| Các service nhận diện | Tải bản model đang dùng, kiểm tra mã, thử một ảnh rồi mới đổi. Lỗi thì giữ bản cũ | Đổi model không phải đóng gói lại |

## Quyết định cần bạn duyệt

| Vấn đề | Đề xuất | Lựa chọn khác | Vì sao |
|---|---|---|---|
| Làm trong hệ thống hay bên ngoài | **Trong hệ thống**, service riêng | Chỉ nhập file như Q One VA | Bạn không có sản phẩm huấn luyện riêng, và ảnh không phải rời khỏi máy |
| Công cụ gán nhãn | **Tự làm, chỉ khung chữ nhật** | Label Studio (1 container, giao diện và tài khoản riêng); CVAT (khoảng 18 container, quá nặng cho máy này) | Mình chỉ cần vẽ khung. Tự làm thì tiếng Việt, một lần đăng nhập, dùng lại cách vẽ vùng đã có |
| Ai được dùng | Quyền mới `Model.Read`, `Model.Manage` | Dùng chung quyền danh mục hành vi | Trang này có ảnh người và đổi được AI đang chạy |
| Nhận file model từ bên ngoài | **Chỉ nhận `.onnx`** | Nhận cả `.pt` như Q One VA | Mở file `.pt` lạ có thể chạy mã độc. Model pretrain `.pt` chỉ lấy từ danh sách có sẵn, có mã kiểm tra |
| Thứ tự | **Xong model điện thoại trước**, rồi làm đợt 1 | Làm ngay | Model điện thoại sẽ là model đầu tiên để thử toàn bộ đường này |

## Các bước

### Đợt 1. Quản lý model

**M1. `ModelService` và danh sách model (M)**
- Mỗi bản ghi: tên, nhận ra gì, huấn luyện từ bộ ảnh nào, điểm thi, mã kiểm tra, trạng thái (chờ duyệt, đang dùng, bản cũ).
- File: `ModelService/`, `docker-compose.{dev,test}.yml`, `ocelot.json`, `SpcPermissions.cs`, `SystemService`, `.github/workflows/test.yml`
- Kiểm tra: test quyền, file hỏng, file sai mã, tên trùng
- Blocked by: không

**M2. Trang "Model AI" (M)**
- Xem các bản, thử trên một ảnh tải lên, bấm "Dùng bản này" và "Quay lại bản cũ". Bản chưa đạt điểm thì cảnh báo rõ trước khi cho dùng.
- File: `web/src/modules/models/`, `navigation.ts`, `router/index.ts`, `access.ts`
- Blocked by: M1

**M3. Đổi model không cần đóng gói lại (M)**
- Áp dụng cho `DetectionPhoneService` trước. Service khung xương giữ nguyên cho tới khi cách này chạy ổn.
- Kiểm tra: đổi bản và quay lại dưới 1 phút; file hỏng thì vẫn chạy bản cũ; tắt `ModelService` thì nhận diện không dừng
- Blocked by: M1 và bước T3 của [kế hoạch điện thoại](phat-hien-dung-dien-thoai.md)

### Đợt 2. Bộ ảnh và gán nhãn

**D1. Tạo bộ ảnh (M)**
- Tải lên ảnh, tệp zip (có hoặc không có nhãn YOLO), hoặc video rồi tự lấy ảnh theo số giây chọn.
- Bỏ ảnh trùng, báo ảnh hỏng. Chặn tệp lạ và giới hạn dung lượng. Kiểm tra dòng nhãn dính nhau như lỗi đã gặp ở FPI-Det.
- Blocked by: M1

**D2. AI gán nhãn trước (S)**
- Chọn model và mức chắc chắn, AI vẽ sẵn khung cho cả bộ. Khung AI vẽ khác màu khung người vẽ.
- Vật mà chưa model nào biết: bạn vẽ tay một lượt đầu, huấn luyện bản thô, rồi dùng chính bản đó gán tiếp.
- Blocked by: D1 và phần khung của H1

**D3. Màn hình sửa nhãn (M)**
- Kéo, thêm, xóa khung, đổi loại; phím tắt sang ảnh sau; đánh dấu "đã duyệt" hoặc "không chắc". Lọc ảnh AI phân vân để sửa trước.
- Kiểm tra: khung lưu đúng vị trí ở ảnh ngang, dọc, rất to; dùng được bằng bàn phím
- Blocked by: D1

**D4. Chốt bản và chia phần (S)**
- Ảnh cùng nguồn (cùng video, hoặc cùng camera và ngày) luôn nằm cùng một phần. **Phần thi khóa lại**, không dùng để học.
- Chỉ ảnh đã duyệt mới được chốt. Bản đã chốt không sửa được, muốn sửa thì tạo bản mới.
- Blocked by: D3

### Đợt 3. Huấn luyện

**H1. `TrainingWorker` (M)**
- Nhận việc, học từ model pretrain, lưu sau mỗi vòng, **tạm dừng và học tiếp**. Tự chọn số ảnh mỗi lượt vừa bộ nhớ card.
- Dùng lại script huấn luyện đã chạy được cho model điện thoại.
- Kiểm tra: tắt máy giữa chừng rồi học tiếp không mất vòng đã xong; camera đang chạy không bị chậm
- Blocked by: M1

**H2. Trang huấn luyện (M)**
- Chọn bộ ảnh, model gốc, số vòng. Chạy thử ngắn rồi báo thời gian dự kiến trước khi bắt đầu. Hiện tiến độ và điểm từng vòng.
- Blocked by: H1, D4

**H3. Thi và so với bản đang dùng (S)**
- Thi trên phần đã khóa, đếm số lần đã thi. Bản mới vào danh sách với trạng thái "chờ duyệt", **không bao giờ tự thay bản đang chạy**.
- Blocked by: H1, M2

### Đợt 4. Học từ cảnh báo thật

**V1. Đưa cảnh báo vào bộ ảnh (S)**
- Nút "Dùng để huấn luyện" ở cảnh báo, nhất là cảnh báo bị đánh dấu nhầm. Lấy hình gốc từ clip, không lấy ảnh đã vẽ khung.
- Chỉ đưa vào khi có người bấm, không tự lấy.
- Blocked by: D3

**V2. Chạy trọn luồng và hướng dẫn (S)**
- Trên bộ thử: tạo bộ ảnh nhỏ, gán nhãn, học 1 vòng, thi, đưa lên, quay lại. Cập nhật hướng dẫn, ROADMAP, API-CONTRACT.
- Blocked by: H2, H3, M3, V1

### C1. Báo khi camera bị xê dịch (S, làm riêng được)
- Nhớ khung cảnh lúc bình thường, báo khi góc nhìn khác hẳn trong 30 giây, có nút "Góc nhìn này là đúng". Người đi qua hoặc bật tắt đèn không được làm báo nhầm.
- File: `DetectionPoseService/app/streaming/view.py`, trang Tình trạng hệ thống
- Blocked by: không

## Chưa rõ, sẽ tìm hiểu khi tới bước đó
- Có che mặt trong ảnh học hay không. Che thì riêng tư hơn, nhưng phải đo xem có làm AI kém đi không.
- Máy treo sau này có card đồ họa nào. Có card mạnh hơn thì huấn luyện ở đó, laptop chỉ để phát triển.

## Giả định
- Mỗi lúc một người gán nhãn một bộ ảnh.
- Chỉ huấn luyện model tìm đồ vật bằng khung chữ nhật. Model khung xương chưa huấn luyện trong đây.
- Trên laptop này, một lần huấn luyện mất vài giờ. Đo thực tế: khoảng 31 ảnh mỗi giây.
- Ổ C còn 53 GB. Ảnh Docker huấn luyện đã chiếm 11,6 GB, bộ ảnh cần giới hạn dung lượng.
- YOLO theo giấy phép AGPL-3.0, kể cả bản tự huấn luyện. Bán sản phẩm đóng mã nguồn thì phải xem lại.

## Luôn / Không
- Luôn: làm trên `main`; chỉ commit, đẩy lên hoặc đưa lên chạy khi được yêu cầu; ghi nguồn và giấy phép từng bộ ảnh.
- Không: đưa ảnh hoặc model lên GitHub; gửi ảnh ra ngoài; tự lấy hình từ camera thật để học; tự thay model đang chạy; chép mã nguồn hoặc hình ảnh của Q One VA.

## Tiến độ

| Đợt | Trạng thái |
|---|---|
| Model điện thoại (kế hoạch riêng) | Đang huấn luyện, tạm dừng ở vòng 2 trên 18 |
| 1. Quản lý model | M1, M2 đã đưa lên. M3 chờ model điện thoại |
| 2. Bộ ảnh và gán nhãn | Chờ duyệt |
| 3. Huấn luyện | Chờ duyệt |
| 4. Học từ cảnh báo thật | Chờ duyệt |
| C1. Camera bị xê dịch | Đã đưa lên |

## Đã làm, 2026-12-24

**C1.** Cùng một góc nhìn: 0 lần báo nhầm trong 829 lần so, có cả ảnh gần tối và ảnh hồng ngoại. Lệch 3–5% khung hình: nhận ra 99–100%. Nghiêng 6 độ: khoảng 65–72%. Nghiêng 3 độ: phần lớn không nhận ra.

**M1, M2.** Bấm chọn một bản trên trang chưa đổi gì ở camera cho tới khi có M3, và trang ghi rõ điều đó. Thử với model YOLO11s thật (80 loại): nhận đúng người và ghế trong ảnh mẫu, khoảng 0,3–0,5 giây một ảnh trên laptop.

**Đưa lên lúc 21:42.** Lên cùng: luật nhận ngã mới và phần báo khi máy tắt (vẫn tắt vì chưa điền địa chỉ). Dữ liệu còn nguyên, camera nối lại ngay. Bản trước được giữ với nhãn `before-models`, bản sao lưu ở `backups/2026-12-24_21-40-37`.

| Tự quyết trong lúc làm | Vì sao |
|---|---|
| Điểm thi do người thêm model tự điền, để trống được | Chưa có phần thi trong hệ thống, đợt 3 mới có |
| Chọn bản chưa thi hoặc kém hơn vẫn được, sau khi đọc cảnh báo | Có lúc cần thử bản mới dù điểm thấp |
| Vai trò điều hành viên không xem được trang này, trừ khi được cấp quyền | Trang này để đổi AI, không để trông camera |
| Mở model trong tiến trình riêng, không có mật khẩu, có giới hạn | File đến từ bên ngoài |
| Sao lưu chưa chép file model | File nặng tới 200 MB mỗi bản. Phải giữ file `.onnx` gốc ở nơi khác |
