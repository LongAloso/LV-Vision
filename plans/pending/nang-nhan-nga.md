# Kế hoạch: nâng khả năng nhận ra người ngã

- **Trạng thái:** đã duyệt ngày 2026-12-24, đang làm. Luật mới đã đưa lên máy đang chạy cùng ngày
- **Ngày lập:** 2026-12-24
- **Ticket:** chưa có
- **Nối tiếp:** [nhận ra người ngã và nằm bất động](nhan-nga-va-nam-bat-dong.md)

## Mục tiêu

| | Hiện nay | Cần đạt |
|---|---|---|
| Bắt được ngã, trên **người chưa từng dùng để chỉnh luật** | 24/29 (83%) | từ 90% |
| Báo nhầm khi sinh hoạt bình thường, cùng những người đó | 0/35 | không quá 1 trong 25 đoạn |
| Báo nhầm trên 7 đoạn quay phòng thật | 0 | 0 |

## Vì sao sót 5 lần

Đã chạy lại từng khung hình và xem hình của cả 5 lần (video công khai GMDCSA-24, người 3 và 4).

| Lần sót | Chuyện gì xảy ra | Loại lỗi |
|---|---|---|
| Người 3, đoạn 21 | Hệ thống **đã nhận ra ngã** trong 0,5 giây. Sau đó AI vẽ hai khung cho một người, số của người bị đổi qua lại và ký ức "vừa ngã" bị mất | Lỗi code |
| Người 4, đoạn 12 và 15 | Đang ngồi thì đổ gục về phía camera, đầu chạm sàn. Nhìn từ trước, thân người không "nằm ngang" nên không được tính là nằm | Luật thiếu một kiểu ngã |
| Người 3, đoạn 15 | Người nằm rõ trong hình nhưng AI **không thấy ai** suốt 3 giây | AI không thấy |
| Người 4, đoạn 02 | Đang nằm trên giường rồi lăn xuống sàn, chưa hề đứng hay ngồi | Luật chưa xét |

## Đã thử nhanh trên bản nháp

Chưa đụng vào code của dự án.

| Cách sửa | Người 1, 2 | Người 3, 4 | Báo nhầm thêm |
|---|---|---|---|
| Như hiện nay | 39/39 | 24/29 | |
| Giữ đúng ký ức khi đổi số | 39/39 | 25/29 | 0 |
| Thêm kiểu "đổ gục" | 39/39 | 26/29 | 1: chống đẩy |
| Cả hai | 39/39 | 27/29 (93%) | 1: chống đẩy |

Với đoạn AI không thấy ai: phóng to chỗ người vừa biến mất và **xoay hình 90 độ** thì AI thấy lại, độ chắc 0,47–0,85 ở 6 trong 7 khung hình đã thử. Nhìn cả khung hình thì gần như 0. Mới thử trên một đoạn.

**93% này chưa được tính là đạt.** Tôi đã xem chính 5 lần đó để nghĩ ra cách sửa, nên người 3 và 4 không còn là bài thi công bằng. Cần người mới.

## Bộ video để thi

[CAUCAFall](https://data.mendeley.com/datasets/7w7fccy7ky) của Đại học Cauca, Colombia:

- 10 người, mỗi người 5 kiểu ngã (trước, sau, trái, phải, từ ghế) và 5 việc thường ngày (đi, nhảy, nhặt đồ, ngồi, quỳ). Tổng 50 lần ngã, 50 đoạn bình thường.
- Quay trong nhà bằng **camera gắn góc tường, có cả ban đêm**, gần với cách dùng thật hơn bộ cũ.
- Giấy phép CC BY 4.0: được dùng, phải ghi nguồn.
- Cả bộ 8,3 GB, nhưng chỉ cần 100 file video, **khoảng 135 MB**. Không tải ảnh cắt sẵn.

Chia trước khi xem: **người 1–5 để chỉnh luật, người 6–10 để thi, chỉ chấm một lần ở cuối.**

## Các bước

### G1. Tải video và đo mức hiện tại (S)
- Tải 100 file vào `DetectionPoseService/eval-data/caucafall/` (git bỏ qua), so mã kiểm tra do trang gốc công bố.
- Đo luật hiện tại trên người 1–5. Không chạy, không xem người 6–10.
- Đưa công cụ đo vào `DetectionPoseService/scripts/`, để lần sau đo lại được. Hiện nó chỉ là file nháp.
- Kiểm tra: đo lại GMDCSA-24 ra đúng 39/39 và 24/29
- Blocked by: người dùng đồng ý tải

### G2. Giữ đúng ký ức khi người bị đổi số (S)
- Tiêu chí: đoạn 21 được báo; hai người khác nhau không bị nhập làm một.
- File: `app/domain/movement.py`, `app/streaming/reader.py`, `tests/test_fall.py`, `tests/test_stream_worker.py`
- Kiểm tra: test viết trước, thấy hỏng rồi mới sửa; đo lại
- Blocked by: G1

### G3. Thêm kiểu "đổ gục" (M)
- Tính là ngã khi vai hạ nhanh, người thấp hẳn so với lúc đứng, khung người rộng hơn cao, và không đứng lên lại.
- Phải tách được khỏi chống đẩy, quỳ, ngồi xổm, cúi nhặt đồ. Không tách được chống đẩy thì ghi rõ là hạn chế.
- File: `app/domain/movement.py`, `tests/test_fall.py`
- Kiểm tra: như G2, thêm test cho từng động tác dễ nhầm
- Blocked by: G2

### G4. Nhìn lại lần hai khi người vừa hạ nhanh rồi biến mất (M)
- Chỉ chạy lúc nghi ngờ, vài giây, quanh chỗ thấy lần cuối, nên bình thường không tốn thêm máy.
- Chỉ thấy người đang nằm mới báo. "Biến mất" một mình không đủ: họ có thể đi khuất.
- **Điểm dừng:** không giúp thêm lần nào trên người 1–5, hoặc gây thêm báo nhầm, thì bỏ bước này và ghi lại.
- File: `app/inference/detector.py`, `app/streaming/reader.py`, `tests/test_detector.py`, `tests/test_stream_worker.py`
- Kiểm tra: như G2, thêm thời gian xử lý mỗi khung hình lúc bình thường và lúc nhìn lại
- Blocked by: G3

### G5. Thi một lần trên người 6–10 (S)
- Khóa luật, rồi chấm luật cũ và luật mới trên cùng 25 lần ngã, 25 đoạn bình thường.
- Đạt khi: bắt từ 23/25, báo nhầm không quá 1/25, 7 đoạn quay phòng thật vẫn 0 báo nhầm và đủ 20 sự kiện ngồi.
- **Không đạt thì báo đúng con số**, không chỉnh luật theo người 6–10 rồi chấm lại.
- Cập nhật tài liệu, ghi nguồn CAUCAFall.
- Blocked by: G4

### G6. Đưa lên hệ thống trên laptop (S)
- Sao lưu, giữ bản cũ để quay lại, thay dịch vụ nhận diện (ngừng khoảng nửa phút), so dữ liệu trước và sau.
- Khi có camera: giả ngã xuống nệm để thử thật.
- Blocked by: G5 đạt

## Quyết định

| Vấn đề | Chọn | Vì sao |
|---|---|---|
| Sửa luật hay huấn luyện AI mới | Sửa luật | 4 trong 5 lần sót AI vẫn thấy người. Huấn luyện cần nhiều video và máy mạnh hơn |
| Dùng AI cỡ lớn hơn hoặc ảnh to hơn cho mọi khung hình | Không | Đã thử trên đoạn 15: ảnh 640 thấy người ở 1/7 khung hình, 960 ở 2/7, trong khi máy phải chạy nặng hơn suốt ngày |
| Lăn từ giường xuống sàn | Chưa làm | Chỉ có một mẫu, khó phân biệt với trở mình. Nếu bật "Nằm bất động" cho vùng sàn thì vẫn được báo sau 30 giây nằm im |
| Bộ video khác | Không chọn UR Fall, Le2i | Giấy phép chỉ cho phi thương mại |

## Giả định

- 25 lần ngã là ít: thêm hay bớt một lần là 4%. Đạt 90% ở đây chưa bảo đảm 90% ở nhà bạn.
- Mọi video đều là diễn. Người già ngã thật có thể chậm hơn hoặc vịn đồ đạc.
- Ngã lên giường không tính, vì vùng vẽ là vùng sàn.

## Luôn / Không

- Luôn: làm trên `main`; chỉ commit hoặc đẩy lên khi được yêu cầu.
- Không: đưa video lên GitHub; đụng vùng, camera hay cảnh báo thật; xem người 6–10 trước G5.

## Tiến độ

| Bước | Trạng thái |
|---|---|
| G1 | Công cụ đo đã vào dự án, đo luật cũ ra đúng 39/39 và 24/29. **Chưa có video mới**: trang gốc chặn tải tự động, phải tải bằng trình duyệt |
| G2 | Xong. Test viết trước, thấy hỏng rồi mới sửa |
| G3 | Xong. Chống đẩy đã tách được: người gục nằm thấp nguyên, người chống đẩy nhô lên lại nhiều lần |
| G4 | Xong. Phải thấy người nằm ở ít nhất 2 lần nhìn mới tính, vì một đoạn bình thường nhầm đúng 1 lần |
| G5 | Chờ video. Người 1–5 để chỉnh, người 6–10 để thi |
| G6 | Người dùng cho đưa lên ngày 2026-12-24, trước khi có kết quả thi ở G5. Muốn về luật cũ: ảnh `lv-vision-detection-pose:before-models` |

### Kết quả trên GMDCSA-24, ngày 2026-12-24

| | Luật cũ | Luật mới |
|---|---|---|
| Ngã xuống sàn, người 1, 2 | 39/39 | 39/39 |
| Ngã xuống sàn, người 3, 4 | 24/29 | 28/29 |
| Báo nhầm, cả bốn người | 1/81 | 1/81, vẫn là đoạn nằm sấp trên giường |
| 7 đoạn quay phòng thật: báo ngã / báo ngồi | 0 / 9 | 0 / 9 |

- **28/29 chưa phải kết quả thi**, vì cách sửa được nghĩ ra từ chính các đoạn đó. Mới đo một cách lấy hình, 10 hình/giây.
- Còn sót: lăn từ giường xuống sàn, đã chọn chưa làm.
- Một lần nhìn lại mất khoảng 100 ms, gần bằng một lần nhìn thường (90 ms). Trong 160 đoạn, tổng cộng chỉ nhìn lại 26 lần, mỗi lần nghi ngờ kéo dài tối đa 3 giây.
- 14 lần cố ý phá code đều bị test phát hiện. Lúc đầu 4 lần không bị phát hiện, đã bổ sung test.
- Số "20 sự kiện ngồi" ở G5 được đếm trên nhiều vùng vẽ. Đo một vùng trùm cả khung hình thì luật cũ và mới đều ra 9.
