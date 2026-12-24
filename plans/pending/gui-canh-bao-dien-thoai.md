# Kế hoạch: gửi cảnh báo ra điện thoại

- **Trạng thái:** đã duyệt ngày 2026-12-24. Bước 1 đến 4 xong, bước 5 đã chạy với Zalo thật, còn thử với camera thật
- **Ngày lập:** 2026-12-24, sửa lần 2 cùng ngày: gửi kèm ảnh
- **Ticket:** chưa có
- **Nối tiếp:** [nâng cấp luồng phân tích video](nang-cap-luong-phan-tich-video.md), dòng "Gửi cảnh báo qua email/Zalo: để sau"

## Mục tiêu

Hiện phải có người mở web mới biết có cảnh báo. Sau khi làm xong:

1. Có người ngã hoặc nằm bất động thì điện thoại của người nhận có tin Zalo trong vòng 10 giây kể từ lúc cảnh báo hiện trên web, khi mạng bình thường. Ảnh lúc xảy ra tới ngay sau đó, để ở xa cũng biết là thật hay báo nhầm.
2. Camera mất kết nối quá 5 phút cũng có tin, và có tin khi nối lại được. Mất camera mà không ai biết thì cũng như không có hệ thống.
3. Mất mạng một lúc thì tin được gửi bù, không mất và không dội lại hàng loạt tin cũ.

## Chọn kênh

| Kênh | Chi phí | Cần gì | Hợp với mình? |
|---|---|---|---|
| **Zalo Bot** (chọn) | Miễn phí: 3 bot, 50 người, 3.000 tin mỗi tháng | Tài khoản Zalo cá nhân đã xác thực. Người nhận nhắn cho bot một lần | Có. Ai cũng có sẵn Zalo, không cần giấy phép kinh doanh, gửi được cả ảnh |
| Zalo OA (tin ZNS) | Tính tiền từng tin | Tài khoản doanh nghiệp xác thực, mẫu tin phải duyệt | Không. Dành cho công ty nhắn khách hàng |
| Telegram | Miễn phí | Ứng dụng Telegram | Không. Nhà mạng Việt Nam được lệnh chặn từ tháng 5/2025, tin quan trọng không nên dựa vào |
| Email (Gmail) | Miễn phí, khoảng 500 thư mỗi ngày | Bật xác minh hai bước, tạo mật khẩu ứng dụng | Làm kênh dự phòng sau này. Thư dễ bị bỏ lỡ lúc khẩn cấp |
| ntfy | Miễn phí, khoảng 250 tin mỗi ngày | Cài thêm ứng dụng | Để sau. Trên Android có thể đặt cho kêu cả khi "Không làm phiền", nhưng bản iPhone còn yếu |

Con số của Zalo Bot lấy từ trang chính thức ngày 2026-12-24 và có thể thay đổi. Zalo có quyền khóa bot không báo trước, nên kênh dự phòng là việc nên làm tiếp theo.

## Cách hoạt động

```text
AlertService ──► Redis notifications:events ──► NotificationService
                                                 ├─► chuông trên web (như hiện nay)
Bộ nhận diện ◄── hỏi trạng thái mỗi 30 giây ─────┤
                                                 └─► bảng tin chờ gửi ──► Zalo Bot ──► điện thoại
```

- Phần gửi tin nằm trong `NotificationService`, chạy riêng một luồng. Zalo lỗi hay chậm thì chuông trên web vẫn chạy bình thường.
- Máy chỉ gọi ra ngoài. **Không mở cổng, không đưa web hay camera lên Internet.**
- Tin mẫu: `🔴 Người bị ngã. Phòng khách, camera Cửa chính, 21:04:12 ngày 24/12. Hãy kiểm tra ngay.`
- **Tin chữ gửi trước, ảnh gửi ngay sau** thành tin thứ hai. Ảnh lỗi hay chậm không được làm chậm tin chữ. Một cảnh báo vì vậy tốn 2 tin trong hạn mức, tức khoảng 1.500 cảnh báo mỗi tháng nếu có một người nhận.
- Ảnh là ảnh minh chứng đang hiện trên web, có vẽ khung xương. Service tải ảnh thẳng lên Zalo, không cần địa chỉ công khai. Ảnh lớn nhất hiện có là 524 KB, Zalo nhận tới 10 MB.
- Không kèm đường dẫn vào web, vì web chỉ mở được trên máy này.

## Cần bạn quyết định

| # | Câu hỏi | Đề xuất | Vì sao |
|---|---|---|---|
| 1 | Dùng kênh nào? | Zalo Bot | Miễn phí và dùng ngay được |
| 2 | Có kèm ảnh không? | **Có** (người dùng quyết định 2026-12-24). Từng người nhận có nút tắt ảnh riêng | Ở xa nhìn ảnh là biết thật hay báo nhầm. Đổi lại, ảnh trong nhà nằm trên máy chủ Zalo và trong điện thoại người nhận, xóa trên web không xóa được ở đó |
| 3 | Gửi cảnh báo nào? | Mặc định chỉ mức **Nghiêm trọng** (ngã, nằm bất động). Từng người có thể chọn nhận thêm mức Cảnh báo (ngồi, vùng cấm) | Đã có ngày 36 cảnh báo ngồi và vùng cấm. Gửi hết thì người nhận sẽ tắt thông báo |
| 4 | Có báo khi mất camera không? | Có, sau 5 phút | Đúng tình huống hôm nay |

## Giả định, sai thì bạn sửa giúp

1. Người nhận là bạn và vài người thân, dưới 50 người.
2. Ai có quyền `Alert.Manage` thì được thêm, xóa người nhận. Không tạo quyền mới.
3. Người trong nhà biết và đồng ý việc ảnh của họ được gửi qua Zalo.
4. Tin gửi cả ngày lẫn đêm. Muốn vùng nào nghỉ giờ nào thì dùng lịch của vùng, đã có sẵn.

## Chỗ dễ hỏng

| Chỗ | Nếu làm sót | Cách tránh |
|---|---|---|
| Mã bí mật của bot nằm ngay trong địa chỉ gọi Zalo | Thư viện `httpx` tự ghi địa chỉ vào nhật ký, **lộ mã** | Tắt dòng nhật ký đó, che mã trong mọi thông báo lỗi, có bài kiểm tra |
| Người lạ tìm thấy bot và nhắn vào | Người lạ nhận được cảnh báo nhà bạn | Chỉ nhận người gửi đúng mã 6 số do web tạo, dùng một lần, hết hạn sau 5 phút, sai 5 lần thì hủy |
| Bật lần đầu, hoặc khôi phục bản sao lưu | Gửi dồn hàng chục tin cũ | Không gửi cảnh báo đã quá 60 phút |
| Mất mạng, Zalo bảo trì | Mất tin | Ghi tin vào cơ sở dữ liệu trước, thử lại thưa dần trong 60 phút. Tin gửi bù ghi rõ giờ xảy ra |
| Gửi xong nhưng không nhận được trả lời | Không biết đã tới chưa | Gửi lại. Thà trùng một tin còn hơn mất |
| Một tình huống tạo nhiều cảnh báo | Điện thoại kêu liên tục, hết hạn mức | Cùng camera và cùng hành vi thì tối đa 1 tin mỗi 5 phút, tin sau ghi thêm số lần. Đếm tin trong tháng, đến 80% thì báo trên web, từ 95% chỉ gửi chữ, và chỉ mức Nghiêm trọng |
| Ảnh không gửi được (file đã bị dọn, Zalo từ chối) | Mất luôn cả cảnh báo | Tin chữ đã đi trước. Ảnh thử lại vài lần trong 10 phút rồi bỏ, ghi lý do ở trang cài đặt |
| Ảnh gửi nhầm người | Lộ hình trong nhà | Chỉ gửi cho người đã ghép mã. Tắt ảnh hoặc xóa người nhận thì hủy ngay ảnh đang chờ. Nhật ký không ghi ảnh hay địa chỉ ảnh |
| Camera chập chờn | Tin "mất", "có lại" liên tục | Mất đủ 5 phút mới báo, có lại ổn định 1 phút mới báo |
| Bộ thử riêng dùng nhầm bot thật | Tin thử tới người thật | Bộ thử không đọc `.env`, gửi vào máy chủ Zalo giả |

## Các bước

### 1. Gửi được tin và không mất tin (M)
- `AlertService` thêm vào sự kiện `lv.alert.created`: tên hành vi, tên camera, địa điểm, thời điểm, địa chỉ ảnh. Sự kiện kiểu cũ vẫn đọc được.
- `NotificationService` thêm hai bảng: người nhận, và tin chờ gửi (mỗi cảnh báo, mỗi người nhận chỉ một tin chữ và một ảnh). Thêm luồng gửi, thử lại, gộp tin, đếm hạn mức.
- Lấy ảnh qua Gateway bằng khóa nội bộ, giống cách vừa dùng để kiểm tra 51 ảnh cũ, nên thêm bộ nhận diện mới không phải sửa chỗ này.
- File: `AlertService/app/workers/consumer.py`, `NotificationService/app/store.py`, `app/live.py`, `app/delivery.py` (mới), `app/zalo.py` (mới), `docker-compose.dev.yml`, `.env.example`, `docs/API-CONTRACT.md`
- Đạt khi: với Zalo giả, một cảnh báo ngã tạo đúng một tin chữ rồi một ảnh cho mỗi người nhận; ảnh lỗi thì tin chữ vẫn tới đúng lúc; người tắt ảnh chỉ nhận chữ; Zalo tắt 2 phút rồi bật lại thì tin vẫn tới; khởi động lại service giữa chừng không mất tin; mã bot không có trong nhật ký.
- Kiểm tra: `python NotificationService/tests/test_delivery.py` (mới, chạy với PostgreSQL thật), thêm vào `.github/workflows/test.yml`
- **Chờ:** không

### 2. Ghép điện thoại và trang cài đặt (M)
- Trang mới **Cài đặt → Nhận tin trên điện thoại**: bot đã sẵn sàng chưa, danh sách người nhận, mức muốn nhận, có nhận ảnh hay không, nút **Gửi thử**, số tin đã dùng trong tháng, lỗi gần nhất.
- Thêm người nhận: web hiện mã 6 số, người đó nhắn mã cho bot. Service chỉ hỏi Zalo tin mới trong lúc chờ ghép.
- File: `NotificationService/app/main.py`, `app/auth.py`, `app/pairing.py` (mới), `web/src/modules/phones/` (mới), `web/src/router/index.ts`, `web/src/layout/navigation.ts`
- Đạt khi: mã sai, mã hết hạn, mã dùng lại đều bị từ chối; người chỉ có `Alert.Read` không thêm, xóa được; xóa người nhận thì tin và ảnh đang chờ của họ bị hủy.
- Kiểm tra: `python NotificationService/tests/test_pairing.py` (mới), bộ kiểm tra của web
- **Chờ:** 1

### 3. Báo khi mất camera (S)
- `NotificationService` hỏi bộ nhận diện mỗi 30 giây qua đường nội bộ đã có, `GET /streams`: camera có trong danh sách mà `connected` là sai thì tính là mất; không có trong danh sách là người dùng đã tắt. Không dùng trạng thái ở `CameraService`, vì ở đó hai trường hợp này giống hệt nhau. Tên camera lấy từ `CameraService`.
- Bộ nhận diện không trả lời thì mọi camera đang theo dõi đều tính là mất.
- Tin gửi cho mọi người nhận, không phụ thuộc mức họ chọn.
- File: `NotificationService/app/camera_watch.py` (mới), `docker-compose.dev.yml` (thêm khóa nội bộ)
- Đạt khi: mất 4 phút thì im lặng; mất 5 phút thì một tin; có lại 1 phút thì một tin; camera do người dùng tắt thì không báo; bộ nhận diện dừng 5 phút cũng có tin.
- Kiểm tra: `python NotificationService/tests/test_camera_watch.py` (mới)
- **Chờ:** 1

### 4. Thử trọn luồng trên bộ thử riêng (S)
- Dựng Zalo giả trong bộ thử, chạy từ hình camera giả đến tin nhận được. Khôi phục bản sao lưu cũ không gửi tin cũ.
- Đạt khi: tám bài trọn luồng đạt, gồm bảy bài cũ và `NotificationService/tests/verify_phone.py` (mới).
- **Chờ:** 2, 3

### 5. Dùng bot thật (S, cần bạn)
1. Bạn mở Zalo, tìm **Zalo Bot Manager**, chọn **Tạo bot**, đặt tên bắt đầu bằng "Bot", ví dụ `Bot LV-Vision`.
2. Zalo gửi mã bí mật cho bạn. Bạn **tự dán vào file `.env`**, không gửi mã đó cho tôi hay cho ai.
3. Đưa bản mới lên máy như lần trước: sao lưu, bật, so số liệu.
4. Bạn ghép điện thoại, bấm **Gửi thử** (chữ kèm một ảnh mẫu, không phải ảnh nhà bạn), rồi bật chuông riêng cho cuộc trò chuyện với bot trong Zalo.
- Đạt khi: tin thử tới điện thoại; đo thời gian thật từ lúc có cảnh báo đến lúc nhận tin.
- **Chờ:** 4

Không cần camera thật cho bước 1 đến 4. Ở bước 5, tin "mất camera" thử được ngay cả khi camera chưa cắm.

## Kiểm lại với Zalo thật ở bước 5

Đã biết: `getMe` trả thêm `display_name` là tên người dùng nhìn thấy, tài liệu không ghi trường này.

Tài liệu Zalo không nói rõ các điểm này:
- Ảnh có chú thích thì thông báo trên màn hình khóa hiện chú thích hay chỉ hiện "[Hình ảnh]". Nếu hiện chú thích, có thể gộp chữ và ảnh thành một tin để đỡ tốn hạn mức.
- Bot nhắn chủ động được cho người đã từng tương tác, nhưng "theo chính sách nhắn tin chủ động". Chưa rõ người nhận im lặng lâu thì có bị chặn không. Nếu có, trang cài đặt phải hiện lỗi và nhắc người đó nhắn lại cho bot.
- Cách Zalo giữ và xóa tin mới khi service hỏi. Tài liệu khuyên chỉ dùng cách hỏi này khi thử nghiệm. Mình chỉ dùng lúc ghép điện thoại, việc gửi cảnh báo không phụ thuộc vào nó.

## Giới hạn cần biết

- **Đây không phải thiết bị báo động y tế.** Điện thoại tắt tiếng, mất mạng hoặc Zalo lỗi thì tin không tới kịp. Luật ngã và nằm bất động cũng chưa được thử tại phòng thật.
- **Máy tính tắt, mất điện hoặc nhà mất mạng thì không có tin nào**, vì chính máy này gửi tin. Muốn biết phải có một nơi bên ngoài theo dõi máy, để thành việc riêng.

## Không làm trong kế hoạch này

- Không gửi clip.
- Không mở web ra Internet, không xử lý cảnh báo từ Zalo.
- Không làm email, ntfy, tin nhắn SMS hay gọi điện.
- Không đổi luật báo động.

## Nguồn (xem ngày 2026-12-24)

- Zalo Bot: [giá và giới hạn](https://bot.zaloplatforms.com/#pricing), [tạo bot](https://bot.zaloplatforms.com/docs/create-bot/), [gửi tin](https://bot.zaloplatforms.com/docs/apis/sendMessage/), [gửi ảnh](https://bot.zaloplatforms.com/docs/apis/sendPhoto/), [mã lỗi](https://bot.zaloplatforms.com/docs/error-code/), [điều khoản](https://bot.zaloplatforms.com/docs/terms/)
- Zalo OA: [điều kiện, bài của FPT Shop](https://fptshop.com.vn/tin-tuc/thu-thuat/zalo-zns-la-gi-174686)
- Telegram: [lệnh chặn, VnExpress](https://e.vnexpress.net/news/tech/tech-news/vietnam-orders-telecom-operators-to-block-telegram-4889832.html). Chưa tìm được nguồn chính thức cho tình trạng cuối năm 2026
- Gmail: [giới hạn gửi](https://support.google.com/mail/answer/22839), [mật khẩu ứng dụng](https://support.google.com/accounts/answer/185833)
- ntfy: [gửi tin](https://docs.ntfy.sh/publish/), [điện thoại](https://docs.ntfy.sh/subscribe/phone/)

## Tiến độ

| Bước | Trạng thái |
|---|---|
| Duyệt kế hoạch | Đã duyệt 2026-12-24 |
| 1 | Xong |
| 2 | Xong. Trang nằm ở `web/src/modules/phones/` |
| 3 | Xong |
| 4 | Xong ngày 2026-12-24. Tám bài trọn luồng đạt. Zalo giả hỏng rồi có lại: tin tới sau 5 giây. Khôi phục bản sao lưu: tin cũ 2 giờ bị bỏ, tin mới 1 phút vẫn gửi |
| 5 | Đã ghép điện thoại thật ngày 2026-12-24. Tin ghép xong, tin thử kèm ảnh và tin mất camera đều được Zalo nhận ngay lần đầu, chờ trong hàng dưới 1 giây; người dùng xác nhận tin đã tới. Còn lại khi có camera: tin nối lại, và cảnh báo ngã hoặc nằm thật kèm ảnh |
