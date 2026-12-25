# TrainingWorker

Máy huấn luyện: lấy một bản ảnh đã chốt ở [ModelService](../ModelService/), dạy YOLO11s bằng card đồ họa, rồi gửi lại một model `.onnx`. Nó là container tùy chọn (profile `train`), không có cổng nào, và camera, cảnh báo không cần đến nó.

**Cần:** card đồ họa NVIDIA có từ 4 GB và **ít nhất 6 GB bộ nhớ còn trống**. Khi máy hết bộ nhớ, tốc độ rơi từ 19 xuống còn 2 đến 3,5 ảnh mỗi giây và cả máy chậm theo. Laptop phát triển hiện tại không đủ sức, nên chưa có lần huấn luyện nào chạy hết từ đầu tới cuối ở đó.

```powershell
docker compose -f docker-compose.dev.yml --profile train build training-worker
```

```powershell
docker compose -f docker-compose.dev.yml --profile train up -d --no-deps training-worker
```

```powershell
docker stop lv-training-dev
```

Lần đầu dựng ảnh tải khoảng 3 GB thư viện. Bấm bắt đầu, tạm dừng và xem điểm ở trang **Huấn luyện model**.

## Cách làm việc

- `app/main.py`: cứ 5 giây báo cho `ModelService` là đang làm gì và nhận lời đáp (`WAIT`, `WORK`, `PAUSE`, `DROP`). Không tự giữ danh sách việc, không thấy cơ sở dữ liệu hay Redis. Im quá 30 giây thì trang web ghi "đang tắt".
- `app/child.py`: tiến trình làm việc thật: tải ảnh, học, xuất `.onnx`, gửi đi. Bước nào xong rồi thì không làm lại, nên tắt ngang lúc nào cũng được, chỉ mất vòng đang dở.
- `app/trainer.py`: sửa hai chỗ của Ultralytics 8.3.253: file lưu làm tròn một phần ba số của bộ tối ưu về 0, khiến học tiếp thì điểm rơi về 0; và tự tải phông chữ khi tên loại có dấu. Đổi bản Ultralytics thì phải kiểm tra lại cả hai, vì thế nó từ chối chạy nếu không thấy đúng chỗ cần sửa.
- Mạng riêng `training` chỉ có `ModelService`, không có đường ra internet. Model gốc nằm sẵn trong ảnh Docker và có mã kiểm tra.
- Chỉ nhận phần học và phần chỉnh, **không bao giờ nhận phần thi**.
- Hết bộ nhớ card thì giảm nửa số ảnh mỗi lượt rồi học tiếp. Tiến trình con chết ba lần ở cùng một chỗ, hoặc im 10 phút, thì mở lại hoặc báo lỗi.
- Ưu tiên thấp nhất, và đứng yên trong lúc AI khoanh sẵn hoặc chấm model.
- Mọi thứ của một lần học nằm trong một thư mục ở volume `lv_training_dev`, xóa ngay khi học xong hoặc bị dừng hẳn.

## Kiểm tra

`tests/test_worker.py` không cần card đồ họa (chỉ chạy trên Linux). Bài thật, chỉ chạy trên máy đủ mạnh:

```powershell
python scripts/test_stack.py verify training
```
