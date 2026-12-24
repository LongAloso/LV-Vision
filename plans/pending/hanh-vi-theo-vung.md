# Kế hoạch: quá đông người, chỗ trực không có ai, nằm sai chỗ

- **Trạng thái:** đã duyệt ngày 2026-12-24 nhưng không đưa lên (bỏ H6). Tạm để lại theo ý người dùng, chưa bắt đầu
- **Ngày lập:** 2026-12-24
- **Ticket:** chưa có
- **Nối tiếp:** [ROADMAP](../../docs/ROADMAP.md) mục 8

## Mục tiêu

| Hành vi | Báo khi nào | Người dùng đặt | Mặc định | Mức độ |
|---|---|---|---|---|
| `TOO_MANY_PEOPLE` (Quá đông người) | Trong vùng có **nhiều hơn** số người cho phép, liên tục | Số người tối đa, số giây | 5 người, 10 giây | Cảnh báo |
| `NOBODY_PRESENT` (Chỗ trực không có ai) | Trong giờ trực, vùng không có ai, liên tục | Số giây, giờ trực | 300 giây | Cảnh báo |
| `LYING_WRONG_PLACE` (Nằm sai chỗ) | Có người nằm trong vùng, **kể cả vẫn cử động** | Số giây | 10 giây | Cảnh báo |

- Ví dụ: phòng nhỏ quá 5 người; bàn bảo vệ trống từ 22:00 tới 06:00; có người nằm ngủ ở lối đi.
- "Nằm sai chỗ" khác "Nằm bất động": bất động cần nằm im, còn luật này chỉ cần nằm ở chỗ không được nằm.
- Cảnh báo ghi rõ con số, ví dụ "Có 7 người, tối đa 5", và gửi Zalo kèm ảnh như hiện nay.
- Không phải tải thêm mô hình hay dữ liệu.

## Nằm ở service nào

Trong `DetectionPoseService`, theo nguyên tắc đã chốt ở ROADMAP: hành vi dùng chung mô hình AI thì chung service. Cả ba chỉ cần biết người đứng đâu và tư thế gì, điều service này đã tính sẵn cho mỗi khung hình.

## Điểm khó nhất

Các luật hiện có xét **từng người**. Hai luật mới xét **cả vùng**: "quá đông" là chuyện của nhiều người, còn "không có ai" thì không có người nào để gắn cảnh báo vào. Cần một kiểu luật thứ hai, không sửa kiểu cũ.

Đã đo trên dữ liệu có sẵn (chỉ dùng con số):

| Câu hỏi | Kết quả | Nghĩa là |
|---|---|---|
| Có một người mà AI thấy thành hai, lâu nhất? | 1,6 giây (160 đoạn công khai) | Chờ 10 giây rồi mới báo "quá đông" là đủ an toàn |
| Có người mà AI không thấy ai, lâu nhất? | 6,3 giây (công khai), 3,0 giây (phòng thật) | "Không có ai" không cho đặt dưới 30 giây |
| Tính cả người AI thấy mờ thì sao? | Phòng thật: 0 giây bị mất | Với "không có ai", thấy mờ cũng tính là có người |

## Các bước

### H1. Kiểu luật xét cả vùng (M)
- Đếm người có chân trong vùng, mỗi người một lần dù AI vẽ hai khung.
- Đồ vật bị tưởng là người không được đếm: giữ quy tắc của "vùng cấm", phải từng di chuyển hoặc AI rất chắc.
- **Không báo "không có ai" khi hệ thống đang mù:** mất kết nối, hình đen, vừa khởi động hoặc vừa vào giờ trực thì đếm lại từ đầu.
- Mỗi lần vi phạm một cảnh báo, nhắc lại sau 10 phút nếu vẫn còn, như các luật khác.
- File: `app/domain/rules.py`, file mới `app/domain/zone_state.py`, `app/streaming/reader.py`, `app/application/`, `app/infrastructure/evidence_store.py`, test
- Kiểm tra: test viết trước; toàn bộ test cũ vẫn đạt
- Blocked by: không

### H2. Nằm sai chỗ (S)
- Thêm một luật xét từng người, dùng lại tư thế nằm đã có.
- File: `app/domain/rules.py`, `app/application/scenario_runtime.py`, `tests/test_fall.py`
- Blocked by: không

### H3. Đo trên video (S)
- "Quá đông": ghép 2, 3, 4 đoạn công khai cạnh nhau thành một hình, chạy AI thật, so số đếm được với số người thật.
- "Không có ai": chạy trên 7 đoạn quay phòng thật, lúc nào cũng có người, phải ra 0 cảnh báo với mức 30 giây.
- Đạt khi: số đếm đúng ở ít nhất 90% số khung hình, và không báo "quá đông" khi số người vừa bằng mức tối đa.
- **Điểm dừng:** không đạt thì báo đúng con số và bàn lại.
- Blocked by: H1, H2

### H4. Lưu cài đặt, danh mục, form vẽ vùng (M)
- Thêm ô "Số người tối đa" cho "quá đông". "Không có ai" cho đặt tới 3.600 giây; các luật khác giữ mức 600.
- Sửa câu chữ của form, thẻ cảnh báo, trang chi tiết và tin Zalo cho đúng nghĩa. Hiện chúng luôn viết "Người đó đã… bao lâu".
- Nhắc đặt giờ trực khi chọn "không có ai", nếu không thì ban đêm sẽ báo suốt.
- File: `CameraService/app/{schemas,services,infrastructure/db}`, `AlertService/app/store.py`, `NotificationService/app/delivery.py`, `web/src/core/{behaviors,labels}.ts`, `web/src/core/api/types.ts`, `ScenarioManager.vue`, `EventDetail.vue`, `UserGuide.vue`, `docs/API-CONTRACT.md`
- Kiểm tra: dữ liệu cũ chưa có cột mới vẫn chạy; xem trên máy tính và điện thoại
- Blocked by: H1, H2

### H5. Chạy trọn luồng trên bộ thử (S)
- Thêm bài thử vào `scripts/test_stack.py`: phát video qua camera giả, đủ ba loại cảnh báo; ngắt camera thì không báo "không có ai".
- Blocked by: H3, H4

### H6. Đưa lên laptop (S)
- Sao lưu, giữ bản cũ, thay các service liên quan, so dữ liệu trước và sau.
- Không tự vẽ vùng trên camera thật. Khi có camera, bạn vẽ và thử.
- Blocked by: H5 và quyết định ở mục dưới

## Quyết định cần bạn duyệt

| Vấn đề | Đề xuất | Vì sao |
|---|---|---|
| Đưa lên (H6) sẽ mang theo [luật nhận ngã mới](nang-nhan-nga.md), vì chung service và luật đó **chưa thi trên người lạ** | **Chấp nhận, vẫn ghi "đang thử nghiệm"** | Đã xem ngày 2026-12-24: camera thật chỉ có một vùng "ngồi" và một vùng "cấm", chưa có vùng ngã nào, nên luật đó chưa sinh cảnh báo cho tới khi bạn vẽ vùng ngã. Trên video cũ, luật mới bắt nhiều hơn và không thêm báo nhầm |
| Đếm người ra vào qua cửa | Chưa làm | Cần vạch và hướng đi, là kiểu vẽ khác. Làm sau nếu cần |

## Giả định

- Một camera nhìn thấy cả vùng. Người đứng khuất sau nhau có thể bị đếm thiếu, nên "quá đông" dễ báo sót hơn là báo thừa.
- Video ghép không có cảnh người che nhau. Phải thử thêm với nhiều người thật khi có camera.
- Người trực ngồi rất im, bị che gần hết trong nhiều phút có thể bị báo nhầm là vắng. Mức 300 giây giảm bớt điều này.

## Luôn / Không

- Luôn: làm trên `main`; chỉ commit hoặc đẩy lên khi được yêu cầu.
- Không: đụng vùng, camera hay cảnh báo thật; đưa hình người lên GitHub.

## Tiến độ

| Bước | Trạng thái |
|---|---|
| H1–H5 | Đã duyệt, tạm để lại, chưa bắt đầu |
| H6 | Không làm cho tới khi người dùng đồng ý đưa lên |
