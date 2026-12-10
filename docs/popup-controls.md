# Khung công cụ và popup

## Vòng đời cửa sổ

- Popup chuẩn bị bố cục và giới hạn kích thước trước khi hiện; mở lại dùng cùng widget, không tạo thêm thanh công cụ hay vùng cuộn.
- Khung Online bỏ nút **[x]** hệ thống; dùng nút **−** hoặc **Esc** để ẩn cửa sổ, giữ phiên đăng nhập và nội dung form chưa nộp. Mở lại từ icon Online tiếp tục trên cùng trang.
- Khởi tạo webview được đưa về lượt xử lý sự kiện tiếp theo; nếu đóng ngay trước đó thì bỏ qua khởi tạo. Khung chứa webview luôn giữ độ đục 100% để tránh nháy bề mặt web trên Windows.
- Hiệu ứng xuất hiện của hộp thoại thường được dừng và trả về độ đục 100% khi ẩn, tránh trạng thái mờ dở khi đóng/mở nhanh.

Input, Output, Đề bài, Terminal, Debug và khung Chạy thử tách cửa sổ giữ nội dung đang dùng khi thu/mở lại hoặc đổi bố cục.

## Điều khiển khung

- Thanh tiêu đề gọn một hàng 36px ở cỡ chữ mặc định: tên, cỡ nội dung, menu **Kích thước và bố cục**, nút **Thu khung**. Mô tả chuyển vào tooltip.
- Hộp thoại đặt nút **100%** cùng tiêu đề hoặc nhóm nút thao tác khi có thể, bỏ hàng nhãn **Hiển thị** riêng. Khoảng cách các trường cài đặt được thu gọn để ưu tiên nội dung và nút Lưu/Hủy.
- Online gom **Đề bài / Trang nộp** vào thanh trên; hướng dẫn sao chép và thông tin file nhập/xuất chuyển vào tooltip, dành thêm chiều cao cho website.
- Đã bỏ nút hình vuông phóng to, nút mở rộng riêng trang đề và nút mở rộng trang Online/Blockly. Double-click tiêu đề không phóng to nữa.
- Kéo thanh tiêu đề để di chuyển; kéo cạnh/góc để đổi kích thước. Thả khung sẽ đưa lại vào vùng màn hình làm việc.
- Menu có **Gọn**, **Thoải mái**, **Đọc rộng**. Đây là kích thước cửa sổ thường, tự giới hạn theo màn hình.
- **Tách / ghim** chuyển vào menu, chỉ dùng ở bố cục Viết code / Giải bài / Soạn đề. Kích thước có sẵn chỉ áp dụng cho khung nổi.
- Nút **−** thu khung; mở lại bằng icon hoặc menu Hiển thị. Không đóng tài liệu hoặc dừng tác vụ.
- F11 / Esc vẫn là lựa chọn bàn phím để vào/thoát chế độ phóng to; không có nút vuông trên giao diện. Esc trong hộp thoại bình thường giữ hành vi hủy/đóng.

## Dữ liệu và khả năng đọc

- Input: bộ đếm dòng, **Sao chép**, **Xóa**; Ctrl+Z hoàn tác thao tác Xóa.
- Output: bộ đếm dòng, **Sao chép**, bật/tắt **Ngắt dòng**; thông tin lần chạy và **Lưu stdout…** nằm ở chân khung.
- Các thao tác sao chép/ngắt dòng/đổi kích thước không sửa dữ liệu gốc, selection hoặc vị trí cuộn khi sao chép.
- Menu **100%** giữ mức 75–200%; Ctrl + / Ctrl − / Ctrl 0 và Ctrl+cuộn áp dụng riêng cho popup đang dùng. Chrome không phình theo chữ nội dung.
- Hộp thoại dài vẫn cuộn bên trong; nút maximize trên thanh cửa sổ hệ thống của AppDialog được bỏ.
- Tương phản và đường viền dùng chung token theme sáng/tối. Nút có tên truy cập, tooltip, trạng thái focus và vùng bấm tối thiểu 30px.

Kiểm tra: `scripts/test_popup_controls.py`, `scripts/test_workbench.py`, `scripts/test_m2.py`, `scripts/test_online.py`.

## Ảnh giao diện thật

- [Input hẹp](screenshots/popups-input-compact.png)
- [Output nền tối](screenshots/popups-output-dark.png)
- [Trang đọc đề nền sáng](screenshots/popups-reader-light.png)

## Kiểm chứng thay đổi

181 test trong 9 bộ kiểm tra đều qua; startup smoke và release smoke dùng Rust core thật cũng qua. Log ở `build/popup-redesign`. Đã xem ảnh widget thật ở theme sáng/tối và chiều rộng hẹp. Bản macOS mới là tài liệu yêu cầu trong `mac.md`, chưa được triển khai/kiểm thử trên Mac.
