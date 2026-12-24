# Kế hoạch: nhận ra người ngã và nằm bất động

- **Trạng thái:** đã duyệt ngày 2026-12-23. Đang chạy thử trên hệ thống, chờ thử tại phòng có camera thật
- **Ngày lập:** 2026-12-23
- **Ticket:** chưa có
- **Nối tiếp:** [nâng cấp luồng phân tích video](nang-cap-luong-phan-tich-video.md), [ROADMAP](../../docs/ROADMAP.md) mục 8

## Mục tiêu

| Hành vi | Báo khi nào | Mức độ |
|---|---|---|
| `FALL` (Ngã) | Đang đứng hoặc đi, rồi nằm xuống sàn trong khoảng 2 giây và chưa dậy sau 3 giây | Nghiêm trọng |
| `LYING_MOTIONLESS` (Nằm bất động) | Nằm trên sàn và gần như không cử động đủ số giây đã đặt, mặc định 30 giây | Nghiêm trọng |

Chỉ xét trong vùng sàn được vẽ, nên người nằm trên giường không bị báo. Ngã rồi nằm im thì có hai cảnh báo: ngã trước, bất động sau.

## Đo thử ngày 2026-12-23

Mỗi dòng 30 khung hình. "Thấy" là AI chắc chắn từ 0,25 trở lên. Hệ thống đang chạy ở cỡ ảnh 416.

| Tình huống | Cỡ 416 | Cỡ 640 | Cỡ 960 |
|---|---|---|---|
| Người đứng | 100% | 100% | 100% |
| Người đứng, xoay ảnh cho nằm ngang, chiều thứ nhất | 43% | 100% | 90% |
| Người đứng, xoay ảnh cho nằm ngang, chiều thứ hai | 63% | 13% | 36% |
| Người nằm đắp chăn trên giường | 90% | 96% | 100% |

- **AI hiện tại chưa đủ tin với người nằm.** Kết quả đổi nhiều theo chiều nằm và cỡ ảnh.
- **Thấy người chưa có nghĩa là thấy đúng khớp.** Ở khung hình đã mở xem, người đắp chăn có nhiều khớp bị đặt lên quần áo treo và khung giường. Phần lớn các khung này còn bị tính là "ngồi".
- **Xoay ảnh trước khi đưa cho AI không giúp được:** hầu như không thấy người nằm, lại nhận nhầm người đứng.
- Ảnh xoay chỉ là phép thử gần đúng. Chưa có video người nằm trên sàn, nên **chưa thể chốt luật hoặc mô hình**.

## Các bước

### N1. Quay video mẫu (S, cần người dùng)
- Khoảng 5 phút, một người, trên sàn trống trước camera:

| Phần | Nội dung |
|---|---|
| Nằm | Ngửa, nghiêng, sấp; đầu hướng về camera, hướng ra xa, nằm ngang. Mỗi kiểu 15 giây |
| Nằm im | Một lần 60 giây |
| Giả ngã | 6–8 lần, hạ người nhanh xuống **nệm**, nằm yên 5 giây rồi dậy. Không ngã thật |
| Dễ nhầm | Cúi nhặt đồ, ngồi xổm, buộc dây giày, ngồi bệt, chống đẩy, chui xuống gầm lấy đồ |

- Lưu trong `DetectionPoseService/eval-data/` (git đã bỏ qua), ghi giờ bắt đầu và kết thúc từng động tác. Báo trước cho người có mặt trong phòng.
- Blocked by: không

### N2. Chọn cách nhìn người nằm (S)
- So mô hình pose cỡ n và s, ở 416 và 640, trên video N1: tỉ lệ thấy người, khớp có đúng chỗ không, tải CPU.
- Đạt khi: thấy người ở ít nhất 80% khung hình của **mỗi** kiểu nằm, và 7 đoạn quay cũ vẫn cho đủ 20 sự kiện.
- **Điểm dừng:** không cấu hình nào đạt thì báo lại và bàn về mô hình riêng cho người ngã, không cố chỉnh luật.
- Kiểm tra: script đo trong container, chạy lại `ngoi-01`
- Blocked by: N1

### N3. Luật "nằm bất động" (M)
- Thêm tư thế `LYING`, xét bằng cả hướng thân và hình dạng khung người. Không đủ chắc thì trả về "không rõ", không đoán.
- Vị trí tính theo giữa thân, vì người nằm không có điểm chân chạm sàn đáng tin.
- Cử động đo bằng độ dịch của khớp so với cỡ người, bỏ qua rung nhẹ của AI.
- Tiêu chí: lần nằm im 60 giây được báo đúng một lần; các động tác dễ nhầm không bị báo; luật ngồi và vùng cấm cho kết quả như cũ.
- File: `domain/posture.py`, `domain/rules.py`, `domain/episode.py`, `inference/detector.py`, test
- Kiểm tra: `python -m unittest discover -s tests -p "test_*.py"` trong `DetectionPoseService`
- Blocked by: N2

### N4. Luật "ngã" (M)
- Cần nhớ tư thế vài giây trước của từng người: đứng, rồi hạ thấp nhanh, rồi nằm. Nằm xuống từ từ không tính là ngã.
- Bộ theo dõi hiện coi là người khác khi chiều cao khung đổi quá 2 lần (`MAX_SIZE_RATIO`), nên có thể mất dấu đúng lúc ngã. Phải sửa mà không làm hai người đứng gần bị nhập làm một.
- Tiêu chí: bắt được ít nhất 90% lần giả ngã; không báo ở phần dễ nhầm.
- File: `domain/tracker.py`, `domain/rules.py`, `streaming/reader.py`, test
- Kiểm tra: như N3
- Blocked by: N3

### N5. Lưu, danh mục và web (S)
- Đăng ký hai hành vi, câu hướng dẫn vẽ vùng, câu "Đã nằm … giây", số giây riêng cho từng vùng.
- File: `CameraService/app/services/scenario_service.py`, `AlertService/app/store.py`, `web/src/core/behaviors.ts`, tài liệu và test
- Kiểm tra: test của Camera và Alert với PostgreSQL thật; test và build web
- Blocked by: N4

### N6. Chạy thử (S)
- Phát video N1 qua camera giả, sau đó thử trên camera thật. Để chạy một ngày và đếm số lần báo nhầm.
- Blocked by: N5

## Quyết định

| Vấn đề | Chọn | Vì sao |
|---|---|---|
| Làm service riêng như ROADMAP hay dùng chung | Dùng chung detector đang chạy | Cùng một mô hình khung xương; tách ra phải chạy AI hai lần |
| Một hay hai hành vi | Hai | Ngã cần báo nhanh; bất động cần chờ. Nơi có người hay nằm nghỉ có thể chỉ bật "ngã" |
| Viết luật trước hay quay video trước | Quay trước | Số đo ở trên cho thấy luật viết theo phỏng đoán dễ phải bỏ đi |

## Giả định

- Một camera, đủ sáng, thấy được phần lớn cơ thể.
- Video tự quay của một người chỉ đủ để chạy thử. Muốn dùng thật cần nhiều người, nhiều chỗ và nhiều góc quay hơn.
- Người bị che gần hết hoặc đắp chăn có thể bị bỏ sót. Đây là công cụ hỗ trợ, không thay thế người trông coi.

## Luôn / Không

- Luôn: làm trên `main`, không tạo nhánh; chỉ commit hoặc push khi được yêu cầu.
- Không: đưa video hoặc ảnh người lên GitHub; sửa vùng đang dùng trên camera thật; gọi điện, gửi Zalo hoặc email khi có người ngã (để chặng khác).

## Tiến độ

| Bước | Trạng thái |
|---|---|
| N1 | Công cụ ghi hình đã thử xong; video tự quay để sau |
| N2 | Xong, chọn mô hình `yolo11s-pose` ở cỡ ảnh 416 (chi tiết ở mục Kết quả) |
| N3 | Đã viết và có test. Qua camera giả báo đúng sau 30 giây, nhưng đó là hình đứng yên. **Chưa thử với người nằm im thật** |
| N4 | Đã viết và có test. Đo lại đúng 10 hình/giây như camera thật, người chưa từng gặp: 24/29 (83%), **thấp hơn mức 90%**. Xem "Bổ sung ngày 2026-12-24". Đang làm tiếp ở [kế hoạch nâng nhận ngã](nang-nhan-nga.md) |
| N5 | Xong: danh mục (mức Nghiêm trọng), màn hình vẽ vùng, mô hình mới. Camera thật chưa có vùng nào cho hai hành vi này |
| N6 | Đã thử qua camera giả. Còn thử tại phòng |

## Kết quả ngày 2026-12-23

Bộ video: GMDCSA-24, Ekram Alam và cộng sự, CC BY 4.0, https://doi.org/10.5281/zenodo.13354453. Luật được chỉnh trên người 1 và 2, rồi chạy trên người 3 và 4. Các đoạn dừng ngay sau khi ngã, nên khung cuối được lặp lại 4 giây như thể người đó vẫn nằm.

| Tình huống | Người 1, 2 (dùng để chỉnh) | Người 3, 4 (chưa từng gặp) |
|---|---|---|
| Ngã xuống sàn, có báo | 36/39 (92%) | 24/29 (83%) |
| Sinh hoạt thường ngày, báo nhầm | 0/32 | 0/35 |
| Nằm lên giường, báo nhầm | 0/7 | 0/7 |

- Ngã lên giường chỉ bắt được 4/11. Chấp nhận được, vì vùng giám sát là mặt sàn.
- Không chỉnh luật theo người 3 và 4. Muốn chỉnh tiếp phải có người khác để kiểm tra.
- Góc quay và phòng khác nơi lắp camera thật, nên các con số này chưa nói được độ chính xác tại phòng.

### Bổ sung ngày 2026-12-24 (việc D1)

Bảng trên đo ở 5 hình/giây. Camera thật chạy 10 hình/giây, và ở tốc độ đó luật cũ bắt ít hơn. Đã sửa để hệ thống không quên người ngã khi bị mất dấu rồi thấy lại dưới số khác:

| Ngã xuống sàn, 10 hình/giây | Trước | Sau |
|---|---|---|
| Người 1, 2 (dùng để chỉnh) | 35/39 | 39/39 |
| Người 3, 4 (chỉ chạy để kiểm tra) | 23/29 | 24/29 |
| Báo nhầm, cả bốn người | 1/81 | 1/81 |

Lần báo nhầm là một người nằm sấp trên giường. Bảy đoạn quay tại phòng: 0 báo nhầm. Lần ngã thứ hai trong đoạn thử qua camera giả nay **có** cảnh báo.

Thử qua camera giả, cả hệ thống, 86 giây: cúi người và tập tay, đang ngồi thì nằm xuống sàn, ngã rồi rời khung hình, ngã rồi nằm lại. Ra đúng 2 cảnh báo: một "bị ngã" sau 3,0 giây, một "nằm bất động" sau 30,2 giây; có đủ ảnh, clip và thông báo. **Lần ngã thứ hai không có cảnh báo "bị ngã"**, chỉ được báo nhờ luật nằm bất động. Chạy lại đúng video đó với 10 cách lấy hình (5, 8 và 12 hình/giây) thì 7 cách báo đủ, 3 cách bỏ sót: kết quả còn tùy AI lấy trúng hình nào. Các tỉ lệ ở bảng trên đo ở 5 hình/giây với một cách lấy hình; đang đo lại ở 10 hình/giây.

Camera thật đặt 10 hình/giây nên tải cao hơn bảng dưới: khoảng 300–420%, trước khi đổi mô hình là 185–265%.

Chọn mô hình, đo ở 5 hình/giây (100% = một nhân CPU):

| Cấu hình | Thấy người sau khi ngã | CPU | Người nằm trên giường bị báo nhầm "đang ngồi" |
|---|---|---|---|
| Đang chạy: mô hình n, cỡ 416 | 70% | 89% | 1 lần |
| Mô hình n, cỡ 640 | 90% | 157% | 3 lần |
| **Mô hình s, cỡ 416** | 87% | 175% | 0 lần |

Mô hình s cho 17 sự kiện ngồi trên 7 đoạn quay cũ thay vì 20. Trong vùng phủ toàn hình, mọi lượt ngồi thật vẫn được báo. Phần chênh là một lần báo nhầm (tính ở hai vùng) và các vùng nhỏ có người ngồi ngay ranh giới.
