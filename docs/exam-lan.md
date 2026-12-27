# Thi LAN trong MagIDE

[Bản tổng hợp](thi-lan.pdf) · [Hướng dẫn giáo viên](thi-lan-giao-vien.pdf) · [Hướng dẫn học sinh](thi-lan-hoc-sinh.pdf)

| Người dùng | Trang trong bản đầy đủ | Thao tác |
| --- | --- | --- |
| Quản trị viên | 2 | Cấp quyền trên máy giáo viên |
| Giáo viên | 3–4 | Tạo ca, phát mã, bắt đầu thi |
| Học sinh | 5–8 | Vào phòng, chạy SUM2, nộp bài, kiểm tra biên nhận |
| Giáo viên | 9–11 | Duyệt bài, chấm và xuất điểm |
| Học sinh | 12–13 | Xem điểm và rời phòng |

## Chuẩn bị

Nếu chạy từ mã nguồn, lần lượt chạy `dev.cmd setup`, `dev.cmd build` và `dev.cmd run`. Cài công cụ của ngôn ngữ cần chạy thử hoặc chấm trên máy tương ứng.

Mặc định máy học sinh chỉ cần tài khoản Windows thường. Trên máy giáo viên, mở PowerShell 64-bit bằng quyền quản trị, thay tên máy và tài khoản thật rồi chạy từ thư mục dự án.

```powershell
.\scripts\authorize_teacher.ps1 -Account 'TENMAY\giaovien'
```

Bản đóng gói đặt script trong `_internal\scripts`. Quyền gắn với SID Windows trên máy này. Để thu hồi, đóng phòng và chạy lại lệnh với `-Revoke`. Dùng tài khoản riêng, không chia sẻ tài khoản giáo viên hoặc quyền quản trị với học sinh.

Đăng nhập bằng tài khoản đã cấp quyền. Mở **Thi LAN → Giáo viên**, đặt mật khẩu riêng lần đầu và nhập lại khi mở bảng điều khiển. Không có mật khẩu mặc định. Mật khẩu được kiểm tra cục bộ bằng scrypt. Học sinh không cần biết mật khẩu này.

## Thi thử

1. Chọn [exam-demo.mgc](../examples/contests/exam-demo.mgc) gồm SUM2, MAG_BS01 và MAG_CC01. Đề mẫu công khai, hãy dùng bộ đề và test riêng khi thi thật.
2. Nhập danh sách, mỗi dòng như `001,Nguyễn An`. Chọn IPv4 LAN của máy giáo viên và cổng trống. Chỉ mở cổng TCP đó cho mạng phòng thi. Dùng `127.0.0.1` nếu thử bằng hai tiến trình trên một máy.
3. Bấm **Tạo ca thi & Mở máy chủ**. Dùng **Chép kết nối** để chuyển chuỗi `IP:cổng#SHA256` trực tiếp cho lớp. Phát riêng mã đăng nhập một lần cho từng số báo danh. Giữ kín CSV mã thi.
4. Học sinh mở **Thi LAN → Học sinh**, dán chuỗi do giáo viên cung cấp, đối chiếu dấu vân tay máy chủ và nhập số báo danh cùng mã cá nhân.
5. Giáo viên bắt đầu ca. Có thể tạm dừng, tiếp tục, gia hạn, cho phép từng em rời phòng hoặc cấp lại mã. Cấp lại mã vô hiệu hóa phiên cũ.
6. Học sinh chọn bài, viết mã, chạy thử và nộp. Kiểm tra biên nhận trong lịch sử. **Bài chờ gửi chưa được máy giáo viên nhận.** Khi hết giờ, bài bị khóa. Thoát rồi mở lại MagIDE để trở về IDE.

## Chấm và xử lý sự cố

Trong **Bài nộp & Chấm điểm**, bấm **Chấm tất cả** để chấm lần lượt mọi bài hợp lệ chưa có điểm trong ca tại thời điểm nhấn, kể cả bài ngoài bộ lọc. Chỉ xác nhận trên máy chấm cô lập hoặc khi tin cậy toàn bộ mã nguồn. Bài đã có điểm được giữ nguyên. Muốn chấm lại một bài, chọn dòng đó rồi bấm **Chấm thực (Rust)**.

Máy giáo viên lưu ngay từng kết quả. Học sinh đang kết nối xem điểm trong **Lịch sử nộp bài** ở lần đồng bộ kế tiếp (chu kỳ một giây). **Dừng sau bài này** giữ lại các điểm đã lưu. Nếu có lỗi, xem danh sách cuối lượt, sửa nguyên nhân rồi bấm **Chấm tất cả** lần nữa để chấm các bài còn thiếu và bài mới nộp.

Giáo viên xem nguồn, duyệt bài muộn, lưu điểm thủ công hoặc chọn **Chấm thực (Rust)**. **Chấm thực chạy mã học sinh trên máy chấm, chưa có sandbox bảo mật.** Chỉ chạy mã tin cậy hoặc dùng môi trường chấm cô lập. Có thể xuất mã nguồn ZIP và điểm CSV. Tổng điểm lấy điểm cao nhất của từng bài được chấp nhận.

Máy giáo viên cần giữ cửa sổ phòng thi mở. Khi khởi động lại, dùng cùng tài khoản, địa chỉ và cổng. Máy chủ giữ dữ liệu bằng SQLite. Bản nháp học sinh lưu cục bộ sau khoảng 300 ms, đồng bộ định kỳ khi có mạng. Nếu ứng dụng bị ngắt, mở lại bằng cùng tài khoản để phục hồi. Khi mất mạng, đề đã tải và nháp vẫn dùng được. Mở lại khi có mạng để gửi bài còn chờ hoặc xuất bài chờ giao giáo viên xét. Không xóa dữ liệu ứng dụng trước khi đối chiếu biên nhận.

Khóa chỉ áp dụng cho cửa sổ MagIDE đang thi. Học sinh có thể đổi màu giao diện, thu nhỏ và dùng Paint. Chế độ này không khóa Windows hoặc ngăn cưỡng bức kết thúc tiến trình.
