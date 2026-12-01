# Mở bài và tự nộp online trên UniEdu

MagIDE hỗ trợ bài [DZERO27](https://oj.uniedu.vn/problem/dzero27) trong cửa sổ web riêng,
cùng ứng dụng với editor. Mở bằng **Bài toán → Mở DZERO27 trên UniEdu…**,
icon quả địa cầu ở góc editor, hoặc **Mở online** trong khung đề DZERO27 offline.
Không cần mở gói test offline hoặc kết nối Rust core để đọc trang và copy code.

## Cách sử dụng

1. Viết C++/Python trong tab code. Không cần lưu tệp trước.
2. Mở cửa sổ UniEdu, chọn đúng tab trong danh sách **Nguồn** ở phía dưới.
3. Nhấn **Sao chép mã**: lấy toàn bộ code, kể cả phần chưa lưu; vùng bôi đen không ảnh hưởng.
4. Trên website, bấm Nộp bài và đăng nhập nếu được yêu cầu. Dán code, chọn ngôn ngữ tương ứng
   với code trong IDE, rồi tự bấm nút Nộp của website.
5. Đọc kết quả trên chính trang UniEdu. MagIDE chỉ hiển thị trạng thái tải trang;
   kết quả này không ghi vào bảng Nộp offline.

Nút **Trang nộp** của MagIDE chỉ bật khi đọc được liên kết nộp cùng UniEdu/DZERO27 từ trang đề.
Ứng dụng không đoán endpoint. Nếu nút chưa bật, thao tác Nộp bài trên website như trình duyệt bình thường.
Tên ngôn ngữ ở dòng Nguồn là của editor; người dùng vẫn chọn ngôn ngữ trên form UniEdu.

Trang online ghi I/O `DZERO27.INP` / `DZERO27.OUT`. Bản offline có thể nhận cả stdio/tệp,
nhưng điều đó không xác nhận UniEdu cũng nhận cả hai. App giữ nguyên code khi sao chép.

## Mã nguồn và cửa sổ

- Đổi tab IDE không tự đổi tab Nguồn đã chọn. Đóng tab Nguồn thì chọn lại trước khi copy.
- Sửa code sau lần copy sẽ hiện **Mã đã đổi**; bấm Sao chép mã lần nữa để cập nhật.
- Bản soạn Markdown/lời giải giáo viên không có trong danh sách Nguồn.
- Nút **−** hoặc đóng cửa sổ thu về icon Online và giữ trang/form; mở lặp lại dùng cùng cửa sổ.
- Nút mở rộng hoặc **F11** phóng to; **Esc** khôi phục kích thước, Esc lần nữa thu cửa sổ.
- Ctrl+C/Ctrl+V trong ô code website giữ hành vi của trình duyệt.
- Có quay lại/đi tiếp, dừng tải, địa chỉ chỉ đọc nhưng sao chép được, zoom ở menu cài đặt.

## Phiên đăng nhập

Mặc định phiên chỉ tồn tại trong lần chạy ứng dụng. Bật ô **Ghi nhớ đăng nhập** ngay phía trên
trang web để lưu cookie, localStorage và cache tải trang trong app data. Lựa chọn được ghi nhớ;
đóng/mở lại app vẫn dùng phiên đã lưu nếu website chưa hết hạn hoặc thu hồi phiên. Dữ liệu này
riêng với Blockly, code, bản nháp và gói đề; MagIDE không lưu mật khẩu trong cấu hình riêng.

Có thể bật sau khi đã đăng nhập: app chuyển cookie và bộ nhớ website sang profile lưu trên máy,
rồi tải lại trang bằng GET, không gửi lại form. Khi tắt, phiên hiện tại tiếp tục trong bộ nhớ;
dữ liệu phiên đã lưu được xóa để lần mở app sau không tự đăng nhập. Các thao tác chuyển chế độ
vẫn giữ code trong editor và nguồn đã chọn.

Menu cài đặt có **Xóa đăng nhập và cache trên máy này** để xóa cookie/cache/localStorage và mở lại bài.
Code trong editor được giữ nguyên. Nếu profile đang được cửa sổ MagIDE khác sử dụng,
app báo rõ và dùng phiên tạm, không xóa dữ liệu của cửa sổ đó.
Đăng nhập trong webview không tự đăng nhập cho trình duyệt hệ thống hoặc ngược lại.

## Khi không tải được trang

Sau lỗi kết nối/HTTP/chứng chỉ, vùng trang báo lỗi và có **Mở lại trang bài** hoặc
**Trình duyệt ngoài**. Nút tải lại và F5/Ctrl+R tạo yêu cầu GET, không gửi lại form POST.
Lịch sử được làm sạch sau form để tránh quay lại một bài nộp bằng POST. Không có tự nộp lại/polling verdict.
Quá 30 giây chưa tải xong sẽ dừng và cho thử lại; editor/copy vẫn hoạt động.

Nếu website cần đăng nhập qua dịch vụ ngoài hoặc không tương thích webview, dùng
**Trình duyệt ngoài**. Khi trình duyệt không mở được, sao chép địa chỉ trên thanh điều hướng để mở thủ công.
Website không có bridge sửa editor/Blockly hoặc quyền đọc clipboard tự động của ứng dụng.

## Kiểm chứng và giới hạn hiện tại

Đã kiểm thử webview thực với HTTP server cục bộ: chuyển hướng đăng nhập, cookie, form nộp,
trang kết quả mô phỏng, bàn phím copy/paste, popup, lưu/xóa phiên, lỗi và không gửi lại POST.
M4.5 kiểm tra thêm bật lưu sau đăng nhập, tắt lưu nhưng giữ phiên hiện tại, khóa profile và
đăng nhập còn nguyên sau khi thoát/chạy lại bằng các tiến trình app riêng biệt.

![Cửa sổ ứng dụng với website mẫu cục bộ, không phải website UniEdu thật](screenshots/m41-online-fixture.png)

Môi trường triển khai chặn kết nối tới UniEdu bằng `net::ERR_NETWORK_ACCESS_DENIED`.
Chưa xác nhận đăng nhập/nộp thực tế, CAPTCHA/SSO hoặc danh sách ngôn ngữ trên UniEdu.
Chức năng mở URL bài thật đã có; lần tải trên máy có mạng sẽ dùng website gốc và đọc liên kết nộp từ trang đó.

Chạy kiểm thử bằng `dev.cmd online-test`. Kết quả và các kiểm tra hồi quy nằm trong
[báo cáo M4.1](reports/M4.1.md) và [M4.5](reports/M4.5.md).
