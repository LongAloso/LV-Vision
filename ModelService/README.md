# ModelService

FastAPI giữ danh sách model AI: có những bản nào, học từ đâu, điểm thi bao nhiêu, đang chọn bản nào. **Chưa service nhận diện nào lấy model từ đây**, nên bấm chọn một bản chưa làm camera nhận ra thêm gì.

- Compose/DNS: `model-service:5109`; qua Gateway là `/modelservice/models`, healthcheck `/health`.
- Mã chính: `app/main.py` (API), `app/files.py` (cất file), `app/probe.py` (mở và chạy model), `app/store.py` (bảng `model.versions`).
- Dữ liệu sở hữu: schema `model` trong PostgreSQL, file ở volume `lv_models_dev`, đặt tên theo mã kiểm tra SHA-256. `scripts/backup.py` chép bảng nhưng **không chép file model**.
- Cấu hình: `DATABASE_URL`, `MODEL_DIR`, `IDENTITY_URL`, JWT; xem `../docker-compose.dev.yml`.
- Quyền: `Model.Read` để xem, `Model.Manage` cho mọi việc khác.

## File được nhận

Chỉ `.onnx` của YOLO loại tìm đồ vật (`detect`), tối đa 200 MB. Không nhận `.pt`, vì mở file `.pt` lạ có thể chạy mã độc. Xuất từ Ultralytics:

```powershell
yolo export model=best.pt format=onnx imgsz=640
```

File được mở trong một tiến trình riêng, không có mật khẩu của hệ thống, giới hạn bộ nhớ và 60 giây, mỗi lúc một việc. File không chạy thử được thì không được giữ lại. Ảnh dùng để thử bị xóa ngay sau khi có kết quả.

## Kiểm tra

`tests/test_probe.py` cần các gói trong `requirements.txt`. `tests/test_models.py` cần thêm một PostgreSQL trống ở `LV_TEST_DATABASE_URL`. Trọn luồng qua web và Gateway:

```powershell
python scripts/test_stack.py verify models
```
