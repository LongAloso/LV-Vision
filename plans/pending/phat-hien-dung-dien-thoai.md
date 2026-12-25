# Kế hoạch: phát hiện dùng điện thoại

- **Trạng thái:** duyệt ngày 2026-12-24. T1 xong. Đổi hướng cùng ngày theo ý người dùng: làm kiểu **cầm máy nhìn màn hình** trước. T2: AI có sẵn **chưa đạt**, đang huấn luyện trên card đồ họa. Chưa sửa code
- **Ngày lập:** 2026-12-24
- **Ticket:** chưa có
- **Nối tiếp:** [ROADMAP](../../docs/ROADMAP.md) mục 8

## Mục tiêu

| Hành vi | Báo khi nào | Người dùng đặt | Mặc định | Mức độ |
|---|---|---|---|---|
| `PHONE_USE` (Dùng điện thoại) | Người trong vùng **cầm điện thoại trước mặt** (nhắn tin, lướt, chơi), liên tục | Vùng, số giây, giờ theo dõi | 10 giây | Cảnh báo |

- **Gọi điện áp tai làm sau**, bằng luật "cổ tay sát tai" tìm được ở T1. Hai kiểu cần hai cách nhận ra khác nhau.
- **Không báo:** điện thoại nằm trên bàn, cầm lên rồi bỏ xuống ngay, người đứng ngoài vùng.
- **Không thấy rõ thì không báo:** quay lưng, tay bị che, đứng quá xa được coi là "chưa biết".

## Cách hoạt động

```text
Camera ─► DetectionPoseService ── cắt vùng đầu và tay ──► DetectionPhoneService
           thấy người, cổ tay,    ◄── "điện thoại ở đâu, ──  chỉ trả lời về
           xét vùng, đếm giây          chắc bao nhiêu"       một tấm hình
                    │
                    └─► cảnh báo, ảnh, clip, Zalo như hiện nay
```

- **Vì sao phải cắt hình:** ước tính từ video quay phòng, điện thoại dài khoảng 63 điểm ảnh trên hình gốc, nhưng chỉ còn khoảng 14 khi cả hình được thu nhỏ cho AI. Cắt từ hình gốc thì giữ được kích thước thật.
- `DetectionPhoneService` là microservice riêng, cổng 8015, theo nguyên tắc mỗi mô hình một service. Nó hỏng thì chỉ mất cảnh báo điện thoại.
- Chỉ hỏi về người đang ở trong vùng có bật luật này, khoảng một lần mỗi giây. Không có vùng nào thì không tốn thêm máy.
- [Đồ bảo hộ](nhan-dien-do-bao-ho.md) sau này dùng lại được đúng đường "cắt hình rồi hỏi AI thứ hai".

## Mô hình và dữ liệu

| Thứ | Dùng làm gì | Tải |
|---|---|---|
| YOLO11s, bản học sẵn 80 loại vật, có "cell phone" | Thử ngay, có thể không cần huấn luyện | 19 MB, từ GitHub của Ultralytics |
| GMDCSA-24, đã có sẵn | Thử nhanh, xem bảng dưới | Không phải tải |
| [FPI-Det](https://github.com/KvCgRv/FPI-Det) | 22.879 ảnh, 10.255 điện thoại được khoanh, có góc camera giám sát. Để chấm, và huấn luyện nếu cần | 1,1 GB, từ Google Drive của tác giả. Dùng ở bước T2 |

GMDCSA-24 có gì:

| Nhóm | Số đoạn |
|---|---|
| Đang gọi điện hoặc xem điện thoại | 4 (43 giây, 3 người) |
| Nhặt điện thoại lên, không tính vào điểm | 3 |
| Cầm thứ dễ nhầm: sách, báo, chai nước, bánh | 37 |
| Không cầm gì, hoặc ngã | 116 |

Bộ này đo **báo nhầm** khá tốt, nhưng chỉ 4 đoạn có điện thoại nên **không đủ** để nói "bắt được bao nhiêu phần trăm".

## Các bước

### T1. Thử nhanh mô hình có sẵn (S)
- Đổi mô hình sang OpenVINO, cắt vùng đầu và tay từ các đoạn GMDCSA-24, đo nhận ra và báo nhầm. Thử ngoài service, không sửa code đang có.
- So hai cách: đưa cả hình và đưa hình cắt, để biết việc cắt có đáng không.
- **Đi tiếp khi:** bắt được ít nhất 3 trong 4 đoạn dùng điện thoại, và báo nhầm không quá 3 trong 153 đoạn không có điện thoại. Chấm với mức 5 giây vì các đoạn này rất ngắn.
- **Điểm dừng:** báo bạn con số. Không đạt thì bàn T2 hoặc bỏ, chưa viết service.
- Blocked by: bạn đồng ý tải YOLO11s

### T2. Chấm trên FPI-Det, chỉ huấn luyện nếu cần (M)
- Tải 1,1 GB vào `DetectionPoseService/eval-data/` (git bỏ qua). Google báo tệp quá lớn nên không quét vi-rút được: chỉ lấy ảnh và nhãn ra, không chạy gì trong đó.
- Xem giấy phép và ảnh trước, để riêng phần thi trước khi chỉnh bất cứ gì.
- Chấm mô hình có sẵn: tìm người bằng khung xương, cắt hình, hỏi có điện thoại trong tay không. Đo riêng theo kích thước điện thoại, vì camera gắn xa thấy máy nhỏ hơn ảnh chụp.
- **Đạt khi**, trên phần thi, với điện thoại dài từ 30 điểm ảnh: nhận ra từ 80% người đang cầm máy trước mặt, và từ 90% lần nói "có" là đúng. Báo nhầm trên GMDCSA-24 không quá 3 trong 153 đoạn.
- Không đạt thì huấn luyện thêm trên card GTX 1650 rồi thi một lần. Cần thêm PyTorch cho card đồ họa, khoảng 3 GB, từ pytorch.org và PyPI; bản kế hoạch đầu đã thiếu khoản này. **Quá một đêm thì dừng, bàn lại.**
- **Điểm dừng:** vẫn không đạt thì báo đúng con số và chưa viết service.
- Blocked by: bạn đồng ý tải

### T3. `DetectionPhoneService` (M)
- Nhận một hình cắt, trả vị trí và độ chắc chắn của điện thoại. Chỉ nhận lời gọi nội bộ có khóa, không lưu hình.
- Có `/health`, Dockerfile, test, và hiện trên trang Tình trạng hệ thống.
- File: `DetectionPhoneService/`, `docker-compose.dev.yml`, `docker-compose.test.yml`, `SystemService/app/{main,outside}.py`, `web/src/modules/system/domain/services.ts`, `.github/workflows/test.yml`
- Blocked by: T2

### T4. Luật mới trong service khung xương (M)
- Hỏi ở luồng riêng: service mới chậm hoặc hỏng thì các cảnh báo khác **không bị chậm theo**. Không có trả lời, hoặc câu trả lời đã cũ, nghĩa là "chưa biết".
- Điện thoại phải ở gần cổ tay **của chính người đó**. Người ngồi cạnh dùng điện thoại thì không tính.
- Ảnh cảnh báo khoanh cả người và điện thoại.
- File: `app/domain/rules.py`, `app/application/scenario_runtime.py`, `app/streaming/reader.py`, `app/infrastructure/evidence_store.py`, file mới để gọi service, test
- Kiểm tra: test viết trước; toàn bộ test cũ vẫn đạt; tắt service mới giữa chừng, tốc độ service khung xương không đổi; đo CPU khi có 1 và 3 người trong vùng
- Blocked by: T3

### T5. Danh mục, vẽ vùng, hướng dẫn (S)
- Hành vi hiện trong danh mục, form vẽ vùng, báo cáo và tin Zalo.
- File: `CameraService/app/services/scenario_service.py`, `AlertService/app/store.py`, `web/src/core/behaviors.ts`, `UserGuide.vue`, `docs/API-CONTRACT.md`, `docs/ROADMAP.md`, bài học Phase 3
- Blocked by: T4

### T6. Chạy trọn luồng trên bộ thử (S)
- Thêm bài thử vào `scripts/test_stack.py`: phát video qua camera giả, có cảnh báo khi dùng điện thoại, không có khi đọc sách, tắt service thì phần còn lại vẫn chạy.
- Blocked by: T5

**Kế hoạch dừng ở đây.** Hệ thống đang chạy trên laptop không bị thay đổi.

### T7. Đưa lên và thử thật (S) — chỉ khi bạn yêu cầu
- Sao lưu, giữ bản cũ để quay lại.
- Thử trước camera thật: gọi điện, nhắn tin, cầm ví, chống tay lên má, quay lưng, đứng xa, trong tối.
- Đưa lên sẽ mang theo [luật nhận ngã mới](nang-nhan-nga.md) chưa thi, vì cùng nằm trong service khung xương.
- Blocked by: T6 và bạn đồng ý đưa lên

## Kết quả T1 (2026-12-24)

Đo trên 160 đoạn GMDCSA-24, mỗi giây nhìn hai lần, báo khi có dấu hiệu liên tục 5 giây.

| Cách nhận ra | Đoạn có điện thoại | Báo nhầm |
|---|---|---|
| YOLO11s có sẵn, cả hình | 0 trên 4 | 0 trên 153 |
| YOLO11s có sẵn, hình cắt | 0 trên 4 | 0 trên 153 |
| **Cổ tay giữ sát tai, thân thẳng đứng** (từ khung xương, không cần AI mới) | **3 trên 3 đoạn gọi điện** | 1 trên 153 |

- Báo nhầm bằng 0 của YOLO11s không phải điểm tốt: nó gần như không bao giờ nói "có điện thoại". Hạ mức chắc chắn xuống 0,1 vẫn không bắt được đoạn nào.
- Không phải lỗi bài đo: bản gốc và bản OpenVINO cho cùng số, nó vẫn thấy chai và sách, và mắt người thấy được điện thoại trong ba đoạn gọi điện.
- Cắt sát từng bàn tay cũng không giúp: cao nhất 0,32, chỉ một lần nhìn.
- Đoạn thứ tư gần như toàn là đọc sách. Bộ này **không có đoạn nhắn tin rõ ràng**, nên chưa biết gì về việc nhìn màn hình.
- Luật "cổ tay sát tai": khoảng cách dưới 0,5 chiều dài thân. Lần báo nhầm duy nhất là người ăn bánh và uống nước. Trên 7 đoạn phòng thật, lâu nhất 0,5 giây, nên không báo.
- Con số này **lạc quan**: chỉ có 3 đoạn, và luật được chỉnh trên chính các đoạn đó. Luật cũng không biết trong tay có điện thoại hay không, nên người chống tay lên má lâu có thể bị báo nhầm.
- Tốc độ YOLO11s khi chạy một mình: khoảng 44 ms mỗi hình cắt.

### Thử thêm với ảnh minh họa người dùng gửi (2026-12-24)

Ảnh có hai người cầm máy trước mặt. Thu nhỏ dần ảnh cắt để giả lập đứng xa camera, ghi độ chắc chắn cao nhất trong ba cỡ đưa vào AI:

| Điện thoại dài khoảng | Người giữa, thấy rõ máy | Người bên phải, máy nghiêng và bị tay che |
|---|---|---|
| 60 điểm ảnh | 0,82 | 0,45 |
| 45 | 0,81 | 0,42 |
| 30 | 0,67 | 0,21 |
| 22 | 0,69 | 0,14 |
| 16 | 0,40 | 0 |
| 11 | 0,10 | 0 |

- Kiểu này **khả quan hơn hẳn gọi điện**. Ở phòng thật, điện thoại ước tính dài khoảng 63 điểm ảnh.
- Mới là **một tấm ảnh chụp rõ nét**, không phải hình camera gắn cao, nên chưa kết luận được. T2 trả lời điều này.

### T2, phần một: AI có sẵn trên FPI-Det (2026-12-24)

- Đã tải đủ 22.879 ảnh (18.800 học, 1.730 kiểm tra, 2.349 thi), không có tệp lạ. Tệp nằm trong `DetectionPoseService/eval-data/fpidet/`, git bỏ qua.
- **Hợp với hệ thống:** phần lớn là góc camera giám sát, ảnh đã cắt quanh từng người, mặt đã che sẵn. Nửa số điện thoại dài trên 57 điểm ảnh, gần bằng ước tính 63 ở phòng thật.
- Nhãn có hơn 200 dòng dính hai, ba điện thoại vào một dòng, phải tách ra trước khi huấn luyện.

Chấm trên một nửa phần kiểm tra (865 ảnh, 388 điện thoại từ 30 điểm ảnh), hình đưa vào AI cỡ 416:

| Mức chắc chắn | Nhận ra | Riêng máy cầm thấp hơn đầu | Nói "có" là đúng |
|---|---|---|---|
| 0,1 | 61% | 64% | 67% |
| 0,3 | 42% | 39% | 80% |
| 0,5 | 25% | 28% | 84% |

- Mục tiêu là 80% và 90%, nên **chưa đạt**. Không mức nào đạt được cả hai.
- **Phần thi chưa dùng tới**, để dành cho mô hình đã huấn luyện, thi đúng một lần.
- Cùng người, cùng nơi xuất hiện nhiều lần trong bộ này, nên điểm thi có thể cao hơn thực tế. Trước khi thi phải tìm ảnh gần giống giữa phần học và phần thi, rồi báo riêng điểm của những ảnh không giống.
- Học bằng CPU: đo được 5,3 ảnh mỗi giây với YOLO11s cỡ 320, tức khoảng một giờ cho mỗi vòng học.

## Quyết định cần bạn duyệt

| Vấn đề | Đề xuất | Lựa chọn khác | Vì sao |
|---|---|---|---|
| Bắt đầu bằng gì | **Thử mô hình có sẵn trước** | Tải dữ liệu và huấn luyện ngay | 19 MB là đủ để biết hướng này có đáng làm không |
| Service riêng hay gộp vào service khung xương | **Service riêng** | Gộp cho đỡ một lần gọi | Đúng nguyên tắc đã chốt; hỏng thì không kéo theo ngồi, ngã, vùng cấm |
| Kiểu dùng làm trước | **Cầm máy nhìn màn hình**, người dùng chọn ngày 2026-12-24 | Gọi điện trước | Đây là kiểu người dùng cần bắt nhất |

## Giả định

- Camera đủ gần để thấy tay. Người chỉ cao khoảng một phần tư hình hoặc nhỏ hơn thì nhiều khả năng ra "chưa biết"; T4 sẽ đo mức nhỏ nhất dùng được.
- Trong tối, camera chuyển hình đen trắng, dự kiến kém hơn ban ngày. FPI-Det chưa rõ có ảnh như vậy hay không.
- FPI-Det ghi giấy phép MIT, nhưng ảnh gốc lấy từ một cuộc thi và nhiều nguồn khác. Chỉ dùng để chấm và huấn luyện trên máy, không đăng lại ảnh.
- YOLO theo giấy phép AGPL-3.0, giống mô hình đang dùng. Bán sản phẩm mà không công khai mã nguồn thì phải xem lại.
- Đây là giám sát hành vi cá nhân, nên báo trước cho người trong vùng biết.

## Luôn / Không

- Luôn: làm trên `main`; chỉ commit, đẩy lên hoặc đưa lên chạy khi được yêu cầu; ghi nguồn dữ liệu.
- Không: đưa ảnh hoặc video lên GitHub; đụng vùng, camera hay cảnh báo thật; nhận diện người đó là ai.

## Tiến độ

| Bước | Trạng thái |
|---|---|
| T1 | Xong ngày 2026-12-24. Gọi điện: **không đạt**, 0 trên 4 đoạn. Cầm máy nhìn màn hình: khả quan trên một ảnh, cần T2 |
| T2 | Đã tải ảnh, đã chấm AI có sẵn: chưa đạt. Đang huấn luyện: xong 2 trên 18 vòng, tạm dừng ngày 2026-12-24 vì phải gập máy. **Đừng học tiếp bằng `resume.sh`:** ngày 2026-12-25 phát hiện file lưu của Ultralytics 8.3.253 làm hỏng model khi học tiếp. Phải học lại từ đầu, xem [đợt 3](quan-ly-model-va-huan-luyen.md) |
| T3–T6 | Chưa làm, chờ T2 đạt |
| Gọi điện áp tai | Để sau |
| T7 | Không làm cho tới khi được yêu cầu |
