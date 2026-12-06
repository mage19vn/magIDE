# Terminal tích hợp

Mở **Hiển thị → Terminal** hoặc nhấn **Ctrl+`**. Khung có hai tab:

- **Terminal**: phiên PowerShell hoặc Command Prompt tương tác trên Windows, dùng ConPTY.
- **Nhật ký**: thông báo ứng dụng, Run, biên dịch và chấm bài; văn bản nhật ký không được gửi vào shell.

Có thể gõ trực tiếp lệnh, dùng lịch sử bằng phím lên/xuống, Tab, chương trình Python chờ Input,
Ctrl+C để ngắt chương trình và Ctrl+V để dán. Ctrl+C khi đang chọn văn bản sẽ sao chép;
Ctrl+Shift+C luôn sao chép. Menu chuột phải có Sao chép/Dán/Chọn tất cả. Phím Shift+PageUp/
PageDown cuộn lịch sử. Terminal xử lý mã ANSI, màu, vị trí con trỏ và giữ tối đa 1000 dòng lịch sử.

Phiên mới bắt đầu tại folder bạn đã chọn bằng Ctrl+K, Ctrl+O. Nếu chưa chọn folder, terminal
bắt đầu ở thư mục người dùng, không dùng thư mục chứa EXE. `cd` thay đổi thư mục trong phiên.
Đổi folder trong cây tệp không ngắt lệnh đang chạy; **Khởi động lại** mở phiên tại folder mới.
Dòng “Khởi chạy tại” là thư mục lúc bắt đầu phiên, không theo dõi thay đổi từ lệnh `cd`.

**Dừng** kết thúc phiên cùng tiến trình con. Chọn shell khác hoặc **Khởi động lại** cũng kết thúc
phiên cũ. Ẩn khung hoặc chuyển giữa bố cục ghim/nổi giữ nguyên phiên; đóng ứng dụng dọn tiến trình.
Terminal chỉ khởi tạo shell khi tab Terminal thực sự được mở. Nó chạy độc lập với Run/chấm bài.

## Chạy từ mã nguồn và đóng gói

Cài các dependency đã ghim trong `requirements.txt` vào môi trường dự án. Windows dùng
`pywinpty`; `pyte` xử lý màn hình VT và `wcwidth` xử lý độ rộng Unicode. Các hệ Unix có backend
PTY thư viện chuẩn; bộ kiểm tra ConPTY thực tế hiện chạy trên Windows.

Builder portable thu thập module/DLL Winpty, wcwidth và notice của các thư viện. Hook pyte giữ
thư viện này dưới dạng source Python riêng. Không cần cài pip trên máy dùng bản portable đã đóng gói.

Kiểm tra local:

```powershell
.venv/Scripts/python.exe -B scripts/test_terminal.py
```

`scripts/terminal_frozen_smoke.py` là fixture kiểm tra đóng gói Qt/ConPTY nhỏ, đầu ra đặt trong
`build/terminal-smoke`; không phải bản release của ứng dụng.
