# Kế hoạch: quản lý model, gán nhãn và huấn luyện ngay trên hệ thống

- **Trạng thái:** đã duyệt ngày 2026-12-24. C1, M1, M2 đã xong và đưa lên máy đang chạy cùng ngày. Đợt 2 (D1–D5) đã xong và đưa lên ngày 2026-12-25. Đợt 3 đã viết xong phần hệ thống và đưa lên cùng ngày, máy huấn luyện để tắt; lần huấn luyện thật chờ máy mạnh hơn. M3 chờ model điện thoại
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
| `ModelService` :5109 (Python, FastAPI, schema `model` trong PostgreSQL) | Danh sách model, bộ ảnh, nhãn, AI khoanh sẵn, chấm điểm, lệnh huấn luyện | Hỏng thì camera và cảnh báo vẫn chạy |
| `TrainingWorker` (container có card đồ họa) | Huấn luyện. Mỗi lúc một việc, tự hỏi việc ở `ModelService` | Rất nặng (ảnh Docker ước tính 6–7 GB), chỉ cần ở máy có card. Tắt thì web báo "Máy huấn luyện đang tắt" |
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

Rà lại ngày 2026-12-24, sau khi có M1 và M2. Thứ tự làm: D1, D3, D2, D4, D5. Mỗi bước có test viết trước; cả đợt chỉ chạy trên bộ thử cho tới khi người dùng cho đưa lên.

| Đổi so với bản đầu | Vì sao |
|---|---|
| AI khoanh sẵn chạy bằng CPU ngay trong `ModelService`, không chờ `TrainingWorker` | Đo lại khi làm: khoảng 0,9 giây một ảnh, tức 1.000 ảnh mất khoảng 15 phút. Trong lúc đó camera thật còn 8,6 hình/giây so với 9,3 |
| Video được tách thành ảnh ngay trong trình duyệt | Không phải tải cả video lên, và máy chủ không phải mở video lạ. Trình duyệt không đọc được video thì báo rõ |
| Thêm D5: chấm model bằng ảnh của chính mình | Dùng được ngay khi chưa có huấn luyện, thay cho điểm do người tự điền |
| Nhập tệp zip có nhãn sẵn dời sang đầu đợt 3 | Chỉ cần khi huấn luyện bằng bộ ảnh công khai, và tệp zip lạ cần thêm nhiều lớp chặn |
| Ảnh đã vào phần thi thì ở phần thi mãi, kể cả ở bản chốt sau | Nếu không, bản sau sẽ học đúng những ảnh dùng để thi |

**D1. Tạo bộ ảnh (M)**
- Bộ ảnh có tên, các loại vật cần khoanh, nguồn và giấy phép. Thêm nhiều ảnh một lúc, hoặc một video với số giây giữa hai ảnh.
- Mỗi ảnh thuộc một **nguồn**: cùng video, hoặc cùng nơi và ngày do người thêm ghi. D4 cần thông tin này.
- Ảnh được mở trong tiến trình riêng như file model, thu về tối đa 1920 điểm và lưu lại thành JPEG. Vị trí chụp (GPS) nằm trong ảnh bị bỏ. Ảnh trùng thì bỏ qua và báo số lượng.
- Giới hạn: 10 GB cho mọi bộ ảnh, và ngừng nhận khi ổ đĩa còn dưới 5 GB.
- File: `ModelService/app/{datasets,pictures}.py`, `store.py`, `probe.py`; `web/src/modules/datasets/`; volume `lv_datasets_dev`
- Kiểm tra: ảnh hỏng, ảnh xoay, ảnh trùng, hết chỗ, thiếu quyền, hai người thêm cùng lúc; xóa bộ ảnh thì file cũng mất
- Blocked by: M1

**D2. AI khoanh sẵn (S)**
- Chọn một model ở trang Model AI, ghép loại của model với loại của bộ ảnh (ví dụ "cell phone" là "Điện thoại") và chọn mức chắc chắn.
- Chỉ đụng tới ảnh chưa ai xem. Có tiến độ và nút dừng; khởi động lại dịch vụ thì làm tiếp. Chạy với mức ưu tiên thấp nhất để nhường camera.
- Kiểm tra: không ghi đè khung người đã vẽ; dừng và chạy tiếp không sót, không lặp; camera thật chậm đi không quá 10%
- Blocked by: D1

**D3. Màn hình sửa nhãn (M)**
- Kéo để vẽ khung, kéo góc để chỉnh, đổi loại, xóa, hoàn tác. Khung AI vẽ và khung người vẽ khác màu và khác nét.
- Mỗi ảnh kết thúc bằng **Duyệt**, **Không có gì** hoặc **Không chắc**, rồi tự sang ảnh sau. Có phím tắt cho mọi việc.
- Lọc: chưa xem, AI phân vân, không chắc. Tự lưu; hai người sửa cùng một ảnh thì người sau được báo, không ghi đè.
- Dành cho máy tính. Trên điện thoại chỉ xem và duyệt.
- File: `web/src/modules/datasets/{pages,components,domain}`
- Kiểm tra: khung lưu đúng chỗ ở ảnh ngang, dọc, rất to; chỉ dùng bàn phím vẫn làm được
- Blocked by: D1

**D4. Chốt bản, chia phần, tải về (S)**
- Chỉ lấy ảnh đã duyệt. Chia theo nguồn: khoảng 70% để học, 15% để chỉnh, 15% để thi. Cần ít nhất 3 nguồn; thiếu thì nói rõ thiếu gì.
- Bản đã chốt không sửa được. Muốn sửa thì chốt bản mới.
- Nút **Tải về** cho tệp zip theo chuẩn YOLO: vừa là bản sao lưu ảnh, vừa dùng được với phần mềm khác.
- Kiểm tra: không nguồn nào nằm ở hai phần; phần thi của bản cũ không lọt sang phần học của bản mới
- Blocked by: D3

**D5. Chấm model bằng phần thi (S)**
- Chọn một model và một bản đã chốt, hệ thống tính **Tìm ra** và **Báo đúng**. Khung trùng nhau từ một nửa trở lên thì tính là đúng.
- Trang Model AI ghi rõ điểm nào do hệ thống chấm, điểm nào do người điền. Đếm số lần mỗi phần thi đã được dùng, vì thi nhiều lần thì điểm bớt đáng tin.
- Kiểm tra: đối chiếu với bộ nhãn nhỏ tính tay
- Blocked by: D2, D4

**Kiểm tra trọn luồng:** `ModelService/tests/verify_datasets.py` đi từ thêm ảnh tới chấm điểm qua web và Gateway trên bộ thử; 11 bài cũ vẫn đạt. Cập nhật hướng dẫn, ROADMAP, API-CONTRACT.

**Giới hạn cần biết**
- AI có sẵn chỉ đỡ một phần việc. Trên 71 ảnh công khai, ở mức chắc chắn 10%, nó khoanh đúng 19 trên 29 điện thoại và khoanh thừa 22 chỗ. Bạn vẽ thêm phần thiếu và xóa phần thừa.
- Sao lưu hằng ngày giữ nhãn, không giữ ảnh. Phải bấm **Tải về** để giữ ảnh.
- Có nhãn chưa làm AI giỏi lên. Việc đó cần đợt 3.

### Đợt 3. Huấn luyện

Rà lại ngày 2026-12-25, sau khi đợt 2 chạy. Đã đo thử trên card GTX 1650 của laptop. Thứ tự làm: H1, H2, H3, H4, H0, H5. Mỗi bước có test viết trước; cả đợt chỉ chạy trên bộ thử cho tới khi người dùng cho đưa lên.

**Đo được gì**

| Câu hỏi | Kết quả |
|---|---|
| Dừng rồi học tiếp có được không? | **Cách có sẵn của Ultralytics 8.3.253 làm hỏng model.** Học liền 5 vòng: điểm mAP50 lên 39%. Dừng sau vòng 2 rồi học tiếp: điểm về 0%, đến vòng 5 vẫn chỉ 0,2%. Lý do: file lưu rút gọn trạng thái học xuống 16 bit, làm 36% số rất nhỏ thành 0 |
| Sửa được không? | **Được.** Lưu đủ 32 bit rồi học tiếp: vòng 3, 4, 5 đạt 27%, 30%, 38% |
| Máy tắt đột ngột thì sao? | Mất vòng đang học. Có một lần tắt trước khi vòng đầu lưu xong nên không còn gì để học tiếp |
| Huấn luyện làm camera chậm bao nhiêu? | Camera đang rút dây nên đo bằng một bản AI khung xương chạy riêng. Với 2 luồng chuẩn bị ảnh: chậm 11%. Với 6 luồng như lần trước: chậm 20% |
| Ít luồng hơn thì học chậm hơn không? | Không thấy khác. Từ 1 đến 6 luồng đều khoảng 20–23 ảnh mỗi giây, vì card đồ họa là chỗ nghẽn |
| Nhập 22.879 ảnh của FPI-Det mất bao lâu? | Theo cách của đợt 2 (mỗi ảnh một tiến trình): 2,6 ảnh mỗi giây, tức gần 2,5 giờ. Quá chậm |

Bài đo học tiếp dùng 240 ảnh, đủ để thấy lỗi và cách sửa. Điểm ở đây không nói lên model giỏi hay kém.

| Đổi so với bản đầu | Vì sao |
|---|---|
| Tự lưu trạng thái học đủ độ chính xác, giữ hai bản lưu gần nhất | Xem bảng trên |
| `TrainingWorker` **tự hỏi việc** ở `ModelService`, không dùng Redis, không nối vào cơ sở dữ liệu, không chung ổ ảnh | Ít thứ phải giữ khớp nhau. Sau này máy có card nằm ở chỗ khác vẫn dùng được, chỉ cần tới được `ModelService` |
| Huấn luyện có bảng riêng, không dùng chung hàng việc với AI khoanh sẵn | Hàng đó mỗi lúc chỉ cho một việc. Huấn luyện mấy giờ sẽ chặn việc khoanh ảnh |
| Tệp zip được mở **ngay trong trình duyệt**, gửi từng nhóm ảnh | Web chỉ nhận tới 200 MB một lần, bộ FPI-Det nặng 1,1 GB. Máy chủ cũng không phải mở tệp zip lạ |
| Mức chắc chắn được chọn bằng phần chỉnh, không bằng phần thi | Chọn trên phần thi thì điểm thi cao hơn thực tế |
| Điểm thi hiện theo từng nguồn ảnh | Trộn ít ảnh của mình với nhiều ảnh công khai thì điểm chung che mất chuyện model kém ở phòng mình |
| Bỏ "chạy thử ngắn rồi mới bắt đầu" | Thời gian dự kiến tính từ lần học trước, rồi sửa lại sau phút đầu. Dừng lúc nào cũng được |

**H1. Lệnh huấn luyện ở `ModelService` (M)**
- Bảng `model.trainings`: bản đã chốt, model gốc, cỡ ảnh, số vòng, trạng thái (chờ, đang học, tạm dừng, xong, lỗi, đã dừng), điểm từng vòng. Mỗi lúc một lần huấn luyện.
- Đường riêng cho máy huấn luyện nằm ngoài `/api`, nên Gateway không mở ra ngoài, và phải có khóa nội bộ. Máy huấn luyện tải phần học và phần chỉnh; **không bao giờ nhận phần thi**.
- Không thấy máy huấn luyện hỏi việc trong 30 giây thì ghi là "đang tắt". Việc này không làm báo động hệ thống.
- File: `ModelService/app/{trainings,store,releases,main}.py`, `tests/test_trainings.py`
- Kiểm tra: thiếu quyền, sai khóa; gọi qua Gateway thì không thấy đường nội bộ; gói tải về không có ảnh thi; hai người bấm cùng lúc chỉ ra một lần học
- Blocked by: D4

**H2. `TrainingWorker` (M)**
- Container riêng, chỉ bật khi muốn (compose profile `train`), nên máy không có card vẫn chạy phần còn lại như thường. Rảnh thì không chiếm card.
- Học trong tiến trình con: 2 luồng chuẩn bị ảnh, ưu tiên thấp nhất. Hết bộ nhớ card thì tự giảm số ảnh mỗi lượt và học tiếp. Tiến trình con chết hoặc đứng im thì mở lại từ bản lưu.
- **Tạm dừng** có hiệu lực khi hết vòng đang học, và trang ghi còn khoảng mấy phút. Gập máy ngay cũng được, chỉ mất vòng đang dở.
- Tạm ngưng trong lúc AI khoanh sẵn hoặc chấm model, để camera không gánh hai việc nặng cùng lúc.
- Xong thì xuất `.onnx`, gửi về `ModelService` qua đúng bước kiểm tra file của M1, rồi xóa bản ảnh đã tải.
- Model gốc: chỉ YOLO11s, có mã kiểm tra, nằm sẵn trong ảnh Docker. Lúc chạy không ra internet.
- File: `TrainingWorker/`, `docker-compose.{dev,test}.yml`, `.github/workflows/test.yml`
- Kiểm tra: tắt ngang ở đầu, giữa vòng và **đúng lúc đang lưu** rồi học tiếp, điểm không được rơi về 0; giả hết bộ nhớ card; mất kết nối `ModelService` 5 phút; tên loại có dấu tiếng Việt đi hết đường tới `.onnx`
- Blocked by: H1, và bạn đồng ý tải thư viện

**H3. Thi và so với bản đang chọn (S)**
- Học xong thì tự chấm: chọn mức chắc chắn trên phần chỉnh, rồi thi bằng cách chấm ở D5. Nếu có bản đang chọn cùng mục đích thì chấm cả bản đó trên cùng phần thi.
- Hiện điểm chung, điểm từng loại, điểm từng nguồn ảnh. Bản mới vào danh sách với trạng thái "chờ duyệt", **không bao giờ tự thay bản đang chọn**.
- File: `ModelService/app/{jobs,scoring}.py`, `web/src/modules/models/`
- Kiểm tra: đối chiếu với bộ nhỏ tính tay; mức chắc chắn không đổi khi đổi ảnh ở phần thi
- Blocked by: H2, D5

**H4. Trang huấn luyện (M)**
- Chọn bản đã chốt, cỡ ảnh ("Nhanh" 416 hoặc "Kỹ" 640) và số vòng. Hiện thời gian dự kiến, tiến độ, điểm từng vòng; nút Tạm dừng, Học tiếp, Dừng hẳn.
- Máy huấn luyện đang tắt thì nói rõ và chỉ cách bật. Ít ảnh quá thì cảnh báo trước khi bắt đầu.
- File: `web/src/modules/training/`, `navigation.ts` (mục đang ghi "Sắp có"), `router/index.ts`, `UserGuide.vue`
- Blocked by: H1, H3

**H0. Nhập bộ ảnh có nhãn sẵn (M)**
- Đọc tệp zip kiểu YOLO trong trình duyệt, ghép tên loại, rồi gửi mỗi lần một nhóm ảnh. `ModelService` xử lý cả nhóm trong một tiến trình. Đứt giữa chừng thì chọn lại tệp, ảnh đã có được bỏ qua.
- Giữ nguyên cách chia học, chỉnh, thi có sẵn trong tệp. Tách dòng nhãn dính nhau như lỗi đã gặp ở FPI-Det; dòng sai thì đếm và báo, không đoán.
- Nhập lại được tệp **Tải về** của chính mình, nên tệp đó trở thành bản sao lưu dùng được thật.
- File: `web/src/modules/datasets/domain/zip.ts`, `ModelService/app/{datasets,picture,pictures}.py`
- Kiểm tra: tải về rồi nhập lại thì ảnh, khung và cách chia giống hệt; tệp hỏng, tên tệp lạ, tệp phình to; tốc độ từ 15 ảnh mỗi giây với ảnh cỡ FPI-Det
- Blocked by: D4

**H5. Thử trọn luồng (S)**
- Bài `verify_training.py` trên bộ thử: chốt bản, học 2 vòng, tạm dừng, học tiếp, thi, hiện trên trang Model AI. Bài này cần card đồ họa nên chỉ chạy trên máy có card. Cập nhật hướng dẫn, ROADMAP, API-CONTRACT.
- Đo lại với **camera thật**: chậm không quá 10%. Vượt thì cho nghỉ xen giữa các lượt, như đã làm với AI khoanh sẵn.
- Blocked by: H0, H4. Phần đo cần camera được cắm lại

**Cần bạn duyệt**

| Vấn đề | Đề xuất | Lựa chọn khác | Vì sao |
|---|---|---|---|
| Tải thư viện huấn luyện cho container mới | **Tải khoảng 3 GB** từ pytorch.org, PyPI, và YOLO11s 19 MB từ GitHub của Ultralytics | Dùng tạm ảnh Docker `lv-train-phone:tmp` 11,6 GB | Ảnh tạm dựa trên bản nhận diện khung xương, máy khác không dựng lại được. Ảnh mới ước tính 6–7 GB, ổ C còn 55 GB |
| Lần học điện thoại đang dừng ở vòng 2 trên 18 | **Bỏ, học lại từ đầu** khi trang huấn luyện xong. Chỉ mất 24 phút đã học | Học tiếp bằng `resume.sh` | File lưu đó cũng có 23% số bị làm tròn về 0, nên học tiếp nhiều khả năng hỏng |

**Giới hạn cần biết**
- Xong đợt 3 thì có model mới và biết điểm của nó, nhưng **camera vẫn chưa dùng model đó**. Muốn dùng phải có M3 và `DetectionPhoneService`.
- Trên laptop, 18 vòng với 18.800 ảnh mất khoảng 4–5 giờ. Vài trăm ảnh thì mỗi vòng dưới một phút.
- Vài trăm ảnh của riêng mình thường chưa đủ. Nên nhập một bộ công khai rồi thêm ảnh ở phòng mình vào cùng bộ.
- Bản lưu và ảnh tạm của máy huấn luyện nằm trong ổ ảo Docker, không nằm trong sao lưu hằng ngày.

**Đã làm tới đâu (2026-12-25)**

Người dùng duyệt đợt 3 và việc tải, sau đó dặn: laptop không đủ sức huấn luyện, xây xong hệ thống trước.

| Phần | Kết quả |
|---|---|
| H1, H3 | Xong: 17 bài kiểm tra trên cơ sở dữ liệu thật. Với máy huấn luyện giả, đi hết đường từ bấm nút tới model mới trong danh sách |
| H2 | Mã xong: 16 bài với tiến trình giả. Ảnh Docker 3,5 GB, ít hơn ước tính. Xuất `.onnx` khi không có mạng, tên có dấu còn nguyên |
| H4 | Xong, xem ở cỡ máy tính và điện thoại |
| H0 | Xong: file Tải về nhập lại giống hệt; 25 đến 40 ảnh mỗi giây |
| H5 | Bài `verify_training.py` đã viết. **Chưa chạy hết lần nào** |

Trước khi dừng, card GTX 1650 đã học 4 vòng trên ảnh vẽ sẵn, gồm một lần tạm dừng rồi học tiếp: điểm 98, 98, 95, 97%, không rơi về 0. Bị tắt ngang ở vòng 5 thì nó mở lại đúng từ vòng 5, nhưng chưa học xong vòng đó. Tốc độ 19 ảnh mỗi giây, nhưng chỉ còn 2 đến 3,5 khi máy hết bộ nhớ.

Còn phải kiểm chứng trên máy đủ mạnh, bằng `python scripts/test_stack.py verify training`:
- Sau khi bị tắt ngang, điểm có giữ được và học tới hết không; và cắt đúng lúc đang lưu, với phần học thật.
- Một model học thật đi hết đường: xuất, gửi, tự chấm, có điểm tốt.
- Card đời mới hơn: thư viện có bước tự thử độ chính xác mà GTX 16xx bỏ qua. Bước này muốn tải thêm file, và ở đây không có mạng.
- Camera thật chậm đi bao nhiêu khi đang học (đích: không quá 10%).

### Đợt 4. Học từ cảnh báo thật

**V1. Đưa cảnh báo vào bộ ảnh (S)**
- Nút "Dùng để huấn luyện" ở cảnh báo, nhất là cảnh báo bị đánh dấu nhầm. Lấy hình gốc từ clip, không lấy ảnh đã vẽ khung.
- Chỉ đưa vào khi có người bấm, không tự lấy.
- Blocked by: D3

**V2. Chạy trọn luồng và hướng dẫn (S)**
- Trên bộ thử: tạo bộ ảnh nhỏ, gán nhãn, học 1 vòng, thi, đưa lên, quay lại. Cập nhật hướng dẫn, ROADMAP, API-CONTRACT.
- Blocked by: H4, H5, M3, V1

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
- Trên laptop này, một lần huấn luyện mất vài giờ. Đo thực tế: 20–31 ảnh mỗi giây, tùy máy đang bận hay rảnh.
- Ổ C còn 58 GB. Ảnh Docker huấn luyện đã chiếm 11,6 GB, nên bộ ảnh giới hạn 10 GB.
- YOLO theo giấy phép AGPL-3.0, kể cả bản tự huấn luyện. Bán sản phẩm đóng mã nguồn thì phải xem lại.

## Luôn / Không
- Luôn: làm trên `main`; chỉ commit, đẩy lên hoặc đưa lên chạy khi được yêu cầu; ghi nguồn và giấy phép từng bộ ảnh.
- Không: đưa ảnh hoặc model lên GitHub; gửi ảnh ra ngoài; tự lấy hình từ camera thật để học; tự thay model đang chạy; chép mã nguồn hoặc hình ảnh của Q One VA.

## Tiến độ

| Đợt | Trạng thái |
|---|---|
| Model điện thoại (kế hoạch riêng) | Tạm dừng ở vòng 2 trên 18. Không học tiếp được từ file lưu này, xem đợt 3 |
| 1. Quản lý model | M1, M2 đã đưa lên. M3 chờ model điện thoại |
| 2. Bộ ảnh và gán nhãn | D1–D5 đã đưa lên ngày 2026-12-25 |
| 3. Huấn luyện | Đã rà lại và đo thử ngày 2026-12-25, chờ duyệt |
| 4. Học từ cảnh báo thật | Chờ duyệt |
| C1. Camera bị xê dịch | Đã đưa lên |

## Đã làm, 2026-12-24

**C1.** Cùng một góc nhìn: 0 lần báo nhầm trong 829 lần so, có cả ảnh gần tối và ảnh hồng ngoại. Lệch 3–5% khung hình: nhận ra 99–100%. Nghiêng 6 độ: khoảng 65–72%. Nghiêng 3 độ: phần lớn không nhận ra.

**M1, M2.** Bấm chọn một bản trên trang chưa đổi gì ở camera cho tới khi có M3, và trang ghi rõ điều đó. Thử với model YOLO11s thật (80 loại): nhận đúng người và ghế trong ảnh mẫu, khoảng 0,3–0,5 giây một ảnh trên laptop.

**Đưa lên lúc 21:42.** Lên cùng: luật nhận ngã mới và phần báo khi máy tắt (vẫn tắt vì chưa điền địa chỉ). Dữ liệu còn nguyên, camera nối lại ngay. Bản trước được giữ với nhãn `before-models`, bản sao lưu ở `backups/2026-12-24_21-40-37`.

**Đợt 2, trên bộ thử.** Vẽ bằng chuột trên ảnh ngang, ảnh dọc đã phóng to và ảnh 4000 × 3000: khung lưu lệch không quá 3 điểm ảnh. Làm hết bằng bàn phím được. Hai người sửa cùng một ảnh: người sau được báo và thấy bản mới. Tải một bản 190 MB qua đường mạng chậm mất gần 2 phút, file vẫn đủ. AI khoanh làm camera thật giảm trung bình từ 9,3 xuống 8,6 hình/giây (5 lượt đo xen kẽ, lượt kém nhất giảm 13%).

| Tự quyết trong lúc làm | Vì sao |
|---|---|
| AI nghỉ sau mỗi ảnh đúng bằng thời gian vừa chạy | Chạy liền tay thì có lượt camera mất tới 15% số hình. Hạ phần CPU của container đã thử và không giúp gì |
| Ảnh đã mở và sửa nhưng chưa bấm Duyệt ghi là "Chưa duyệt", và AI không vẽ đè lên | "Chưa xem" là sai với ảnh đã có người sửa |
| Loại của bộ ảnh đổi tên và thêm được, không bớt được | Khung cũ trỏ tới loại theo thứ tự |
| Điểm do hệ thống đo được ưu tiên hơn điểm người điền trên trang Model AI | Điểm tự điền không kiểm chứng được |

**Đưa đợt 2 lên lúc 08:07 ngày 2026-12-25.** Chỉ `model-service` và `web` khởi động lại. Số dòng của mọi bảng cũ không đổi, thêm sáu bảng trống. Bản trước giữ với nhãn `before-datasets`, bản sao lưu ở `backups/2026-12-25_08-06-54`. Camera đã mất kết nối từ 08:03 vì bộ USB-LAN không cắm vào máy, nên chưa đo lại được tốc độ camera sau khi đưa lên.

**Còn hở:** mức chặn "ổ đĩa còn dưới 5 GB" đo ổ ảo của Docker. Trên laptop, ổ ảo báo còn hơn 800 GB trong khi ổ C còn 55 GB, nên mức chặn này không có tác dụng ở đây. Giới hạn 10 GB cho mọi bộ ảnh vẫn có tác dụng.

Riêng C1, M1 và M2:

| Tự quyết trong lúc làm | Vì sao |
|---|---|
| Điểm thi do người thêm model tự điền, để trống được | Chưa có phần thi trong hệ thống, đợt 3 mới có |
| Chọn bản chưa thi hoặc kém hơn vẫn được, sau khi đọc cảnh báo | Có lúc cần thử bản mới dù điểm thấp |
| Vai trò điều hành viên không xem được trang này, trừ khi được cấp quyền | Trang này để đổi AI, không để trông camera |
| Mở model trong tiến trình riêng, không có mật khẩu, có giới hạn | File đến từ bên ngoài |
| Sao lưu chưa chép file model | File nặng tới 200 MB mỗi bản. Phải giữ file `.onnx` gốc ở nơi khác |
