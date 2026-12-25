# ModelService

FastAPI giữ danh sách model AI (có những bản nào, học từ đâu, điểm thi bao nhiêu, đang chọn bản nào) và các bộ ảnh có nhãn để dạy và chấm model. **Chưa service nhận diện nào lấy model từ đây**, nên bấm chọn một bản chưa làm camera nhận ra thêm gì.

- Compose/DNS: `model-service:5109`; qua Gateway là `/modelservice/{models,datasets,pictures,releases,jobs,trainings}`, healthcheck `/health`.
- Mã chính: `app/main.py` (API), `app/files.py` (cất file), `app/probe.py` (mở và chạy model), `app/store.py` (các bảng). Bộ ảnh: `datasets.py` (bộ ảnh, ảnh, nhãn), `pictures.py` và `picture.py` (cất và đổi ảnh), `jobs.py` (AI khoanh sẵn, chấm model), `releases.py` (chốt bản, tải về), `scoring.py` (tính điểm). Huấn luyện: `trainings.py`; `versions.py` thêm một bản model, dù do người hay do máy huấn luyện gửi.
- Dữ liệu sở hữu: schema `model` trong PostgreSQL, file ở volume `lv_models_dev`, ảnh ở volume `lv_datasets_dev`, đặt tên theo mã kiểm tra SHA-256. `scripts/backup.py` chép bảng nhưng **không chép file model và ảnh**.
- Cấu hình: `DATABASE_URL`, `MODEL_DIR`, `DATASET_DIR`, `IDENTITY_URL`, JWT, `INTERNAL_API_KEY` (cho máy huấn luyện); xem `../docker-compose.dev.yml`.
- Quyền: `Model.Read` để xem, `Model.Manage` cho mọi việc khác.

## File được nhận

Chỉ `.onnx` của YOLO loại tìm đồ vật (`detect`), tối đa 200 MB. Không nhận `.pt`, vì mở file `.pt` lạ có thể chạy mã độc. Xuất từ Ultralytics:

```powershell
yolo export model=best.pt format=onnx imgsz=640
```

File được mở trong một tiến trình riêng, không có mật khẩu của hệ thống, giới hạn bộ nhớ và 60 giây, mỗi lúc một việc. File không chạy thử được thì không được giữ lại. Ảnh dùng để thử bị xóa ngay sau khi có kết quả.

## Bộ ảnh huấn luyện

- Mỗi ảnh được mở trong tiến trình riêng, thu về cạnh dài 1920 điểm và lưu thành JPEG mới, nên vị trí chụp không còn trong file. JPEG đã sạch sẵn (không có gì ngoài hình) thì giữ nguyên, nhờ vậy file **Tải về** nhập lại được mà không ra ảnh trùng. Cả hệ thống tối đa 10 GB, và ngừng nhận khi ổ đĩa còn dưới 5 GB. Với Docker Desktop, con số này là của ổ ảo Docker, không phải ổ thật của máy, nên trên laptop chỉ có giới hạn 10 GB là đáng tin.
- Mỗi ảnh có một **nguồn**: một video, hoặc một nơi trong một ngày. Ảnh cùng nguồn rất giống nhau, nên khi chốt bản, cả nguồn vào chung một phần: học (khoảng 70%), chỉnh (15%) hoặc thi (15%). Nguồn giữ nguyên phần của nó ở mọi bản sau (`model.source_parts`).
- Bản đã chốt có bản sao riêng của nhãn, không đổi khi ảnh được sửa sau đó.
- AI khoanh và chấm model là một dòng trong `model.jobs`, mỗi lúc một việc, khởi động lại thì làm tiếp. Sau mỗi ảnh, model nghỉ đúng bằng thời gian vừa chạy. Chạy liền tay thì camera trên cùng máy mất tới 15% số hình.
- Điểm: khung tính là đúng khi cùng loại và chồng từ một nửa trở lên lên khung người đã duyệt, mỗi vật thật chỉ tính một lần.
- Tải về đi thẳng từ đĩa ra trình duyệt, qua một đường dẫn dùng một lần trong 60 giây. Danh sách đường dẫn nằm trong bộ nhớ, nên service này chạy một tiến trình.

## Nhập bộ ảnh có nhãn sẵn

File zip kiểu YOLO được mở trong trình duyệt (`web/src/modules/datasets/domain/zip.ts`), nên service này không phải mở file zip lạ. Ảnh tới theo nhóm tối đa 50 tấm, mỗi nhóm một tiến trình: đo được 25 đến 40 ảnh mỗi giây. Ảnh có nhãn được tính là đã duyệt, ảnh có dòng nhãn sai vào mục Không chắc. Cách chia học, chỉnh, thi của file được giữ, trừ khi nguồn đó đã thuộc một phần khác.

## Huấn luyện

- Lệnh nằm trong `model.trainings`, mỗi lúc một lần. [TrainingWorker](../TrainingWorker/) tới hỏi việc ở `/internal/trainings`: đường này nằm ngoài `/api` nên Gateway không chuyển tới, và phải có khóa nội bộ.
- Học xong, `next_exam` tự xếp việc: chọn mức chắc chắn trên phần chỉnh (`TUNE`), rồi thi trên phần thi (`EXAM`), cho cả bản mới lẫn bản đang được chọn. Bản mới vào danh sách với trạng thái chờ duyệt, không tự thay bản nào.

## Kiểm tra

`tests/test_probe.py` cần các gói trong `requirements.txt`. `test_models.py`, `test_datasets.py`, `test_import.py` và `test_trainings.py` cần thêm một PostgreSQL trống ở `LV_TEST_DATABASE_URL`. Trọn luồng qua web và Gateway:

```powershell
python scripts/test_stack.py verify models
python scripts/test_stack.py verify datasets
```
