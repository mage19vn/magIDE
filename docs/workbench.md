# MagIDE — giao diện workbench

Khi mở ứng dụng, logo hiện khoảng **5 giây** và phóng lớn dần, trong khi editor/tài liệu/core được khởi tạo. Nếu core thiếu/lỗi, app vẫn mở editor sau thời gian hiển thị logo; kết nối quá lâu có fallback 6.5 giây.

![Logo phóng lớn dần](screenshots/m43-splash-end.png)

- **Hồ sơ mới mặc định dùng Tự do:** một vùng code, hai trang **Code / Đề bài**. Mở nhiều tài liệu rồi kéo tab tới cạnh trái/phải/trên/dưới để chia vùng; thả giữa để gộp. Nhóm trống tự thu lại. Có thể dùng menu chuột phải trong nhóm thay cho kéo tab. Terminal ẩn ban đầu, mở bằng **Ctrl+`**. Hồ sơ đã có thiết lập giữ lựa chọn cũ.
- **Sublime:** chọn **Cài đặt → Bố cục → Ghim → Sublime** để có code bên trái, Input trên phải và Output dưới phải theo ảnh mẫu. Các file `.inp`/`.out` được mở vào vùng tương ứng, mỗi vùng có nhiều tab. Tab chạy thử dùng stdin/stdout riêng, không ghi đè các file đang mở. Chọn tab mã nguồn để chạy/debug/nộp bài. Màu và font vẫn theo config; xem [cấu hình chia vùng](ui-config.md#bố-cục-sublime--tự-do).
- **Bố cục nổi vẫn có sẵn:** Đề bài, Input, Output, Nhật ký và Debug là các khung riêng, mở/thu bằng icon; kéo và resize độc lập. Input và Output không gộp thành một khung. **Ctrl+Enter** chạy thử; giới hạn thời gian nằm tại **Chạy → Giới hạn chạy thử…**.
- **Ctrl+B** bật/tắt thanh thư mục bên trái; cũng có tại **Hiển thị → Thanh thư mục**.
- **Ctrl+J** chèn code mẫu đã lưu vào tab hiện tại, theo ngôn ngữ C++/Python. Giữ nguyên kho mẫu của các phiên bản trước. Nếu có nhiều mẫu cá nhân thì chọn một lần và nhớ qua các phiên; chưa có mẫu thì dùng mẫu khởi đầu. Chèn là một bước undo, không tạo tab mới. Kho mẫu vẫn mở bằng **Ctrl+Alt+N**.
- Các icon nằm trong một cụm ở góc dưới phải editor. Bấm **Công cụ** để thu/hiện toàn bộ icon (cả Online); nút này luôn còn để mở lại. Thu nhóm chỉ ẩn các icon, giữ nguyên cửa sổ đang mở, code và Input/Output. App nhớ trạng thái qua lần mở sau; **Khôi phục bố cục** mở nhóm trở lại.
- **Bố cục ghim là tùy chọn riêng:** mở **Cài đặt → Bố cục → Ghim**, chọn Viết code/Giải bài/Soạn đề rồi **Lưu**. Chỉ trong chế độ ghim mới có Input/Output chung vùng dưới và Bài nộp ở tab riêng dưới editor.
- **Soạn đề:** mở **Tệp → Đề mới…**; toolbar chạy nhường chỗ cho tài liệu soạn Markdown/preview và công cụ test. Chuyển về tab code khôi phục preset trước đó.
- Trong Cài đặt, chọn **Nổi** để trở lại các khung độc lập. App ghi nhớ lựa chọn, cây chia và tỷ lệ từng preset; **Khôi phục bố cục** đặt lại preset đang dùng. Chuyển bố cục giữ nguyên tài liệu đang mở, nội dung chưa lưu và undo.
- **Hiển thị → Giao diện → Tối/Sáng** đổi cả native UI, tô màu code, Markdown và canvas Blockly. Giữ block Blockly lớn và màu nhóm khối; nội dung website online theo chính website.
- **Hiển thị → Tập trung vào editor** (`Ctrl+K`, rồi `Z`) thu các khung, bấm lại để khôi phục. Mở một panel chủ động cũng thoát chế độ tập trung.
- Nút **Tách / ghim khung** đưa khung ra cửa sổ hoặc ghim lại. Nút **−** thu khung; mở lại trong menu **Hiển thị**. Nút mở rộng reader và **Esc** hỗ trợ đọc đề toàn màn hình rồi trở lại.
- **Hiển thị → Khôi phục bố cục** đặt lại preset hiện tại. Mỗi preset có state riêng. State cũ phiên bản 2 được sao lưu khi nâng cấp, không ghi đè bằng state mới.

![Bố cục nổi mặc định](screenshots/m43-floating-runtime.png)

![Bố cục Sublime](screenshots/workspace-sublime.png)

![Bố cục Tự do](screenshots/workspace-free.png)

![Chọn ghim trong Cài đặt](screenshots/m43-layout-settings.png)

Logo gốc trong suốt nằm ở `apps/desktop/assets/branding/magide-panel.png`; cũng có tại **Trợ giúp → Giới thiệu MagIDE…**.
