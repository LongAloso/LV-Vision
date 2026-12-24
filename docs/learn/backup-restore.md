# Sao lưu và khôi phục dữ liệu

## Nói dễ hiểu

Camera, vùng, cảnh báo và tài khoản nằm trong hai cơ sở dữ liệu bên trong Docker. Hỏng ổ đĩa hoặc bấm nhầm "Reset" trong Docker là mất hết. Một lệnh chép cả hai ra thư mục `backups/`, rồi tự thử khôi phục bản vừa chép vào một chỗ tạm để chắc chắn nó dùng được.

## Sao lưu

```powershell
python scripts/backup.py backup
```

Mất khoảng 20 giây, hệ thống vẫn chạy bình thường. Kết quả là thư mục `backups/<ngày-giờ>/` gồm:

| File | Nội dung |
|---|---|
| `postgres.dump` | Camera, địa điểm, vùng, danh mục hành vi, cảnh báo, khắc phục, thông báo |
| `sqlserver.bak` | Tài khoản, vai trò, quyền |
| `info.json` | Thời điểm và số dòng của từng bảng, để đối chiếu |

Thư mục này nằm cùng ổ đĩa với hệ thống, nên hãy **chép nó sang USB hoặc máy khác**. Git bỏ qua thư mục này; đừng đưa nó lên mạng vì có dữ liệu tài khoản.

## Hai thứ bản sao KHÔNG có

1. **File `.env`.** Địa chỉ camera được khóa bằng `CAMERA_RTSP_KEY` trong file này. Mất khóa thì bản sao vẫn còn tên camera và vùng, nhưng không đọc lại được địa chỉ; phải nhập lại từng camera. Hãy cất `.env` ở nơi an toàn, **tách khỏi** bản sao: ai có cả hai thì đọc được mật khẩu camera.
2. **Ảnh và clip minh chứng.** Chúng nặng và chỉ giữ 30 ngày. Khôi phục xong, cảnh báo cũ vẫn có trong danh sách nhưng có thể thiếu ảnh.

## Khôi phục

```powershell
python scripts/backup.py restore backups/<ngày-giờ>
```

Lệnh này thay **toàn bộ** dữ liệu đang dùng. Trình tự của nó:

1. Thử bản sao vào chỗ tạm và so số dòng. Bản hỏng thì dừng ngay, chưa đụng gì.
2. Cho xem bản sao có gì và đang dùng có gì, rồi chờ gõ `KHOI PHUC`.
3. Tự sao lưu dữ liệu hiện tại, phòng khi chọn nhầm.
4. Dừng các dịch vụ đang dùng dữ liệu, thay dữ liệu, so số dòng, rồi bật lại.

Chỉ muốn biết một bản sao còn tốt không: `python scripts/backup.py check backups/<ngày-giờ>`.

## Kiến thức liên quan

- Trong lúc sao lưu, cảnh báo mới vẫn có thể tới. Vì vậy lệnh đếm số dòng **trước và sau**, và chấp nhận bản sao nằm giữa hai số đó.
- `pg_dump` chụp dữ liệu tại một thời điểm duy nhất, nên các bảng luôn khớp nhau dù hệ thống đang chạy.
- Mật khẩu cơ sở dữ liệu được đọc ngay trong container, nên không hiện trên màn hình hay trong lịch sử lệnh.
