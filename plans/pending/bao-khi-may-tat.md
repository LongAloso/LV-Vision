# Kế hoạch: báo khi máy tắt, ngủ hoặc mất mạng

- **Trạng thái:** đã duyệt ngày 2026-12-24. Bước 2, 3 xong, mã đã đưa lên máy đang chạy nhưng để tắt. Bước 1 và 4 để dành cho máy treo, người dùng quyết định cùng ngày
- **Ngày lập:** 2026-12-24
- **Ticket:** chưa có
- **Nối tiếp:** [gửi cảnh báo ra điện thoại](gui-canh-bao-dien-thoai.md), mục "Giới hạn cần biết"

## Vì sao cần

Chính máy này gửi tin Zalo. Máy tắt thì điện thoại im lặng, và im lặng trông giống hệt "mọi thứ vẫn ổn".

Chuyện này đang xảy ra thường xuyên. Máy đang chạy LV-Vision là laptop. Nhật ký Windows cho thấy nó ngủ cả sáu đêm từ 17 đến 23/12:

| Ngủ từ | Thức lại |
|---|---|
| 17/12 22:44 | 18/12 08:57 |
| 19/12 01:15 | 19/12 10:15 |
| 19/12 23:19 | 20/12 09:13 |
| 21/12 00:18 | 21/12 08:05 |
| 21/12 23:44 | 22/12 08:29 |
| 22/12 22:57 | 23/12 07:57 |

Tính cả bốn lần ngủ buổi chiều tối, máy ngủ khoảng 66 trong 139 giờ, **gần một nửa thời gian**. Lúc đó không có giám sát.

**Nguyên nhân, đọc từ nhật ký Windows:**
- Các lần nghỉ dài là do **có người chọn tắt máy** trong Windows. Windows tắt kiểu "khởi động nhanh" nên nhật ký ghi giống như đi ngủ. Giờ thường gặp là khoảng 17 giờ và 23 giờ, nhiều lần rút sạc ngay lúc đó.
- Các lần ngắn buổi trưa là do **gập máy** khi đang dùng pin. Windows đang đặt gập máy là ngủ, cả khi cắm sạc.
- Docker Desktop **không tự mở** cùng Windows: mục khởi động đang bị tắt. Mỗi lần mở máy lại, LV-Vision chỉ chạy sau khi có người mở Docker.

Nghĩa là câu hỏi 1 ở dưới quyết định gần hết: laptop dùng hằng ngày và tắt mỗi tối thì không giám sát cả ngày đêm được.

## Mục tiêu

1. Máy tắt, ngủ, treo hoặc mất mạng thì bạn có email trong khoảng 10 phút.
2. Máy vẫn bật nhưng phần giám sát hỏng thì cũng có email, và nói rõ hỏng phần nào.
3. Bot Zalo bị khóa hoặc mã sai thì có email, vì lúc đó Zalo không tự báo được.
4. Bớt số lần máy ngủ ngoài ý muốn. Báo được là tốt, không ngủ thì tốt hơn.

## Cách hoạt động

```text
SystemService ── mỗi 2 phút: "còn sống, giám sát chạy tốt" ──► dịch vụ bên ngoài
                                                                    │
                              10 phút không thấy gì, hoặc báo hỏng ─┴─► email ──► điện thoại
```

- Phần này nằm ở `SystemService`, nơi đã hỏi tình trạng của mọi dịch vụ. Không thêm dịch vụ mới.
- Chỉ báo "tốt" khi bộ nhận diện, camera-service, alert-service, notification-service và Redis đều trả lời. Hỏng liên tục 5 phút thì gửi báo hỏng, kèm tên phần hỏng. Khởi động lại vài chục giây khi nâng cấp không bị tính là hỏng.
- Mất camera **không** tính ở đây, vì Zalo đã báo.
- Máy chỉ gọi ra ngoài, không mở cổng.
- Dịch vụ bên ngoài biết: máy còn sống hay không, địa chỉ mạng của nhà, tên phần hỏng. **Không gửi** hình, tên người, tên camera hay nội dung cảnh báo.

## Chọn dịch vụ

| Dịch vụ | Gói miễn phí, theo trang chính thức | Hợp với mình? |
|---|---|---|
| **Healthchecks.io** (chọn) | 0 đồng, 20 mục theo dõi. Làm đúng một việc này. Đặt được chu kỳ, thời gian chờ thêm, tạm dừng, và báo hỏng ngay | Có. Đơn giản nhất. Đăng nhập bằng đường dẫn gửi qua email |
| Better Stack | 0 đồng cho cá nhân, 10 mục theo dõi, email và Slack | Dùng được, nhưng là bộ công cụ lớn, nhiều thứ mình không cần |
| UptimeRobot | 0 đồng, nhưng các trang của họ không thống nhất về việc gói này có kiểu theo dõi mình cần hay không | Không. Chưa chắc miễn phí |
| Cronitor | Chưa đọc được trang giá chính thức | Không xét |
| Để dịch vụ ngoài nhắn thẳng qua Zalo | Phải đưa mã bí mật của bot cho bên thứ ba | Không. Zalo hỏng thì cũng mất luôn kênh này |

## Cần bạn quyết định

| # | Câu hỏi | Đề xuất | Vì sao |
|---|---|---|---|
| 1 | Laptop này có ở lại nhà, bật cả ngày đêm được không? **Không** (người dùng trả lời 2026-12-24): laptop để phát triển, sau này có máy treo riêng | Có, để cố định ở nhà và cắm sạc | Mang laptop đi thì nhà không có giám sát, phần mềm không bù được. Nếu bạn cần mang đi, về lâu dài nên có một máy riêng để ở nhà |
| 2 | Dùng dịch vụ nào? | Healthchecks.io | Lý do ở bảng trên |
| 3 | Bao lâu không thấy máy thì báo? | 10 phút | Ngắn hơn thì mạng chập chờn hay khởi động lại máy cũng báo |
| 4 | Email gửi tới đâu? | Email bạn hay đọc trên điện thoại, bật thông báo cho nó | Tôi không điền giúp, bạn tự nhập ở trang của dịch vụ |

## Giả định, sai thì bạn sửa giúp

1. Bạn muốn giám sát cả ban đêm.
2. Khi cố ý tắt máy, bạn chấp nhận nhận một email, hoặc tự bấm tạm dừng ở trang của dịch vụ.
3. Một người nhận email là đủ cho lúc đầu.

## Chỗ dễ hỏng

| Chỗ | Nếu làm sót | Cách tránh |
|---|---|---|
| Địa chỉ báo là bí mật: ai có nó cũng giả được tín hiệu "còn sống" | Máy chết mà không ai được báo | Bạn tự dán vào `.env`. Không ghi vào nhật ký, không hiện trên web, có bài kiểm tra |
| Máy còn bật nhưng giám sát đã chết | Vẫn báo "tốt" | Chỉ báo tốt sau khi hỏi từng phần |
| Luồng gửi tín hiệu tự chết | Báo động giả | Đưa nó vào kiểm tra sức khỏe của `SystemService`, trang hệ thống hiện lần báo gần nhất |
| Mạng chập chờn vài giây | Báo động giả | Mỗi lần gọi chờ tối đa 10 giây, thử lại 3 lần |
| Quên cấu hình | Tưởng có bảo vệ mà không có | Trang Tình trạng hệ thống ghi rõ "Chưa bật theo dõi từ bên ngoài" |
| Email rơi vào thư rác | Không biết | Bước 4 thử thật, đánh dấu người gửi là quan trọng |
| Bộ thử riêng gọi nhầm địa chỉ thật | Tín hiệu giả che máy đã chết | Bộ thử không đọc `.env`, gọi vào máy chủ giả |

## Các bước

### 1. Bớt số lần máy ngủ (S, cần bạn)
- Tôi đọc nhật ký để tìm nguyên nhân ngủ, và thời gian Docker cần để chạy lại sau khi thức.
- Docker Desktop đang tắt lựa chọn tự mở trong phần cài đặt của nó, dù Windows vẫn có mục khởi động cùng máy. Kiểm tra xem sau khi khởi động lại, hệ thống có tự chạy không.
- Đổi cài đặt nguồn hay cài đặt Docker thì tôi hỏi bạn trước từng mục.
- Đạt khi: gập máy hoặc để qua đêm mà hệ thống vẫn chạy, theo nhật ký Windows. Khởi động lại máy và đăng nhập thì hệ thống tự lên.
- **Chờ:** không. Bước này có lợi ngay cả khi không làm các bước sau.

### 2. Gửi tín hiệu "còn sống" (S)
- File: `SystemService/app/outside.py` (mới), `app/main.py`, `docker-compose.dev.yml`, `.env.example`
- `NotificationService` cho `SystemService` biết bot có đang bị Zalo từ chối không, qua đường nội bộ có khóa.
- Đạt khi, với máy chủ giả: mọi phần tốt thì có tín hiệu; một phần hỏng 4 phút thì chưa báo hỏng, hỏng 5 phút thì báo đúng tên phần đó; bot bị từ chối thì có báo; mạng hỏng thì thử lại và không làm chậm trang hệ thống; chưa cấu hình thì không gọi đi đâu; địa chỉ không có trong nhật ký.
- Kiểm tra: `python SystemService/tests/test_outside.py` (mới), thêm vào `.github/workflows/test.yml`
- **Chờ:** không

### 3. Hiện trên web và thử trọn luồng (S)
- Trang **Tình trạng hệ thống** thêm một dòng: đang bật hay chưa, lần báo gần nhất, lỗi nếu có. Trang hướng dẫn sửa câu "Máy chủ mất điện hoặc mất mạng thì không có tin nào".
- File: `web/src/modules/system/`, `web/src/modules/guide/UserGuide.vue`, `docker-compose.test.yml`, `scripts/test_stack.py`
- Đạt khi: bài trọn luồng mới `SystemService/tests/verify_outside.py` tắt bộ nhận diện trên bộ thử riêng và thấy báo hỏng, bật lại thấy báo tốt; tám bài cũ vẫn đạt.
- **Chờ:** 2

### 4. Dùng thật (S, cần bạn)
1. Bạn tạo tài khoản ở dịch vụ đã chọn, tạo một mục theo dõi, đặt chu kỳ 2 phút và chờ thêm 8 phút.
2. Bạn chép địa chỉ báo và tự đặt vào `.env`. Tôi làm sẵn lệnh lấy từ bộ nhớ tạm như lần trước.
3. Tôi sao lưu, đưa bản mới lên máy, so số liệu.
4. Thử thật: dừng `SystemService` khoảng 12 phút, xem email có tới không. Bật lại, xem có tin "đã ổn" không.
- Đạt khi: email tới điện thoại; ghi lại thời gian thật.
- **Chờ:** 3

Cả bốn bước không cần camera.

## Kiểm lại ở bước 4

Dịch vụ trả lời mã 200 cả khi địa chỉ báo sai, chỉ khác chữ, nên code kiểm tra đúng chữ `OK`. Cần xác nhận với dịch vụ thật.

Các trang đã đọc của Healthchecks.io không nói rõ: có gửi tin khi máy chạy lại không, email có hiện tên phần hỏng không, có lưu địa chỉ mạng của mỗi lần báo không, chu kỳ ngắn nhất là bao nhiêu.

## Khi có máy treo

1. Đặt máy không ngủ, tự bật lại khi có điện, Docker tự chạy mà không cần ai đăng nhập.
2. Chuyển dữ liệu bằng `scripts/backup.py`. Ảnh và clip minh chứng, file `.env` không có trong bản sao lưu, phải chuyển riêng. Thiếu `CAMERA_RTSP_KEY` cũ thì không đọc được địa chỉ camera.
3. **Xóa `ZALO_BOT_TOKEN` trên laptop.** Hai máy cùng giữ một bot thì tin bị gửi hai lần, và mã ghép có thể rơi vào máy kia. Muốn thử tin trên laptop thì tạo bot thứ hai, gói miễn phí cho 3 bot.
4. Bật phần báo khi máy tắt (bước 4 ở trên) chỉ trên máy treo.

## Không làm trong kế hoạch này

- Không gửi cảnh báo ngã qua email. Kênh dự phòng cho cảnh báo là việc riêng.
- Không điều khiển máy từ xa, không tự bật máy.
- Không mua hay cài máy mới.

## Nguồn (xem ngày 2026-12-24)

- Healthchecks.io: [giá](https://healthchecks.io/pricing/), [địa chỉ báo](https://healthchecks.io/docs/http_api/), [chu kỳ và thời gian chờ](https://healthchecks.io/docs/configuring_checks/), [báo hỏng](https://healthchecks.io/docs/signaling_failures/), [thử lại khi mạng lỗi](https://healthchecks.io/docs/reliability_tips/), [quyền riêng tư](https://healthchecks.io/privacy/)
- Better Stack: [giá](https://betterstack.com/pricing), [tài liệu](https://betterstack.com/docs/uptime/cron-and-heartbeat-monitor/)
- UptimeRobot: [giá](https://uptimerobot.com/pricing/), [ai dùng được gói miễn phí](https://help.uptimerobot.com/en/articles/11604710-who-should-use-uptimerobot-s-free-plan), [bài nói tính năng này thuộc gói trả tiền](https://uptimerobot.com/blog/new-feature-heartbeat-monitoring/)

## Tiến độ

| Bước | Trạng thái |
|---|---|
| Duyệt kế hoạch | Đã duyệt 2026-12-24 |
| 1 | Đã tìm ra nguyên nhân. Không đổi cài đặt laptop. Làm trên máy treo |
| 2 | Xong |
| 3 | Xong. Chín bài trọn luồng đạt |
| 4 | Làm trên máy treo. Bật trên laptop thì mỗi lần tắt máy đều có email vô ích |
