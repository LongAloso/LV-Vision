# Kế hoạch: nhận diện thiếu đồ bảo hộ (mũ, áo phản quang)

- **Trạng thái:** để sau, theo ý người dùng ngày 2026-12-24. Chưa duyệt, chưa tải gì
- **Ngày lập:** 2026-12-24
- **Ticket:** chưa có
- **Nối tiếp:** [ROADMAP](../../docs/ROADMAP.md) mục 8, dòng `DetectionPpeService`

## Mục tiêu

| Hành vi | Báo khi nào | Mức độ |
|---|---|---|
| `NO_HELMET` (Không đội mũ bảo hộ) | Đứng trong vùng bắt buộc, **thấy rõ đầu** và không có mũ, liên tục 5 giây | Cảnh báo |
| `NO_VEST` (Không mặc áo phản quang) | Như trên, **thấy rõ thân người** và không có áo | Cảnh báo |

- Mỗi vùng tự chọn bắt mũ, bắt áo, hoặc cả hai.
- **Không thấy rõ thì không báo:** người quay khuất, bị che, hoặc quá xa được coi là "chưa biết", không phải "vi phạm".
- Lần này chưa làm giày, găng, kính và hút thuốc: vật quá nhỏ với camera gắn góc phòng.

## Cách hoạt động

```text
Camera ─► DetectionPoseService ── cắt hình từng người ──► DetectionPpeService
           thấy người, theo dõi,  ◄── "có mũ / không mũ ──  chỉ trả lời về
           xét vùng, đếm giây          / không rõ"          một tấm hình
                    │
                    └─► cảnh báo, ảnh, clip, Zalo như hiện nay
```

- `DetectionPpeService` là microservice riêng, cổng 8013, có mô hình AI riêng. Nó hỏng thì chỉ mất cảnh báo mũ và áo; ngồi, ngã, vùng cấm vẫn chạy.
- Mỗi người chỉ được hỏi **khoảng một lần mỗi giây**, và chỉ khi họ ở trong vùng có bật mũ hoặc áo. Không có vùng nào thì không tốn thêm máy.

## Quyết định cần bạn duyệt

| Vấn đề | Đề xuất | Lựa chọn khác | Vì sao |
|---|---|---|---|
| Service mới tự đọc camera hay nhận hình từ service khung xương | **Nhận hình** | Chép cả `DetectionPoseService` như ROADMAP viết | Chép thì camera phải mở thêm một kết nối, chạy AI tìm người hai lần, và khoảng 700 dòng đọc camera phải sửa ở hai nơi. Đánh đổi: service khung xương dừng thì cảnh báo mũ, áo cũng dừng |
| Tự huấn luyện hay lấy mô hình sẵn | **Tự huấn luyện** mô hình nhỏ | Mô hình có sẵn trên mạng | Biết rõ dữ liệu và giấy phép. Laptop có card GTX 1650, 4 GB, đủ cho mô hình cỡ nhỏ |
| Dữ liệu | **Hai bộ dưới đây**, đều CC BY 4.0, tải khoảng 1,8 GB | Bộ SH17 | SH17 cấm dùng thương mại |

## Dữ liệu

| Bộ | Có gì | Tải |
|---|---|---|
| [Construction-PPE](https://docs.ultralytics.com/datasets/detect/construction-ppe), bản tháng 11–12/2026 | Khoảng 1.000 ảnh công trường, xưởng, kho; nhãn mũ, **không mũ**, áo, **không áo**, người | 648 MB, từ GitHub của Ultralytics |
| [Hard Hat Detection](https://huggingface.co/datasets/keremberke/hard-hat-detection) | 19.745 ảnh, nhãn mũ và không mũ | 1.118 MB, từ Hugging Face |
| GMDCSA-24, đã có sẵn | 160 đoạn trong nhà, không ai đội mũ bảo hộ hay mặc áo phản quang | Không phải tải |

Điều cần biết trước:
- Construction-PPE có **một phần ảnh do AI vẽ** và không có phần để thi riêng. Điểm cao trên bộ này chưa nói lên điều gì về camera thật.
- Hai bộ chủ yếu là ảnh chụp, không phải hình từ camera gắn cao. Đây là rủi ro lớn nhất, nên phải đo thêm trên GMDCSA-24 và video tự quay.
- Chỉ bộ đầu có nhãn áo, nên áo có thể kém hơn mũ.
- **Mũ bảo hiểm xe máy, mũ lưỡi trai** có thể bị nhầm là mũ bảo hộ. Hai bộ này không có nhãn riêng cho chúng.

## Các bước

### P1. Chuẩn bị dữ liệu và chạy thử huấn luyện (M)
- Tải hai bộ vào `DetectionPpeService/eval-data/` (git bỏ qua), xem giấy phép kèm theo, cắt hình từng người.
- Tạo môi trường huấn luyện riêng có hỗ trợ card đồ họa, không cài thêm gì vào service đang chạy. Phải tải thêm bản PyTorch dùng card đồ họa từ pytorch.org, vài GB; xóa được sau khi huấn luyện xong.
- Để riêng phần thi trước khi huấn luyện. Ảnh trùng hoặc gần giống nhau phải nằm cùng một bên.
- Chạy một vòng ngắn để biết cả lần huấn luyện mất bao lâu. **Quá một đêm thì dừng, bàn lại.**
- Blocked by: bạn đồng ý tải

### P2. Huấn luyện và chấm (M)
- Đạt khi, trên phần để thi: bắt được từ 85% người không mũ và từ 80% người không áo; trong những người bị báo, từ 90% là đúng.
- Trên GMDCSA-24: tỉ lệ nói nhầm "có mũ" hoặc "có áo" không quá 5% số hình nhìn rõ người.
- **Điểm dừng:** không đạt thì báo đúng con số, chưa viết service. Mũ đạt mà áo không đạt thì chỉ làm mũ.
- Blocked by: P1

### P3. `DetectionPpeService` (M)
- Nhận hình một người và vị trí đầu, thân; trả "có", "không", "không rõ" cho mũ và áo. Chỉ nhận lời gọi nội bộ có khóa.
- Có `/health`, Dockerfile, test, và hiện trên trang Tình trạng hệ thống.
- File: `DetectionPpeService/`, `docker-compose.dev.yml`, `docker-compose.test.yml`, `SystemService/app/main.py`, `.github/workflows/test.yml`
- Blocked by: P2

### P4. Hai luật mới trong service khung xương (M)
- Hỏi ở luồng riêng: `DetectionPpeService` chậm hoặc hỏng thì các cảnh báo khác **không bị chậm theo**, và không có trả lời nghĩa là "không rõ".
- Phải thấy vi phạm trong phần lớn các lần hỏi rõ suốt 5 giây mới báo.
- File: `app/domain/rules.py`, `app/application/scenario_runtime.py`, `app/streaming/reader.py`, file gọi service mới, test
- Kiểm tra: test viết trước; tắt `DetectionPpeService` giữa chừng, đo lại tốc độ service khung xương
- Blocked by: P3

### P5. Danh mục, vẽ vùng, hướng dẫn (S)
- Hai hành vi hiện trong danh mục, form vẽ vùng, báo cáo và tin Zalo.
- File: `CameraService/app/services/scenario_service.py`, `AlertService/app/store.py`, `web/src/core/behaviors.ts`, `UserGuide.vue`, `docs/API-CONTRACT.md`, `docs/ROADMAP.md`, bài học Phase 3
- Blocked by: P4

### P6. Chạy trọn luồng trên bộ thử (S)
- Thêm bài thử vào `scripts/test_stack.py`: phát video qua camera giả, có cảnh báo khi thiếu mũ, không có khi đủ đồ, tắt service thì phần còn lại vẫn chạy.
- Blocked by: P5

### P7. Đưa lên laptop và thử thật (S)
- Sao lưu, giữ bản cũ để quay lại.
- Thử trước camera: có và không có mũ, có và không có áo, đội mũ xe máy, quay lưng, đứng xa.
- Blocked by: P6 và **quyết định về luật nhận ngã mới**

## Vướng với luật nhận ngã

Luật nhận ngã mới nằm trong cùng service và [chưa thi xong](nang-nhan-nga.md). Đưa phần này lên (P7) sẽ đưa cả luật đó lên theo. Vì vậy trước P7 phải thi xong nhận ngã, hoặc bạn chọn tách hai phần. P1–P6 không bị ảnh hưởng.

## Giả định

- Cần cho nơi làm việc như xưởng, kho. Ở nhà thì tính năng này gần như không dùng tới.
- Để thử ở P7, cần **một mũ bảo hộ và một áo phản quang** thật.
- Mô hình YOLO theo giấy phép AGPL-3.0, giống mô hình khung xương đang dùng. Nếu sau này bán sản phẩm mà không công khai mã nguồn thì phải xem lại giấy phép.

## Luôn / Không

- Luôn: làm trên `main`; chỉ commit hoặc đẩy lên khi được yêu cầu; ghi nguồn dữ liệu.
- Không: đưa ảnh hoặc video lên GitHub; đụng vùng, camera hay cảnh báo thật; dùng mô hình của dự án khác khi chưa rõ giấy phép.

## Tiến độ

| Bước | Trạng thái |
|---|---|
| P1–P7 | Để sau |
