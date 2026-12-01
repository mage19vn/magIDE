# Bầy Mo 1.4 — đi, cụng cạnh, leo rồi rơi

**1.4.4:** thiết lập camera và màn hình một lần tại máy người nhận. Chọn nguồn, bấm **Cho phép camera và màn hình** (hoặc chỉ một nguồn). Mo nhớ lựa chọn cả sau khi khởi động lại, ràng buộc tài khoản Windows/máy, đúng bot/Chat ID và nguồn. Có **Để sau**, không tự cấp quyền từ config/ZIP. Bước thiết lập chưa mở camera hay chụp màn hình.

**1.4.3:** bỏ khung xem trước lớn. Khi đang chia sẻ chỉ còn thanh **302×44 px** ở góc, kéo đổi chỗ, báo nguồn/đếm ngược/Dừng. Thanh không lấy focus và không chiếm khung chat/cài đặt. Thêm cấp quyền trước từng nguồn trong phiên Mo, để Telegram mở ngay nguồn đã cấp mà không hỏi lại. Không có chế độ mở camera/màn hình khi người dùng chưa cấp quyền tại máy.

**1.4.2:** khi Mo khởi động và nối được bot, gửi Telegram một tin "Bầy Mo đã được mở trên máy tính", kèm tên người nhận và thời điểm mở. Áp dụng cả khi Mo khởi động cùng Windows; bấm app lần hai chỉ gọi phiên cũ, không báo trùng. Nếu mất mạng lúc mở thì chờ kết nối thành công, vẫn ghi giờ mở ban đầu. Mỗi lần chạy chỉ thử gửi một thông báo đã được đưa vào hàng đợi; lỗi chưa xác nhận không tự gửi lặp. Có thể tắt **Cài đặt → Đường thư → Báo qua Telegram khi mở Bầy Mo**, hoặc đặt `preferences.notify_on_open` thành `false`. Tin báo không chứa ảnh, IP hay tên tài khoản máy. Các kiểm tra tự động không gửi báo thật.

Camera và màn hình đều mặc định **10 phút/phiên**, tính từ lúc bấm đồng ý tại máy, không tính từ lúc yêu cầu trên Telegram. Nút đồng ý và /guide ghi rõ 10 phút, khung chỉ báo đếm ngược dạng phút:giây. Hết 10 phút tự dừng; không tự gia hạn hay tự cấp quyền cho phiên tiếp theo.

**1.4.1:** bật **Pet đứng yên** trong **Cài đặt → Thói quen**, menu chuột phải lên bò hoặc khay hệ thống. Mo dừng tự đi/leo và vẫn làm trò tại chỗ. Nếu đang trên cao, Mo xuống đất trước. Tùy chọn được lưu; tin nhắn/nhắc nhở không tự bật đi lại. Bỏ chọn để đi tiếp; `/idle` bật đứng yên, `/walk` tắt đứng yên. Muốn mặc định đứng yên trên máy mới thì đặt `preferences.wander` thành `false` trong config.json.

**1.4:** mặc định là nguyên file `Bầy Mo 1.3/config.json` (config V3). Mo đi qua lại ở đáy, cụng cạnh trái/phải, leo tới độ cao ngẫu nhiên 1/2–2/3 chiều cao vùng làm việc rồi trượt chân và rơi có gia tốc. Có sao va chạm, đổi tư thế bám leo, nét trượt, vệt rơi, nén/nảy người và bụi tiếp đất, quay đầu để đi về cạnh đối diện. Không đi qua cạnh trên. Tôn trọng taskbar theo config V3; kéo thả giữa không trung sẽ rơi về đáy. Chọn Ngồi yên hoặc một trò trong lúc leo sẽ thả Mo về đất an toàn; chỉ tự chọn trò ngẫu nhiên lúc đang ở đáy. Chế độ giảm chuyển động để Mo ở đáy, không leo/rơi liên tục.

**1.3:** khung chat kiểu Messenger, bong bóng hai phía, ô nhập tự giãn, nút gửi gọn. Trò chơi/cài đặt chuyển vào nút **···**; không có bảng giới thiệu hay danh sách nút trong chat. Tin mới luôn có thông báo ngay cả khi đang mở chat/cài đặt, tối đa ba tin gần nhất trên màn hình; tin cũ trượt lên, tin mới trượt vào, hết hạn từng tin và mờ đi. Bấm thông báo để mở chat. Chế độ giảm chuyển động bỏ hiệu ứng. Gõ **`/guide`** bất cứ lúc nào để nhắc lại các lệnh; không cần đọc hướng dẫn trong app.

**1.2:** Mo luôn nổi, không tự ẩn khi app khác toàn màn hình. Có lệnh điều khiển 24 trò và chia sẻ ảnh màn hình/camera qua Telegram **sau khi Mây đồng ý trên máy cho từng phiên**. Bản cũ vẫn giữ nguyên. Thoát bản cũ và sao chép `config.json` hoặc `.env` đã điền sang thư mục 1.3 nếu muốn giữ kết nối; bản ZIP mới không chứa token thật.

Không cần Groq hay AI. Mây gõ trong Bầy Mo, bot chuyển thư tới Telegram của bạn. Bạn trả lời **trong chat riêng với chính bot đó**, Mo sẽ hiện bong bóng và thêm tin vào góc nhỏ của Mây. Không cần Mây cài Telegram. Mỗi bot dành cho một Bầy Mo đang chạy.

## Cài nhanh bằng giao diện

1. Trong Telegram, mở **@BotFather**, dùng `/newbot` để tạo một bot riêng, giữ token được cấp.
2. Trên tài khoản Telegram **của bạn**, mở bot vừa tạo, bấm **Start** và gửi một tin bất kỳ. Bot phải được người nhận bắt đầu chat trước khi có thể gửi tin.
3. Trong Bầy Mo, chuột phải vào bò hoặc nút **···** trong chat → **Cài đặt → Đường thư**. Dán token, bấm **Kiểm tra bot**, rồi **Tìm Chat ID**. Chọn đúng tài khoản của bạn. Nếu không tìm thấy, gửi thêm tin vào bot rồi bấm tìm lại.
4. Bật **Nối đường thư hai chiều** rồi **Lưu và nối đường thư**. Đóng cài đặt, bấm bò để mở góc nhỏ, gửi một tin thử. Thư sẽ tới Telegram của bạn.
5. Bạn nhắn lại bằng chữ trong chat với bot, hoặc dùng Reply vào thư vừa nhận. Bầy Mo mang tin đó về Mây. Tin không bắt buộc phải dùng Reply. `/guide`, `/start` và `/help` hiện hướng dẫn ở Telegram; các lệnh không được hiển thị như thư của người thương.

Chỉ **Chat ID cá nhân đã cấu hình** gửi thư về được. Tin từ người khác, nhóm và bot khác bị bỏ qua. Gửi/nhận chữ và chú thích ảnh/video; không tải tệp đính kèm, không thực thi lệnh hoặc mở liên kết trong tin nhắn.

## Lệnh Telegram

Trong **Cài đặt → Đường thư**, bấm **Thêm menu lệnh vào bot Telegram của bạn** để đăng ký menu cho đúng Chat ID. Có thể gõ lệnh trực tiếp mà không đăng ký.

| Lệnh | Tác dụng |
| --- | --- |
| `/guide`, `/help`, `/start`, `/status` | Hướng dẫn, tình trạng Mo và phiên chia sẻ |
| `/heart`, `/hug`, `/grass`, `/lick`, `/jump`, `/sleep` | Thả tim, ôm, gặm cỏ, liếm màn hình, nhảy, ngủ |
| `/walk`, `/idle`, `/home` | Đi dưới đáy/leo/rơi, ngồi yên, về góc màn hình |
| `/wave`, `/dance`, `/spin`, `/shy`, `/read`, `/yawn` | Vẫy, múa, xoay, ngại, đọc sách, ngáp |
| `/stars`, `/bubbles`, `/stretch`, `/sneeze`, `/celebrate` | Sao, bong bóng, vươn vai, hắt xì, hoa giấy |
| `/flower`, `/sit`, `/float`, `/blush`, `/rain` | Ngửi hoa, ngồi, bay, má hồng, mưa nhỏ |
| `/action jump` | Chọn trực tiếp một ID trong 24 hoạt động |
| `/say nội dung` | Gửi một lời nhắn được tô nổi |
| `/remind water`, `/remind eyes`, `/remind love` | Mang lời nhắc uống nước, nghỉ mắt, lời thương |
| `/screen`, `/camera` | Xin mở phiên ảnh màn hình/camera |
| `/stop` | Dừng ngay phiên/yêu cầu chia sẻ, kể cả khi tắt điều khiển trò chơi |

Chỉ lệnh mới trong khoảng 30 giây được xử lý; lệnh tồn lâu không tự chạy lại khi app lên mạng. Không có lệnh chạy shell, đọc tệp, điều khiển chuột/bàn phím, tắt chỉ báo hay tự cấp quyền camera. Mây tắt điều khiển trò chơi trong **Đường thư** nếu muốn; tin nhắn hai chiều vẫn hoạt động.

## Xem màn hình/camera từ Telegram

1. Trên máy Mây, mở **Cài đặt → Chia sẻ**. Muốn hỏi từng lần thì bật **Cho phép nhận yêu cầu chia sẻ**; mục này không tự cấp quyền chụp/mở camera.
2. Lần mở đầu khi đã có kết nối Telegram, Mo hiện **Thiết lập chia sẻ**. Có thể mở lại ở **Cài đặt → Chia sẻ → Thiết lập camera và màn hình…**. Chọn màn hình/camera và bấm **Cho phép camera và màn hình**, hoặc bỏ chọn để chỉ cấp một nguồn. Không có camera thì chỉ cấp màn hình; camera gắn thêm cần được chọn và cho phép riêng. **Để sau** đóng khung và nhớ quyết định, không cấp quyền. Hai nút cấp trước từng nguồn vẫn dùng được.
3. Sau khi cho phép, bạn gõ `/screen` hoặc `/camera`. Nguồn đã cấp mở ngay với thanh chỉ báo nhỏ, kể cả sau khi mở lại Mo. Nguồn chưa cấp thì Mo hỏi tại máy (45 giây); Mây chọn nguồn và đồng ý 10 phút, có tùy chọn **Nhớ quyền nguồn này trên máy, kể cả khi mở lại Mo**. Bước cấp trước chưa chụp ảnh/mở camera. Camera vẫn cần quyền Windows; không có quyền thì không thu hình.
4. Một ảnh gửi tới Telegram được cập nhật tối đa mỗi 5 giây, có giờ chụp trong chú thích. Đây là **ảnh cập nhật định kỳ, không phải video livestream liên tục**; không có âm thanh. Mạng chậm chỉ giữ một lần gửi đang chạy, không dồn ảnh. Mở tin ảnh trong Telegram để xem; nếu trình xem giữ ảnh cũ, quay lại chat để thấy bản cập nhật.
5. Thanh nhỏ luôn hiển thị nguồn, đếm ngược và **Dừng**, không có video xem trước. Bấm Dừng/đóng/ẩn/thu nhỏ thanh, tắt nhận yêu cầu, ẩn Mo hoặc đổi/tắt bot thì dừng và thu hồi quyền. **Dừng và tắt chia sẻ** ở menu khay còn tắt nhận yêu cầu mới. Mở chat/cài đặt không dừng chia sẻ và không che thanh.
6. `/stop`, hết 10 phút hoặc thoát Mo dừng phiên hiện tại. Quyền đã nhớ còn hiệu lực thì lệnh mới có thể mở lại. App không tự mở lại camera/chia sẻ khi khởi động hay tự gia hạn. Nguồn bị tháo/lỗi không được thay bằng nguồn khác; chọn lại tại máy khi cần.

Quyết định lưu riêng trong `sharing-consent.dat` tại thư mục dữ liệu người dùng của app (`%LOCALAPPDATA%/BayMoGift/BayMo`), được Windows DPAPI bảo vệ theo tài khoản và máy, không nằm cạnh exe hay trong ZIP. File không chứa token dạng rõ. Chuyển ZIP sang máy khác vẫn cần người nhận cho phép một lần. Nếu Windows không bảo vệ/lưu được quyền thì Mo báo lỗi, không tự cho phép; vẫn có thể dùng đồng ý từng phiên và bỏ chọn nhớ quyền. Nút **Dừng và thu hồi quyền đã cấp** trong Cài đặt xóa quyền đã nhớ.

Ảnh có thể được người nhận/Telegram lưu lại. App không lưu ảnh vào đĩa; ảnh chỉ được mã hóa JPEG trong bộ nhớ để gửi tới Chat ID đã chọn. `/stop` ngừng lấy/gửi thêm ảnh; những ảnh đã gửi tới Telegram không tự bị xóa. Không chụp hay thử camera thật trong các kiểm tra tự động.

## Cài bằng file

Cạnh `BayMo.exe` có `config.json`:

```json
{
  "preferences": {
    "recipient": "Mây",
    "sender": "Tên bạn",
    "reminders": true,
    "water_enabled": true,
    "water_minutes": 30,
    "eyes_enabled": true,
    "eyes_minutes": 20,
    "love_enabled": true,
    "love_minutes": 45,
    "telegram_seconds": 12,
    "telegram_actions": true,
    "sharing_requests": false
  },
  "telegram": {
    "enabled": true,
    "bot_token": "DAN_TOKEN_BOT_VAO_DAY",
    "chat_id": "CHAT_ID_CUA_BAN"
  }
}
```

Các giá trị `preferences` là cài đặt ban đầu: tên, màu, ngoại hình, cỡ bò, tốc độ, cloud, nhắc nhở, thông báo Windows… File đi kèm có sẵn các tùy chọn phổ biến. Các khóa khác trong `apps/bay_mo/model.py:DEFAULTS` cũng được chấp nhận. Không cần sửa mã nguồn.

**Lần đầu** Mo nạp mặc định từ file. Những lần sau ưu tiên cài đặt đã lưu trên máy, không tự ghi đè thay đổi của Mây. Sau khi sửa file trên máy đã chạy Mo, bấm **Cài đặt → Đường thư → Nạp lại cấu hình ban đầu**. Token được nạp mỗi lần mở app. Đóng/mở lại cài đặt để thấy toàn bộ giá trị vừa nạp. Cài đặt của MagIDE/Gam không bị ảnh hưởng.

Nếu thích `.env`, sao chép `.env.example` thành `.env` cạnh exe, điền:

```dotenv
TELEGRAM_BOT_TOKEN=TOKEN_CUA_BAN
TELEGRAM_CHAT_ID=CHAT_ID_CUA_BAN
```

Vẫn bật đường thư trong `config.json` hoặc giao diện. Thứ tự ưu tiên bí mật: **biến môi trường → .env → config.json**. Không dùng thay thế biến, chạy shell hay mã từ `.env`. Token chỉ nằm trong file kết nối của bạn, không lưu trong lịch sử chat hoặc registry cài đặt. Token cho phép sử dụng bot: chỉ gửi bản đã điền token cho người bạn tin cậy, không đăng công khai.

## Cách Mo hiển thị

- Chat, cài đặt và danh sách trò chơi chỉ mở **một khung tương tác một lần**. Mở cài đặt tự đóng chat; đóng cài đặt không bật lại khung trước đó. Thông báo mới vẫn hiện, không lấy focus khi bạn gõ.
- Tin mới xuất hiện ngay trong chat và cụm thông báo trên đầu bò, đẩy tin cũ lên thay vì xếp hàng chờ tin cũ tắt. Mỗi tin tự hết hạn theo thời gian cài đặt; tối đa ba tin gần nhất trên màn hình (tin quá dài có thể giảm số bong bóng để vừa khung). Bấm vào thông báo để mở chat, bấm dấu đóng để bỏ một tin. Khi mở khung khác, cụm tin chọn vị trí tránh vùng nhập/nút dừng chia sẻ.
- Tự ẩn Mo sẽ ẩn cả thông báo; tin nhận khi ẩn vẫn vào chat và chờ hiển thị khi gọi Mo lại. Bộ nhớ chat giữ 60 tin gần nhất; hàng đợi lúc ẩn tối đa 30 tin. Mo không tự ẩn vì app khác toàn màn hình; các màn hình bảo mật UAC/khóa máy hoặc game fullscreen độc quyền có thể ngăn Windows vẽ overlay.
- Chat báo trạng thái đang gửi/đã gửi/chưa xác nhận. Lỗi mạng không tự gửi lặp một thư có thể đã tới Telegram. Kiểm tra trước khi gửi lại.
- Ba lịch nhắc uống nước/nghỉ mắt/lời thương chạy riêng, chỉnh từng khoảng **1–1440 phút** trong **Thói quen**. Câu nhắc có vài biến thể, dùng tên người nhận, không cần mạng. Mo không nhắc dồn các lượt bị lỡ khi ẩn/ngủ; khi trùng mốc, giãn các lời nhắc cách nhau 35 giây.
- Tắt đường thư thì góc nhỏ trở lại tương tác pet offline, không gửi tin ra ngoài. Chỉ tin bạn chủ động gửi đi được chuyển qua bot; thông báo Windows không chuyển lên Telegram. Lưu chat trên máy vẫn tắt mặc định, bật riêng nếu muốn.

## Khi chưa nhận được thư

- **401**: kiểm tra token. **403**: bấm Start với bot, bỏ chặn bot. **400**: kiểm tra Chat ID cá nhân.
- **409**: bot đang có app khác đọc `getUpdates` hoặc còn webhook. Dùng bot mới dành riêng cho Mo, hoặc tự dừng app/gỡ webhook cũ. Mo không tự xóa webhook hoặc thay cấu hình dịch vụ khác.
- Bạn cần trả lời **trong chat với bot**, không nhắn vào tài khoản cá nhân của Mây. Bot API không đọc được tin do chính bot gửi ra để tự đưa về lại app.
- Telegram giữ update chưa đọc tối đa 24 giờ. Mo lưu mốc đọc riêng theo bot/Chat ID để nhận tiếp khi khởi động lại; lần thiết lập đầu bỏ qua thư cũ có từ trước khi bật kết nối.
- Không chạy bản cũ và mới cùng lúc. Chọn **Tạm biệt Mo** ở khay hệ thống trước khi mở bản mới.

Tài liệu chính thức: [tạo bot và giới hạn trao đổi tin](https://core.telegram.org/bots/faq), [getUpdates và sendMessage](https://core.telegram.org/bots/api).

Triển khai ảnh: [sendPhoto/editMessageMedia](https://core.telegram.org/bots/api#editmessagemedia), [QCamera](https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia/QCamera.html), [QVideoSink](https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia/QVideoSink.html).
