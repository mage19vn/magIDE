# Bầy Mo — bản pet độc lập

**Bản chính thức: 1.5.1.** Chạy [BayMo.exe](../../Bầy%20Mo%201.5.1/BayMo.exe), hoặc gửi [BayMo-v1.5.1-config-v3.zip](../../BayMo-v1.5.1-config-v3.zip); giải nén cả thư mục trước khi mở app. Thoát Mo cũ trước khi mở bản mới để tránh IPC đưa về tiến trình cũ. Không cần cài Python hay mở MagIDE. Giữ nguyên byte **config và lời gửi gắm V3** từ bản trước. Cài đặt đã lưu trên máy vẫn được dùng; muốn nạp lại mặc định thì vào Cài đặt → Đường thư → Nạp lại cấu hình ban đầu. Các phần phiên bản bên dưới là lịch sử thay đổi.

**1.5.1 — tự loại kết quả đã trúng:** cả quay số và chọn nhóm đều quay không lặp. Mục trúng được bỏ ngay khỏi vùng nhập, số trúng được bỏ khỏi bộ số còn lại. Vẫn giữ vòng quay vừa dừng, hiệu ứng và kết quả để xem/sao chép; vòng tiếp theo dùng bộ còn lại. Quay được cả mục cuối cùng, hết thì khóa nút quay và báo thêm nhóm/đổi khoảng số. Đóng/mở lại trong cùng phiên giữ danh sách còn lại và số đã loại; đổi chế độ không làm quên số trúng. Đổi khoảng số bắt đầu bộ số mới; dán lại danh sách bắt đầu nhóm mới. Hủy giữa lượt chưa loại gì. Khoảng tới ±1 tỷ vẫn không liệt kê toàn bộ số: ánh xạ thứ hạng qua các số đã loại, mỗi số còn lại cùng cơ hội. 17/17 kiểm tra: `build/baymo-wheel-tests-v151.log`; smoke nguồn/exe có xác nhận loại kết quả ở cả hai chế độ (`build/baymo-source-smoke-v151.json`, `build/baymo-release-smoke-v151.json`).

**1.5.0 — Vòng quay của Mo:** chuột phải vào pet → **Vòng quay của Mo**, hoặc mở từ menu khay, dấu ··· trong chat và khung trò chơi. [Quay số](wheel-numbers.png), [chọn trong nhóm](wheel-group.png), [kết quả và hiệu ứng](wheel-result.png). Khung native gọn, tông màu theo Mo, mascot theo skin, lời gọi theo tên người nhận. Nhập rồi quay ngay, không có bước Áp dụng hay hộp kết quả phụ.

- **Quay số:** nhập Từ số / Đến số, lấy cả hai đầu, hỗ trợ số âm, từ −1 tỷ đến +1 tỷ. Bốc đều bằng `SystemRandom.randrange`, không tạo danh sách mọi số.
- **Chọn trong nhóm:** dán từng dòng, dấu phẩy hoặc chấm phẩy. Bỏ dòng trống, gộp mục trùng chính xác; mỗi mục khác nhau cùng cơ hội. Tối đa 500 mục, 160 ký tự/mục; nhập sai báo ngay, không cắt mất lựa chọn.
- Quay tăng tốc rồi chậm dần trong 5,4 giây, kim nảy và tiếng nấc, mascot động, vòng sóng/tim/sao/hoa giấy cùng giai điệu kết quả. Âm thanh WAV tự tổng hợp, offline, có nút tắt nhớ qua lần mở sau. Không có thiết bị âm thanh vẫn quay được.
- Bấm nút Quay, bấm Mo ở tâm, hoặc Ctrl+Enter. Quay tiếp và sao chép ngay trong khung. Khóa đầu vào khi quay; kết quả lấy từ cùng bộ lựa chọn đã chốt. Đóng/ẩn/thoát dừng animation và âm thanh. Giảm chuyển động đổi sang chuyển ngắn 280 ms, bỏ tiếng nấc và hoa giấy.
- Giữ danh sách/khoảng số khi mở lại trong cùng phiên Mo, không ghi danh sách/kết quả vào profile hay gói phát hành. Hơn 24 mục/số thì chia vành thành 12 nhóm; diện tích mỗi nhóm tỷ lệ số lựa chọn thực tế, kết quả cụ thể hiện bên dưới. Cửa sổ hẹp chuyển bố cục dọc và cuộn khi cần.

Kiểm chứng: 14/14 kiểm tra vòng quay, gồm từng kết quả/kim dừng, interpolation Qt thật, dấu phân cách, mục trùng, khoảng cực lớn, âm thanh PCM, thao tác Qt, chuyển khung, đóng giữa lượt và giảm chuyển động. Bộ kiểm tra chung: 97/98 qua; lỗi còn lại là baseline lịch sử Gam/MagIDE đã lệch ở 10 tệp trước đợt sửa này (các tệp có thời gian sửa từ 23/11). Không sửa baseline hay các tệp đó để làm test qua. Bản phát hành đối chiếu thêm snapshot SHA-256 của 17 tệp gốc hiện tại; xem `build/baymo-original-before-v150.json` và `build/baymo-release-v150.json`. Log: `build/baymo-wheel-tests-v150.log`, `build/baymo-tests-v150.log`. Smoke nguồn/exe kiểm tra hai chế độ, góc quay thực, vị trí kim và tài nguyên âm thanh, không gửi Telegram/chụp nguồn thật.

**1.4.4:** [thiết lập một lần tại máy](sharing-first-open.png), chọn camera/màn hình và cho phép cả hai bằng một nút; có Để sau, không yêu cầu máy chưa có camera phải cấp camera. Nhớ lựa chọn qua lần mở sau trong file DPAPI riêng của người nhận, ràng buộc máy/tài khoản Windows, bot/Chat ID và ID nguồn. Không đưa quyền vào config/ZIP. Khởi động chỉ khôi phục quyền, không tự capture. Giữ thanh báo/Dừng, thu hồi tại máy, mỗi phiên 600 giây. Thoát dừng nguồn nhưng giữ lựa chọn; đổi bot/tắt quyền/nguồn lỗi thu hồi. Release kiểm tra không có profile, lịch sử hay file quyền trong gói.

98/98 kiểm tra đã qua; báo cáo `build/baymo-tests-v144.log`, source smoke `build/baymo-source-smoke-v144.json`. Bao gồm lỗi ghi khi thu hồi phải tắt nhận yêu cầu ở lần khởi động sau. Bản exe cần thoát Mo cũ trước khi mở để tránh IPC gọi lại bản đang chạy.

Exe 1.4.4 đã qua smoke và native Windows: topmost, một phiên, IPC mở chat, hotkey ẩn/hiện và thoát sạch (`build/baymo-release-smoke-v144.json`, `build/baymo-native-release-v144.json`). ZIP 272 tệp đã kiểm tra CRC; config/gift V3 nguyên byte, 41 mặc định đúng, 17 tệp Gam/MagIDE gốc giữ nguyên. Báo cáo đóng gói `build/baymo-release.json`.

Kiểm thử lưu/đọc lại, từ chối/thu hồi, sai tài khoản/máy, nguồn mất/khác và restart dùng lớp bảo vệ giả lập có phân tách tài khoản; không chụp desktop/camera hay gửi Telegram thật. DPAPI thật không khả dụng trong môi trường sandbox (Windows error 2), nên chưa xác minh mã hóa bằng hồ sơ Windows thông thường; app báo lỗi và không cấp quyền nếu Windows từ chối bảo vệ file.

**1.4.3:** bỏ khung xem trước lớn, thay bằng [thanh chia sẻ 302×44](sharing-active.png), kéo được, không lấy focus; chat/cài đặt hoạt động song song. Có [cấp trước từng nguồn tại máy](sharing-pregrant.png), ràng buộc đúng bot/Chat ID và nguồn đã chọn trong phiên Mo; chưa cấp thì hỏi bình thường. Cấp trước chưa chụp ảnh hay mở camera. Quyền chỉ ở RAM, không nhận từ config/Telegram, không được xuất vào gói và không tồn tại sau thoát/đổi bot. Dừng/ẩn/đóng thanh, tắt yêu cầu, ẩn Mo hoặc lỗi nguồn là thu hồi; menu khay còn tắt yêu cầu mới. `/stop`/hết 10 phút dừng phiên nhưng giữ quyền trước nếu còn hợp lệ; cần lệnh mới để mở tiếp, không tự gia hạn.

89/89 kiểm tra đã qua: mở theo quyền cấp trước không cần hộp hỏi mới, không tự cấp camera khi chỉ cấp màn hình, giữ nguyên ID nguồn, từ chối quyền khác bot/Chat ID, không lưu quyền vào prefs, dừng cục bộ thu hồi, remote `/stop` chỉ dừng phiên, hết 10 phút không tự mở lại, không thể cấp quyền qua tham số lệnh. Cả test và ảnh minh họa dùng nguồn tổng hợp, không đọc desktop/camera thật. Báo cáo mới: `build/baymo-tests-v143.log`, `build/baymo-release-smoke-v143.json`, `build/baymo-native-release-v143.json`.

Bản exe 1.4.3 đã qua smoke và kiểm tra Windows thật (IPC/single-instance/topmost/thoát sạch). Hotkey đang bị phiên người dùng giữ nên không chiếm lại. ZIP CRC 272 tệp đã qua; config/gift V3 giữ nguyên byte, không kèm lịch sử, phiên chụp hay quyền cấp trước. Native screenshot thanh gọn ở [sharing-active.png](sharing-active.png), hộp cấp quyền ở [sharing-pregrant.png](sharing-pregrant.png).

**1.4.2:** tự gửi một tin Telegram khi mở Mo, kèm giờ mở. `notify_on_open=true` mặc định, tắt được trong Đường thư. Chờ relay sẵn sàng, tối đa một lần đưa thông báo vào hàng đợi cho mỗi tiến trình; bấm lần hai qua IPC, reconnect hoặc thay cài đặt không gửi trùng. Hàng đợi đầy thì thử lại khi có chỗ; gửi đã được nhận vào hàng đợi mà lỗi/không xác nhận thì không tự gửi lặp. Không thêm thông tin máy/IP, không gửi báo trong test. Camera/màn hình dùng chung hằng số `SHARING_SESSION_SECONDS=600`, nút đồng ý và /guide ghi rõ 10 phút; đếm ngược phút:giây. Giữ nguyên đồng ý tại máy mỗi phiên, chỉ báo/nút dừng, hết giờ dừng và không tự gia hạn.

80/80 kiểm tra qua, gồm thông báo mở app, tắt thông báo/test mode không gửi, phục hồi mạng, thời hạn camera và màn hình tại giây 599/600. Nguồn test không gửi Telegram thật hay chụp nguồn thật. Báo cáo bản mới: `build/baymo-tests-v142.log`, `build/baymo-release-smoke-v142.json`, `build/baymo-native-release-v142.json`.

Bản exe 1.4.2 đã qua smoke (600 giây, cảnh báo mở app bị chặn trong test) và native single-instance/IPC/topmost/thoát sạch. Hotkey đang được phiên người dùng giữ nên bản kiểm tra báo không khả dụng. ZIP CRC 272 tệp thành công; config V3 và gift V3 nguyên byte, 41 mặc định kiểm tra trên hồ sơ trắng. Không có lịch sử hay phiên chia sẻ trong gói; các tệp Gam/MagIDE gốc giữ nguyên.

**1.4.1:** tùy chọn **Pet đứng yên** ở Cài đặt → Thói quen, menu chuột phải và menu khay; UI đồng bộ và lưu bằng cờ `wander` cũ (`false` là đứng yên), không thêm khóa chồng chéo. Tin nhắn và animation không bật đi lại. Nếu đang rơi/leo thì về đất trước; nếu đang quay đầu thì hoàn tất quay để không kẹt ở tư thế mỏng. Bỏ chọn hoặc `/walk` để đi tiếp; `/idle` bật đứng yên.

Kiểm tra 1.4.1: 75/75 đã qua; smoke trên exe xác nhận tùy chọn đứng yên, đồng bộ cài đặt/menu, animation và tin mới. Kiểm tra Windows thật qua single-instance, IPC, hotkey, topmost và thoát sạch. ZIP kiểm tra CRC 272 tệp; config/gift V3 giống nguyên byte, không chứa chat/session. Báo cáo: `build/baymo-tests-v141.log`, `build/baymo-release-smoke-v141.json`, `build/baymo-native-release-v141.json`.

**1.4:** [xem animation offline](movement-v4.html), [bảy tư thế](movement-v4-poses.png). Máy trạng thái độc lập: đi dưới đáy → cụng cạnh → leo 1/2–2/3 chiều cao vùng làm việc → trượt → rơi có gia tốc → nén/nảy tiếp đất → quay đầu. Va chạm, dấu bám/trượt, vệt rơi, bụi và chuyển hướng áp dụng cho cả năm skin. Không lên trần; giới hạn chiều cao theo không gian còn lại nếu màn hình quá nhỏ. Kéo/đổi màn hình thì về đất an toàn; giữ chuột chỉ dừng đi/leo, không treo lơ lửng khi đã rơi. Chọn trò hoặc dừng đi lúc đang leo sẽ thả về đất. Hành động ngẫu nhiên chỉ xảy ra dưới đáy. Giảm chuyển động để Mo ở đáy, không lặp leo/rơi. Hàm tọa độ chu vi cũ chỉ giữ để đọc vị trí lưu trước đây.

**1.3:** [chat Messenger gọn](chat.png), [cụm bong bóng tin](message-stack.png), `/guide` hướng dẫn ở Telegram. UI mới ở `apps/bay_mo/chat_ui.py`, không dùng QTextBrowser/HTML để vẽ tin. Tin là QLabel plain text chọn/copy được, nội dung trái/phải bo tròn, trạng thái gửi nhỏ và lỗi đầy đủ trong tooltip. Font chat mặc định Segoe UI, đổi riêng bằng `chat_font`. Không có gift banner, danh sách nút, hướng dẫn hay footer trong chat. Animation mở/thu chat, trượt/mờ tin, cuộn tới tin mới; giảm chuyển động bỏ hiệu ứng. Tin mới hiện ngay kể cả khi chat/cài đặt mở, tối đa ba tin nổi, có hạn riêng và nút đóng; lúc không có tin thì dừng timer. Vị trí thông báo tránh vùng thao tác quan trọng. UI/theme cũ của cài đặt và các quyền chia sẻ được giữ nguyên.

**1.1:** không dùng Groq/AI. Thêm đường thư hai chiều qua bot Telegram, ba lịch nhắc độc lập (uống nước/nghỉ mắt/lời thương), cấu hình `config.json`/`.env`, và mỗi lần chỉ mở một khung. Xem [cách nối bot, đặt Chat ID và cấu hình](TELEGRAM.md), [ảnh cài đường thư](telegram-settings.png). Chưa gửi tin thật vì không có token/Chat ID của người dùng; các luồng gửi/nhận được kiểm chứng bằng phản hồi mạng giả lập.

**1.2:** pet luôn topmost, không tự ẩn theo fullscreen, migration cả cấu hình cũ. [Bong bóng tô nổi nội dung](letter-highlight.png); lệnh trò chơi whitelist chỉ từ tài khoản đã chọn, bỏ lệnh cũ quá 30 giây, có đăng ký menu lệnh riêng cho chat. [Chia sẻ](sharing-settings.png) dùng yêu cầu từ Telegram, [đồng ý tại máy từng phiên](sharing-consent.png), [khung chỉ báo và nút dừng](sharing-active.png). Chỉ ảnh JPEG cập nhật 5 giây/ảnh, tối đa 2 phút, sửa cùng một tin Telegram, không thu âm/ghi ảnh ra đĩa. Tắt/đóng/thu nhỏ chỉ báo, đổi bot hoặc `/stop` là dừng; không tự cấp quyền bằng config/khởi động lại. Ảnh demo chỉ dùng nguồn tổng hợp, chưa mở camera hay chụp desktop thật.

Source ở `apps/bay_mo/`, chạy bằng `run_bay_mo.py`; bản bàn giao đặt trong thư mục **Bầy Mo** ở gốc workspace và file ZIP đi kèm. Không sửa hoặc import Gam/MagIDE; [baseline SHA-256](original-baseline.json) dùng kiểm tra mã/asset/exe gốc còn nguyên.

## Có gì

- 24 hoạt động, frame và hiệu ứng khác nhau; mây bay độc lập. Bộ Dâu sữa/Mây tím có 32 pose mới, cộng 36 frame được sao chép riêng từ ba kiểu Gam.
- Đi dưới đáy, chạm cả hai cạnh bên, leo một phần rồi rơi về đáy; phục hồi khi kéo/đổi screen/DPI, tránh taskbar theo config.
- Chat viết tay: tương tác pet offline, hoặc nối Telegram để đưa thư giữa Mây và người thương. Trạng thái gửi rõ ràng, nhận thư hiện bong bóng/khung chat; không dùng AI. Có 24 trò bấm chọn, năm bảng màu, năm ngoại hình, lời gửi gắm cá nhân hóa.
- Tray, Ctrl+Alt+M, tùy chọn khởi động cùng Windows, nhắc nghỉ nhẹ, luôn nổi và không tự ẩn khi app khác toàn màn hình; tự ẩn Mo thì dừng render. UAC/khóa máy/game fullscreen độc quyền vẫn có thể ngăn Windows vẽ overlay.
- Đọc thông báo Windows mới, opt-in, read-only SQLite, worker ngoài GUI, queue có giới hạn, không đọc lại history lúc bật, có bỏ qua app/ẩn nội dung. Không sử dụng API đọc thông báo cần package identity: [tài liệu Microsoft](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/notification-listener) yêu cầu capability và quyền người dùng; bản portable này dùng bộ đọc tương thích riêng, không tự coi là native listener được Windows cấp quyền. Schema tham khảo từ [mã parser notification store](https://docs.rs/sootmark-notifications/latest/src/notifications/lib.rs.html); có introspection/giới hạn payload/thoát an toàn khi store không tương thích.

## Thiết kế

Ảnh UI thật: [góc nhỏ](chat.png), [cài đặt](settings.png), [24 hoạt động](activities.png), [bong bóng](notification.png). Hai sprite mới được tạo bằng built-in imagegen; [prompt và asset](PROMPTS.md). Các rãnh atlas được tìm khi nạp để không cắt nhầm phần chân của frame bên trên; không chỉnh asset Gam gốc.

Font dùng các font có sẵn ở Windows (Segoe Print, Comic Sans MS, Segoe UI); nếu máy có Nunito thì có thêm lựa chọn. Không đóng gói font thương mại. UI không có browser hoặc WebEngine.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe scripts/test_bay_mo.py
.\.venv\Scripts\python.exe run_bay_mo.py --smoke-test --smoke-report build/baymo-source-smoke.json
.\.venv\Scripts\python.exe scripts/build_bay_mo.py --defaults "Bầy Mo 1.4.4/config.json"
```

72 kiểm tra hành vi: chuỗi đi/cụng cạnh/leo/trượt/rơi/tiếp đất/quay đầu, tọa độ âm, kéo/khôi phục, pause/reduced motion, 24 render khác nhau trên mỗi skin, fonts/chat/markup, cài đặt/hide/restore, dữ liệu riêng; SQLite fixture cho toast mới, UTF-16/namespace, database lock/missing/readonly, own-app/expiry filter và signal về GUI thread. Thêm Telegram hai chiều, allowlist tài khoản cá nhân, offset/khởi động lại/chống trùng, bỏ phản hồi cũ sau đổi kết nối, lỗi mạng không gửi lại tự động, không xóa webhook, lọc lệnh/nhóm/bot khác, cấu hình/độ ưu tiên .env, lịch nhắc đơn điệu và mở chat theo thư mới nhất. Kiểm tra lệnh/nhãn giao thư không lẫn với ack, highlight, topmost, multipart ảnh, consent chưa chụp, một ảnh/5 giây, hết hạn, đóng/thu hồi quyền/đổi bot/dừng camera tổng hợp. Bản 1.3 thêm xếp tin tức thì, tin cũ đẩy lên, nhận khi đang mở chat/cài đặt, tuổi thọ riêng từng toast, click mở chat, nhập nhiều dòng, /guide khi tắt hành động, đổi reduced motion/ẩn/hiện và nhận dồn 80 tin vẫn giới hạn 60 hàng/3 toast. Baseline mã/asset/exe gốc không thay đổi.

Store Windows thật trên máy phát triển đã mở được ở chế độ readonly để đặt baseline (không in nội dung, không phát lại thông báo cũ). Việc nhận toast mới được kiểm chứng qua fixture SQLite, không giả nhận notification cá nhân. Chưa xác nhận mọi Windows build/máy khác; phần trạng thái sẽ báo nếu không tương thích.

Bản bàn giao không chứa API key, dữ liệu chat hay database thông báo. `gift.json` là mẫu quà tặng không có dữ liệu riêng; cài đặt và chat opt-in lưu ở profile Windows của người nhận.

## Kết quả bản bàn giao

- 72/72 kiểm tra đã qua cho 1.4. Smoke nguồn và exe 1.4 qua đủ bảy pha, cả cạnh trái/phải, không đi trần, độ cao leo đúng khoảng 1/2–2/3; xử lý thả rơi/hover/tạm dừng/chọn trò/đổi màn hình. Bảy pha được render khác nhau trên cả năm skin. Kiểm tra hồ sơ trắng dùng nhánh nạp gift của exe: 40 mặc định khớp, config V3 và gift V3 giống nguyên byte; không gọi Telegram hay mở camera. Native UI: [chat.png](chat.png), [message-stack.png](message-stack.png); preview chuyển động hoàn toàn tổng hợp.
- Kiểm tra tiến trình Windows thật trên thư mục có dấu: `WS_EX_TOPMOST`, chạy nền, lần bấm mở thứ hai đưa về phiên đang chạy, Ctrl+Alt+M ẩn/hiện và thoát sạch đều qua.
- ZIP 1.4 kiểm tra CRC 272 tệp thành công (khoảng 61,1 MiB). 17 tệp gốc trong baseline, gồm mã/asset Gam và exe MagIDE, giữ nguyên SHA-256. Gói này có cấu hình Telegram trong config V3 theo yêu cầu người dùng, không có lịch sử chat/database/mốc đọc hay phiên camera đang mở.
- Báo cáo máy: `build/baymo-tests-v14.log`, `build/baymo-release.json`, `build/baymo-release-smoke-v14.json`, `build/baymo-native-release-v14.json`, `build/baymo-v14-defaults-check.json`; lệnh kiểm tra tiến trình: `python scripts/bay_mo/check_native.py --exe "Bầy Mo 1.4/BayMo.exe" --report build/baymo-native-release-v14.json`.
