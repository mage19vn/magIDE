##
Name: MagIDE

Author: Mage__

Description: Một dự án IDE kết hợp Online Judge và Offline Judge mã nguồn mở, được phát triển nhầm kết hợp 1 trình biên dịch, chạy thử code và 1 trình nộp code ngay trong cùng 1 ứng dụng desktop.
##

# 1. Chức năng chính:
- Hỗ trợ biên dịch code: C++, Python, Java, Scratch, Pascal, ...
- Nhỏ, nhẹ và chạy ngay trên máy tính, không cần mạng.
- Hỗ trợ tạo đề, sinh test tự động qua cấu trúc code đơn giản hơn (Thậm chí là sinh test NoCode).
- Hỗ trợ giáo viên tổ chức các kì thi cấp trường, cụm nhỏ, đơn giản hơn trong việc tạo đề và sinh test nhưng cho ra những bộ test có chất lượng tốt nhất.

# 2. Hướng triển khai ban đầu:
- Giao diện nhẹ với Python PyQT6 (hoặc gợi ý 1 framework nào đó nhẹ hơn).
- Core chạy bằng Rust tăng tốc độ.
- Trình biên dịch chạy trực tiếp từ trình biên dịch gốc (tải từ trên mạng nhưng ứng dụng có dẫn link): VD: C++ trên win dùng Gcc, Mac dùng Clang,...
- Phân vùng màn hình: Bên trái có 1 cột nhỏ dành cho Quản lý file (học VSCode); bên cạnh lớn nhất là vùng nhập liệu (Có chức năng giống VSCode, gợi ý code dựa theo ngôn ngữ đang lựa chọn); Các phần Input, Output, Đề bài, Terminal sẽ được thiết kế dạng PopUp như 1 khung chat, có thể kéo đi khắp màn hình, thu nhỏ có thể thành các ô nhỏ được design dễ nhìn, đẹp.
- Chức năng Tạo đề sẽ cho phép nhập đề được viết sẵn ở dạng file md và nhập Test thủ công qua file. Ngoài ra có thêm chức năng sinh test bằng cách chọn các option, test sẽ tự động sinh ngẫu nhiên theo sự lựa chọn của giáo viên. (Có thể học Polygon ở phần tạo đề, sinh test sẽ là 1 hệ thống riêng tự thiết kế). Mục Tạo đề cũng được Design giống mục IDE, 2/5 màn hình sẽ là khung nhập MD, 3/5 còn lại là preview đề, sinh test sẽ nằm trong các PopUp. (Solution được giáo viên đưa vào qua file hoặc paste code qua PopUp sinh test luôn).
- Phần nộp bài sẽ chia ra 2 dạng:
    + Offline: Chỉ cần ấn nộp là xong.
    + Online: Cần người dùng tự copy code và nộp, ứng dụng vẫn hỗ trợ copy nhanh, mở đề ngay trên ứng dụng.

# 3. Lưu ý cho Codex:
- Mọi chức năng trước khi code phải thêm plan, báo cáo và cần được xét duyệt.
- Khi code bắt buộc dùng các skill: PonnyTail để giảm tốn token, TastDesign để thiết kế chuẩn hiện đại hơn, bắt buộc làm đúng mô tả phần mềm, không tự thêm nếu không yêu cầu.
- Những thứ nên thêm: Thanh menu, UIUX cho từng chức năng theo đúng mô tả.