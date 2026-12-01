# M4.1 — mở đề và trang nộp online trên UniEdu

Ngày lập: 22/11/2026. **Đã triển khai chức năng; UAT website UniEdu thật chưa xác nhận do chặn mạng.**
Xem [hướng dẫn](../online.md) và [báo cáo kiểm chứng](../reports/M4.1.md).
Nội dung dưới giữ thiết kế để đối chiếu với kết quả thực tế.

## Hướng thiết kế

Thêm cửa sổ **Nộp online · UniEdu** ngay trong MagIDE, mở đầu với bài
[DZERO27](https://oj.uniedu.vn/problem/dzero27). Người dùng đọc đề, sao chép code,
đăng nhập nếu website yêu cầu, dán code, chọn ngôn ngữ và tự bấm Nộp trên website.
Kết quả hiển thị bằng chính trang UniEdu. Luồng này phù hợp `spec.md` và mục 7.2 của `MagIDE.spec`.

Tái dùng QtWebEngine đã đóng gói từ M3.6 nhưng tạo web host/profile riêng cho online.
Cửa sổ nổi và thu về icon như các panel hiện tại; mở rộng được để thao tác form thuận tiện,
giữ editor làm việc phía sau. Có nút mở trình duyệt ngoài nếu website không chạy tốt trong webview.

## Phạm vi

- **Trong bản đầu:** một bài DZERO27, trang đề/trang nộp thật, điều hướng cơ bản, copy code chưa lưu,
  ngữ cảnh tab nguồn rõ ràng, phiên website tùy chọn ghi nhớ, lỗi kết nối và fallback trình duyệt ngoài.
- **Để mốc sau:** điền form tự động, tự chọn language ID, POST/API nộp bài, lưu mật khẩu trong app,
  kéo verdict vào bảng offline, polling bài nộp, hỗ trợ nhiều OJ hoặc thi contest.

## Điều đã kiểm tra và điều còn cần xác minh

- Repo hiện có CodeEditor C++17/Python, action Nộp offline, panel nổi và WebEngine cho Blockly.
  Action mở trang/copy online cần hoạt động độc lập với Rust core và gói test offline.
- Nội dung bài được đọc qua chỉ mục tìm kiếm ngày 22/11/2026; mở trực tiếp bằng web tool trả cache miss.
  Trang ghi thời gian 1 giây, bộ nhớ 256M, tên tệp `DZERO27.INP` / `DZERO27.OUT`.
  [Nguồn bài DZERO27](https://oj.uniedu.vn/problem/dzero27).
- Chưa quan sát form nộp sau đăng nhập, href của nút Nộp, danh sách ngôn ngữ, SSO/CAPTCHA
  hoặc DOM của trình soạn code. Không kết luận website dùng nền tảng/API cụ thể từ hình dạng URL.
- **Chốt tại bước 1:** link nộp thật và chuỗi chuyển hướng bằng trình duyệt có mạng. Nếu chưa xác minh được,
  vẫn mở URL bài đã biết để người dùng bấm Nộp trên website; nhãn trong app phải là **Mở bài trên UniEdu**,
  không hiển thị một nút trực tiếp tới endpoint do ứng dụng đoán.

## Bố cục và luồng sử dụng

Lối vào: **Bài toán → Mở DZERO27 trên UniEdu…**. Khi đang đọc gói mẫu DZERO27,
khung Đề bài có thêm **Mở online**; nút **Nộp offline** và phím tắt hiện tại giữ nguyên.
Mở lặp lại đưa cửa sổ online hiện có lên trước, không tạo thêm webview.

```text
┌ Nộp online · UniEdu · DZERO27                     [−] [Mở rộng] ┐
│ ←  →  ↻   oj.uniedu.vn / …                   [Trình duyệt ngoài]│
│ [Đề DZERO27] [Trang nộp*]                                     │
│                                                              │
│                    TRANG UNIEDU THẬT                         │
│            Đề / đăng nhập / form nộp / kết quả                │
│                                                              │
├──────────────────────────────────────────────────────────────┤
│ Nguồn: [main.cpp ▾] · C++17                  [Sao chép mã]     │
│ Dán vào form, chọn ngôn ngữ và bấm Nộp trên website.           │
└──────────────────────────────────────────────────────────────┘
* Chỉ bật đường dẫn Trang nộp trực tiếp sau khi đã xác minh href.
```

1. Mở cửa sổ ở trang đề. Nút Trang nộp dùng link đã xác minh; nếu website yêu cầu đăng nhập,
   người dùng đăng nhập trực tiếp trên trang đó và tiếp tục tại bài DZERO27.
2. Dòng Nguồn mặc định chọn tab code đang làm việc lúc mở. Danh sách chỉ có CodeEditor;
   không lấy Markdown, lời giải giáo viên hay test làm mã nộp. Đóng tab nguồn thì yêu cầu chọn lại.
3. **Sao chép mã** lấy toàn bộ buffer hiện tại, kể cả chưa Ctrl+S, không chỉ vùng bôi đen.
   Copy nguyên nội dung, không tự thêm freopen, đổi I/O hoặc sửa code. Không cần compile trước.
4. Thông báo ngắn **Đã sao chép main.cpp**. Nếu sửa nguồn sau đó, hiện **Mã đã đổi · Sao chép lại**.
   Việc đổi tab IDE không âm thầm thay tab nguồn đã chọn trong cửa sổ online.
5. Người dùng dán, chọn ngôn ngữ phù hợp trên website và tự bấm Nộp. Ngôn ngữ ở dòng Nguồn
   là ngôn ngữ trong IDE, không tuyên bố website đã chọn hoặc hỗ trợ đúng phiên bản đó.
6. Xem kết quả ngay trên website. Trạng thái native chỉ báo tải trang/kết nối,
   không biến “tải xong” thành “đã đăng nhập”, “đã nộp” hay “AC”.

Kích thước ban đầu khoảng 1080×780, giới hạn theo màn hình; webview nhận phần diện tích còn lại.
Thanh điều hướng/nút sao chép luôn thấy, nhãn dài rút gọn và có tooltip. Màn hình nhỏ mở rộng cửa sổ;
thu nhỏ giữ nguyên trang/form đang nhập. Ctrl+C/Ctrl+V khi focus trong website giữ hành vi của website.

I/O: trang đề online là căn cứ khi nộp UniEdu. Bản offline DZERO27 hiện nhận cả stdio/tệp;
không suy ra hệ thống online cũng chấp nhận hai cách đó. Hiện ghi chú tên tệp theo đề, không tự đổi nguồn.

## Trạng thái cần thiết kế

| Trạng thái | Hành vi |
| --- | --- |
| Chưa chọn tab nguồn / nguồn rỗng | Vẫn mở và đọc website; nút copy tắt, có hướng dẫn chọn/nhập code |
| Code chưa lưu | Copy đúng buffer, không buộc Save và không thay đường dẫn tệp |
| Đang tải | Thanh tiến độ mảnh, cho Dừng tải; editor vẫn hoạt động |
| Mất mạng / lỗi HTTP / chứng chỉ | Báo lỗi trong vùng web, có Thử lại và Trình duyệt ngoài; không bỏ qua lỗi TLS |
| Website yêu cầu đăng nhập | Giữ form website nguyên bản; không yêu cầu người dùng nhập mật khẩu ở UI MagIDE |
| Gửi form rồi mất kết nối | Không tự tải lại POST hoặc tự gửi lại; người dùng kiểm tra bài nộp trên website |
| Phiên hết hạn | Người dùng xử lý trang đăng nhập; code vẫn trong editor và có thể copy lại |
| Website đổi form/đường dẫn | Mở URL bài gốc; không phụ thuộc selector của ô code để bản đầu hoạt động |
| Core chưa build / đang chạy offline | Mở trang và copy vẫn dùng được; không gắn các action này vào trạng thái judge/core |

## Tích hợp kỹ thuật

Đề xuất các module mới:

- `apps/desktop/online/catalog.py`: entry UniEdu/DZERO27, URL đề đã biết, URL nộp đã xác minh
  hoặc null, origin hợp lệ và ghi chú I/O. Bản đầu là danh mục local; chưa đổi schema gói đề.
- `apps/desktop/online/web_host.py`: QWebEngineView/Page/Profile riêng, lazy-load, navigation,
  tải trang, lỗi, popup và mở trình duyệt ngoài. Không gắn QWebChannel hay bridge editor vào remote page.
- `apps/desktop/online/window.py`: cửa sổ/panel, toolbar, chọn nguồn, copy, trạng thái nguồn đã đổi,
  thu nhỏ/mở rộng và gọi fallback.
- `main_window.py`, `problem_ui.py`, `icons.py`: action, liên kết từ đề mẫu và icon online;
  tích hợp popup theo quy ước hiện tại, tách kiểm tra enabled khỏi `can_submit` offline.
- `scripts/test_online.py`, fixture HTML local, tài liệu và smoke portable.

Không tái dùng nguyên `BlocklyHost`: interceptor `LocalOnly` của nó chặn mạng và bridge có quyền sửa workspace.
Website dùng profile riêng, điều hướng chính chỉ vào UniEdu đã xác minh; liên kết ngoài chuyển sang trình duyệt hệ thống
khi người dùng bấm. Tài nguyên HTTPS phụ trợ cần được khảo sát để tránh chặn CSS/font của trang.
Chặn điều hướng file/local; trang web không đọc code/tệp/cookie của Blockly qua API native.

Mặc định phiên online chỉ giữ trong lần chạy. Có lựa chọn **Ghi nhớ phiên UniEdu trên máy này**,
áp dụng từ lần mở tiếp theo, và **Xóa phiên website trên máy này**. Dữ liệu phiên lưu ở thư mục app data,
tách recovery/code/problem exports. App không lưu mật khẩu riêng và không chuyển cookie sang browser ngoài.
Qt hỗ trợ profile off-the-record và profile có tên với persistent storage;
profile có lưu cần đóng đúng vòng đời để flush dữ liệu.
[Qt QWebEngineProfile](https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineCore/QWebEngineProfile.html).

Không đọc clipboard tự động từ remote page; copy code là thao tác nút native, dán do người dùng chủ động.
[Qt WebEngine settings](https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineCore/QWebEngineSettings.html).

## Các bước triển khai

- [ ] **Khảo sát UniEdu:** mở bài bằng trình duyệt thật; xác minh href nộp, chuyển hướng đăng nhập,
  ngôn ngữ và hiển thị I/O. Ghi rõ kết quả đã kiểm tra/chưa kiểm tra; không nộp thử tự động.
- [x] **Chốt bản ghi DZERO27:** thêm catalog local, chuẩn hóa HTTPS/origin và route đã xác minh;
  xác định fallback dùng URL bài khi không có route nộp.
- [x] **Dựng web host độc lập:** tạo profile/page riêng, điều hướng/lỗi/tải lại/popup/fallback;
  giữ core, Markdown offline và Blockly hoạt động độc lập.
- [x] **Dựng cửa sổ online:** webview rộng, thanh điều hướng gọn, thu nhỏ/mở rộng, dòng nguồn và trạng thái.
- [x] **Nối copy snapshot:** chọn CodeEditor, lấy toàn buffer, xử lý chưa lưu/đổi/đóng tab,
  bảo toàn nội dung clipboard và thông báo chính xác đã copy gì.
- [x] **Nối lối vào IDE:** menu Bài toán, nút Mở online của DZERO27, lưu geometry/zoom và chế độ phiên;
  không tự tải trang lúc khởi động app hoặc khi chỉ mở gói JSON.
- [x] **Kiểm thử bằng fixture:** URL/redirect, copy đủ Unicode/dòng trống, native states, offline, clipboard,
  profile tách biệt và vòng đời nhiều lần mở/đóng; hồi quy M2/M3/Blockly.
- [ ] **Kiểm tra website thật và portable:** người dùng đăng nhập/dán/chọn ngôn ngữ/tự nộp một bài;
  đối chiếu kết quả trên website, ghi bằng chứng và giới hạn còn lại trong báo cáo M4.1.

## Nghiệm thu

1. Từ tab C++ hoặc Python chưa lưu, mở đúng DZERO27 và copy toàn bộ source đúng nội dung.
2. Không có tab code vẫn đọc đề được; không thể copy nhầm Markdown hay solution giáo viên.
3. Thay/đóng tab nguồn và sửa code sau copy có trạng thái rõ, không thay clipboard ngầm.
4. Trang đề, form nộp và đăng nhập hiển thị thao tác được; chưa xác minh route thì fallback về bài gốc.
5. Người dùng tự dán/nộp và xem kết quả UniEdu; app không phát sinh POST nộp hoặc diễn giải verdict.
6. Thử mất mạng/đóng popup/lỗi TLS, reload sau POST không dẫn đến tự gửi lại; code editor còn nguyên.
7. Chạy offline, autosave/recovery, NoCode/Blockly tiếp tục qua các kiểm tra liên quan;
   website không có bridge/tài khoản dùng chung với Blockly.
8. Mở lặp lại tái dùng một cửa sổ; đóng/mở không tích lũy renderer. Kiểm portable với WebEngine có sẵn,
   xác minh profile/session được lưu hoặc xóa đúng lựa chọn, ghi rõ thử trên máy phát triển hay Windows sạch.

Điểm còn mở để khảo sát, không chặn việc chốt bố cục: URL nộp chính xác, loại login/SSO,
phiên bản ngôn ngữ UniEdu hỗ trợ và khả năng hoạt động của website trong QtWebEngine đang đóng gói.
