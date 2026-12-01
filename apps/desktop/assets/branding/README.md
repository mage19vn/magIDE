# MagIDE — logo panel

Asset chính: **magide-panel.png**, PNG RGBA 2172×724, tỉ lệ 3:1, nền trong suốt.

- Chữ đầy đủ: `MagIDE`.
- `Mag`: chữ art kết hợp hình bò, sừng/tai trên M, mặt bò ở a và đuôi ở g.
- Đám mây nằm trong khoảng giữa chữ a.
- `IDE`: chữ phong cách code, lần lượt cyan / tím lavender / cam amber.
- Ba màu chính định hướng: `#65C7E8`, `#B5A0ED`, `#E5AC73`; có màu trung tính cho viền và hình bò. Đây là hình raster art nên pixel có biến thiên màu và antialiasing.

Sinh bằng công cụ imagegen tích hợp, yêu cầu transparent background; giữ nguyên PNG gốc, không xóa nền bằng hậu xử lý. Prompt đầy đủ và thông tin nguồn nằm trong `generation.json`.

## Dùng trong app

`apps.desktop.branding.BrandPanel` hiển thị ảnh theo đúng tỉ lệ, có xử lý DPI và tên truy cập. App dùng panel tại **Trợ giúp → Giới thiệu MagIDE…**. Có thể tái sử dụng widget này cho màn hình chào sau này.

Tải tài nguyên bằng đường dẫn tương đối với module, hoạt động cả mã nguồn và portable. `scripts/build_portable.py` đã đóng gói toàn bộ `apps/desktop/assets`, bao gồm thư mục này. Không thêm nền trắng hoặc khung màu vào file PNG khi sử dụng trên giao diện sáng/tối.

## Icon đã duyệt: phương án C

Người dùng chọn C trong `docs/design/icon-drafts/review-v2.png`. Asset chính: `magide-icon.png`, nền trong suốt; `magide-icon.ico` chứa 9 frame 16/20/24/32/40/48/64/128/256px. Đầu bò hình học màu navy/cyan, sừng amber, cạnh lavender và mây sáng ở giữa.

`branding.app_icon()` trả QIcon dùng chung; `icon("code")` thay dấu `</>` trên cửa sổ, tệp code và nút lời giải mẫu. Màu icon giữ nguyên khi đổi theme; PyInstaller dùng ICO làm icon EXE. `scripts/export_app_icon.ps1` chỉ chuyển kích thước và đóng gói ICO, không sửa bản art gốc. Prompt đầy đủ: `icon-generation.json` (imagegen tích hợp). Panel/logo ngang và splash 5 giây giữ nguyên.
