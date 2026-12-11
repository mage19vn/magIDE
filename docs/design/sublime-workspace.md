# Bố cục Sublime và vùng làm việc tự do

## Phạm vi đã chốt

Thêm hai lựa chọn bố cục, giữ màu/font/QSS theo config. Đề và Code là
hai trang trong cùng cửa sổ. Sublime có code trái, Input trên phải, Output
dưới phải; file .inp/.out được mở vào vùng tương ứng. Tự do bắt đầu bằng
một vùng code, kéo tab để chia/gộp vùng. Terminal ẩn ban đầu.

Không tự tạo/ghi đè file I/O. Chưa tách tab thành cửa sổ màn hình phụ.
Các bố cục cũ tiếp tục hoạt động. Dữ liệu và xử lý hoàn toàn tại máy.

## Quyết định thiết kế

- Dùng cây QSplitter với các lá QTabWidget: hỗ trợ chia lồng nhau, tránh
  phụ thuộc giới hạn bố trí của QDockWidget cho tài liệu.
- Một danh sách tài liệu độc lập vị trí hiển thị giữ API dùng bởi lưu,
  recovery, contest, online và debug. Di chuyển chính widget hiện có,
  không sao chép văn bản, nên giữ undo, cursor và nội dung chưa lưu.
- Các panel chạy thử vẫn là widget hiện có; đặt cùng tab với file I/O
  trong bố cục Sublime, tránh tạo nguồn dữ liệu chạy thử thứ hai.
- Cài đặt bố cục tách khỏi appearance.theme. Lưu cây chia, tỷ lệ và vị trí
  tài liệu theo đường dẫn; không lưu nội dung tài liệu vào config bố cục.
- Dùng Qt kéo/thả và chỉ báo vị trí thả; thêm menu tab chia vùng để có
  cách thao tác tương đương khi không kéo chuột.

## Các bước triển khai

1. Thêm bộ quản lý tài liệu/nhóm tab, giữ giao diện gọi của MainWindow.
2. Thêm kéo thả bốn cạnh/gộp giữa, tự thu nhóm trống và theo dõi focus.
3. Tích hợp hai trang, preset Sublime/Tự do và panel I/O hiện có.
4. Mở file .inp/.out đúng nhóm; bảo vệ chạy/chấm khi đang chọn file dữ liệu.
5. Bổ sung config, cài đặt, lưu/khôi phục và reset riêng từng preset.
6. Kiểm thử chuyển nhóm, undo, đóng/lưu, recovery, đổi preset và config cũ.

## Tiêu chí nghiệm thu

- Mở nhiều code/.inp/.out, đổi nhóm và trang không mất nội dung/undo.
- Lưu và đóng đúng tab; chạy/debug không coi file dữ liệu là mã nguồn.
- Terminal ẩn ban đầu; mở qua menu/phím tắt hiện có.
- Khôi phục cây chia/tỷ lệ; state sai dùng bố cục mặc định an toàn.
- Chuyển về bố cục cũ vẫn sử dụng cùng các tài liệu và panel.
- Kiểm tra offscreen tự động, bổ sung kiểm tra Qt kéo/thả và ảnh bố cục.

## Kết quả triển khai

Đã hoàn thành các bước 1–6. Bổ sung cấu hình `workspace.split` cho tỷ lệ
code/Input, vùng cạnh nhận thao tác thả và giới hạn nhóm; giới hạn giá trị
được kiểm tra khi nạp JSON. Hồ sơ mới dùng Tự do; hồ sơ cũ giữ lựa chọn.

Kiểm tra: bộ editor/autosave (48 ca), config (13 ca), workbench với core thật
(17 ca), nhóm tài liệu mới (12 ca). Các ca mới bao gồm Qt drop event, undo,
focus, cây chia lồng nhau, state lỗi, save/close/autosave theo tài liệu,
chuyển preset, chạy khi chọn I/O và debug qua nhóm chia.

Ảnh kiểm tra: `docs/screenshots/workspace-sublime.png`,
`docs/screenshots/workspace-free.png`; tái tạo bằng
`scripts/capture_document_workspace.py`. Các kiểm tra UI chạy offscreen;
chưa kiểm thử thao tác chuột vật lý trên desktop Windows.
