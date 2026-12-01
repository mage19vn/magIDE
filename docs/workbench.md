# MagIDE — giao diện workbench

Khi mở ứng dụng, logo hiện khoảng **5 giây** và phóng lớn dần, trong khi editor/tài liệu/core được khởi tạo. Nếu core thiếu/lỗi, app vẫn mở editor sau thời gian hiển thị logo; kết nối quá lâu có fallback 6.5 giây.

![Logo phóng lớn dần](screenshots/m43-splash-end.png)

- **Mặc định là bố cục nổi:** Đề bài, Input, Output, Nhật ký và Debug là các khung riêng, mở/thu bằng icon; kéo và resize độc lập. Input và Output không gộp thành một khung. **Ctrl+Enter** chạy thử; giới hạn thời gian nằm tại **Chạy → Giới hạn chạy thử…**.
- Các icon nằm trong một cụm ở góc dưới phải editor. Bấm **Công cụ** để thu/hiện toàn bộ icon (cả Online); nút này luôn còn để mở lại. Thu nhóm chỉ ẩn các icon, giữ nguyên cửa sổ đang mở, code và Input/Output. App nhớ trạng thái qua lần mở sau; **Khôi phục bố cục** mở nhóm trở lại.
- **Bố cục ghim là tùy chọn riêng:** mở **Cài đặt → Bố cục → Ghim**, chọn Viết code/Giải bài/Soạn đề rồi **Lưu**. Chỉ trong chế độ ghim mới có Input/Output chung vùng dưới và Bài nộp ở tab riêng dưới editor.
- **Soạn đề:** mở **Tệp → Đề mới…**; toolbar chạy nhường chỗ cho tài liệu soạn Markdown/preview và công cụ test. Chuyển về tab code khôi phục preset trước đó.
- Không có bộ chọn trộn bố cục nổi và các preset ghim trên toolbar/menu. Trong Cài đặt, chọn **Nổi · mặc định** để trở lại các khung độc lập. App ghi nhớ lựa chọn được lưu; khi nâng từ M4.2 chưa có lựa chọn mới, mặc định chuyển về nổi.
- **Hiển thị → Giao diện → Tối/Sáng** đổi cả native UI, tô màu code, Markdown và canvas Blockly. Giữ block Blockly lớn và màu nhóm khối; nội dung website online theo chính website.
- **Hiển thị → Tập trung vào editor** (`Ctrl+K`, rồi `Z`) thu các khung, bấm lại để khôi phục. Mở một panel chủ động cũng thoát chế độ tập trung.
- Nút **Tách / ghim khung** đưa khung ra cửa sổ hoặc ghim lại. Nút **−** thu khung; mở lại trong menu **Hiển thị**. Nút mở rộng reader và **Esc** hỗ trợ đọc đề toàn màn hình rồi trở lại.
- **Hiển thị → Khôi phục bố cục** đặt lại preset hiện tại. Mỗi preset có state riêng. State cũ phiên bản 2 được sao lưu khi nâng cấp, không ghi đè bằng state mới.

![Bố cục nổi mặc định](screenshots/m43-floating-runtime.png)

![Chọn ghim trong Cài đặt](screenshots/m43-layout-settings.png)

Logo gốc trong suốt nằm ở `apps/desktop/assets/branding/magide-panel.png`; cũng có tại **Trợ giúp → Giới thiệu MagIDE…**.
