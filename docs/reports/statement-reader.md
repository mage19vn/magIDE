# Thiết kế lại khung đọc đề

## Bố cục

- Thanh đầu gọn: mã bài, tên đề và menu mở đề. Các giới hạn thời gian, bộ nhớ theo đề,
  bộ test và ngôn ngữ được nhóm trong một dải thông tin; đổi thành hai hàng khi khung hẹp.
- Vùng đọc dùng nền dịu hơn editor, chữ mặc định 12 pt, giãn dòng 148%, khoảng cách đoạn
  và phân cấp heading rõ. Cột chữ giới hạn chiều rộng; bỏ H1 trùng tên bài ở bản hiển thị.
  JSON và nội dung Markdown gốc được giữ nguyên.
- Mục lục nằm trái khi khung đủ rộng; khung nhỏ dùng danh sách “Đi đến mục…”. Có nút
  tăng/giảm cỡ chữ 10–18 pt. Mở đề bắt đầu từ đầu, giữ vị trí tương đối khi đổi cỡ chữ.
- Mở rộng khung đọc bằng icon góc phải, Esc thu về. Thanh Lời giải/Nộp offline luôn ở
  dưới cùng, bên ngoài vùng cuộn, nhắc rõ bài nộp lấy code ở tab đang chọn.
- Ví dụ hiển thị thành từng nhóm Input/Output cạnh nhau; đổi thành hai hàng ở khung hẹp.
  Sao chép giữ nguyên whitespace, có phản hồi “Đã chép”. “Dùng Input” đưa dữ liệu vào khung
  Input để người dùng chủ động chạy thử, không tự chạy code.
- Ví dụ đã thu gọn không cho sao chép hoặc dùng input thiếu. Test private không xuất hiện
  ở danh sách ví dụ. Thông báo rỗng không chiếm chỗ; trạng thái chưa mở đề có nút chọn gói/thử mẫu.

## Kiểm chứng

Qt UI test dùng core Rust thật: đọc/nộp/hủy, nguồn thay đổi sau snapshot, mở solution,
JSON công khai, HTML/resource bị chặn; thêm kiểm tra bắt đầu ở đầu đề, điều hướng heading,
cỡ chữ thực trong document, clipboard whitespace, dùng Input, preview bị thu gọn và bố cục
khung 540/1120 px. Smoke editor/panel/layout và handshake/ping thật tiếp tục đạt.

Ảnh thực tế Qt offscreen với phông Windows:
[khung thường](../screenshots/reader-new-statement.png), [khung rộng](../screenshots/reader-new-wide.png),
[ví dụ](../screenshots/reader-new-examples.png), [khung hẹp](../screenshots/reader-new-narrow.png).

Phạm vi thay đổi là UI và thao tác đọc/ví dụ, không đổi định dạng gói hoặc pipeline chấm.
Markdown vẫn không thực thi HTML, không tải ảnh/tài nguyên và không tự mở liên kết.
