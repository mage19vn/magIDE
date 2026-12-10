# Cấu hình giao diện bằng file

Mở **Hiển thị → Giao diện → Mở file cấu hình giao diện…** để chỉnh file đang dùng. Chọn **Tải lại cấu hình giao diện** sau khi lưu. Config nằm ngoài thư mục cài đặt, nên cập nhật ứng dụng không ghi đè tùy chỉnh.

File JSON có thể chỉ chứa các mục cần đổi; phần thiếu dùng giá trị mặc định. Xem [mẫu ngắn](../config/ui.example.json) và [toàn bộ giá trị mặc định](../apps/desktop/ui/defaults.json). Không cần sửa Python hoặc đóng gói lại ứng dụng để tùy chỉnh.

## Các file và đường dẫn

Lần chạy bình thường đầu tiên tạo các file trong thư mục `MagIDE` dưới `QStandardPaths.GenericConfigLocation` của tài khoản hiện tại:

| File | Nội dung |
| --- | --- |
| `ui.json` | Theme, font, hiệu ứng, kích thước, khoảng cách, nhãn, phím tắt, bố cục và quy tắc từng widget |
| `ui.qss` | Stylesheet Qt đầy đủ: màu, padding, border, cỡ chữ, trạng thái hover/focus và các selector |
| `ui.blockly.css` | Stylesheet của canvas Blockly offline |

Menu mở đúng file đang hoạt động. Có thể chọn đường dẫn khác bằng `--ui-config <file.json>` hoặc biến môi trường `MAGIDE_UI_CONFIG`; tham số dòng lệnh ưu tiên hơn biến môi trường. Stylesheet đi cùng tên file JSON, đổi phần mở rộng thành `.qss` và `.blockly.css`.

Xuất một bộ đầy đủ ra thư mục do mình chọn:

```powershell
.venv/Scripts/python.exe -B run.py --export-ui-config config/my-ui.json
```

Chạy với bộ cấu hình riêng:

```powershell
.venv/Scripts/python.exe -B run.py --ui-config config/my-ui.json
```

Bản đóng gói dùng các tham số tương tự: `MagIDE.exe --ui-config ...`. File mặc định đi kèm được đóng gói trong ứng dụng; chỉ sửa bản của người dùng để giữ tùy chỉnh qua cập nhật.

## Các nhóm thiết lập

| Nhóm | Cách dùng |
| --- | --- |
| `appearance` | `theme`: `dark`/`light`/`null`; `font_family` và `font_size` cho giao diện chung |
| `themes.dark`, `themes.light` | Các token màu `bg`, `surface`, `raised`, `text`, `muted`, `accent`, `line`, màu cú pháp và trạng thái; dùng `#RRGGBB` hoặc `#AARRGGBB` |
| `editor_font` | `family`, `size`; `null` để tiếp tục dùng cài đặt editor đã lưu. Giá trị trong file có ưu tiên hơn cài đặt editor trong ứng dụng |
| `reader_font` | Font và cỡ chữ mặc định của trang đọc Markdown |
| `motion` | `enabled` bật/tắt hiệu ứng xuất hiện; `popup_duration_ms` là thời lượng fade của hộp thoại thường |
| `workspace` | `mode`: `floating`/`docked`/`null`; `preset`: `code`/`solve`/`author`; `restore_geometry`: dùng lại kích thước cửa sổ đã lưu |
| `popup` | Lề giới hạn màn hình, danh sách preset kích thước, các nút hệ thống cho hộp thoại và Online |
| `values` | Các giá trị trình bày đã tách từ từng màn hình, bao gồm kích thước, spacing, margin, caption, tooltip, shortcut và style cục bộ |
| `labels` | Đổi tên hiển thị theo chuỗi gốc, ví dụ `"Input": "Dữ liệu vào"`; các chuỗi không khai báo giữ nguyên |
| `widgets` | Ghi đè thuộc tính Qt và layout theo tên/lớp/thành phần cha, kể cả popup tạo sau khi tải config |
| `icons` | Đường dẫn ảnh thay thế icon theo tên, như `copy`, `input`, `output`, `settings`, `app`, `brand` |

Tìm trong `values` theo tên module/lớp hoặc theo nội dung đang hiện. Ví dụ `panel_widgets.PanelHeader.__init__.setContentsMargins.1.1` là lề trên thanh tiêu đề khung. Các khóa này là mã cấu hình cố định gắn với vị trí sử dụng, không phụ thuộc số dòng Python hiện tại. Các giá trị đầu vào nghiệp vụ, code và dữ liệu đề bài không được đổi bởi bảng nhãn.

Preset kích thước có thể thêm/bớt, tối đa 20 mục:

```json
{
  "popup": {
    "screen_margin": 8,
    "dialog_buttons": ["minimize", "close"],
    "online_buttons": [],
    "size_presets": [
      {"label": "Gọn", "width": 420, "height": 320},
      {"label": "Rộng", "width": 1000, "height": 700}
    ]
  }
}
```

`online_buttons: []` giữ lựa chọn bỏ nút **[x]** của Online. Danh sách nút hỗ trợ `minimize`, `maximize`, `close`. `values.startup.duration_ms` điều khiển thời gian màn hình khởi động; tắt `motion.enabled` bỏ phần chờ hiệu ứng khởi động.

## Ghi đè từng thành phần

Mỗi quy tắc có `selector`, `properties` và/hoặc `layout`. Các điều kiện selector được kết hợp; quy tắc phía sau ghi đè quy tắc phía trước.

- `class`: lớp Qt, nhận cả lớp con, ví dụ `QLabel`, `QToolButton`, `QDockWidget`, `QAction`.
- `name`: `objectName`, hỗ trợ ký tự `*` và `?`.
- `ancestor`: tên một thành phần cha trong cây QObject.
- `text`: chuỗi hiển thị gốc, hỗ trợ `*` và `?`; tiện cho thành phần không có tên riêng.

Ví dụ:

```json
{
  "widgets": [
    {
      "selector": {"class": "QLabel", "name": "popupPanelTitle"},
      "properties": {"font": {"family": "Segoe UI", "size": 10, "bold": true}}
    },
    {
      "selector": {"name": "onlineWindow"},
      "properties": {"minimumSize": [600, 420]},
      "layout": {"margins": [6, 4, 6, 4], "spacing": 3}
    },
    {
      "selector": {"class": "QLabel", "text": "Nguồn"},
      "properties": {"text": "Tệp code"}
    }
  ]
}
```

`properties` dùng tên thuộc tính Qt có thể ghi, ví dụ `text`, `toolTip`, `placeholderText`, `visible`, `enabled`, `minimumSize`, `maximumSize`, `size`, `geometry`, `iconSize`, `font`, `styleSheet`, `alignment`, `shortcut`. Giá trị enum dùng tên như `AlignRight|AlignVCenter`; kích thước dùng `[width, height]`, hình chữ nhật dùng `[x, y, width, height]`. `font` nhận `family`, `size`, `bold`. Các thuộc tính không hỗ trợ được báo và bỏ qua. Không gọi hàm hay thực thi Python từ JSON.

Một số tên sẵn có: `inputDock`, `outputDock`, `statementDock`, `terminalDock`, `debugDock`, `onlineWindow`, `popupPanelHeader`, `popupPanelTitle`, `popupZoom`, `popupTextEditor`, `popupTextToolbar`, `popupResultBar`, `statementDocument`, `problemHeading`, `gamChatWindow`.

QSS có thể dùng selector kết hợp, ví dụ:

```css
QWidget#popupPanelHeader { border-bottom: 1px solid @LINE@; }
QPlainTextEdit#popupTextEditor { padding: 4px; }
QLabel#popupPanelTitle { font-size: 10pt; }
```

Các token `@BG@`, `@TEXT@`, `@ACCENT@`, `@LINE@`… được thay theo theme hiện tại; `@ASSETS@` là thư mục asset đi kèm ứng dụng. Stylesheet cục bộ của một số widget nằm trong `values` và được ưu tiên hơn QSS toàn cục theo quy tắc Qt. Chỉnh cùng khóa style hoặc dùng `properties.styleSheet` để đổi chúng. Các template style có biến `{v0}`, `{v1}`… phải giữ các tên biến; dấu ngoặc CSS tĩnh dùng `{{` và `}}` trong template JSON.

Đường dẫn icon tương đối được tính từ thư mục chứa JSON. `icons.app` đổi icon ứng dụng, `icons.brand` đổi artwork ở màn hình khởi động/Giới thiệu. Canvas Blockly dùng CSS và màu theme riêng; trang website UniEdu hiển thị nội dung của website.

## Tải lại, lỗi và khôi phục

Font chung, palette, stylesheet và quy tắc widget được áp dụng khi tải lại. Các giá trị đọc lúc khởi tạo — chẳng hạn kích thước ban đầu, cấu trúc toolbar, shortcut, preset kích thước, font đọc đề và artwork — cần mở cửa sổ mới hoặc khởi động lại để áp dụng đầy đủ. Popup tái sử dụng cùng widget có thể cần khởi động lại. Đặt `workspace.restore_geometry: false` nếu muốn kích thước trong config có ưu tiên hơn kích thước đã lưu.

JSON sai cú pháp giữ lại cấu hình hợp lệ gần nhất trong phiên hiện tại; khi khởi động từ file lỗi, ứng dụng dùng mặc định. Giá trị sai kiểu/ngoài giới hạn được bỏ qua riêng và báo trên thanh trạng thái. File người dùng không bị ghi đè khi tải lỗi. Xóa quy tắc widget rồi tải lại sẽ trả các thuộc tính đã ghi đè về giá trị trước đó. Xóa các mục tùy chỉnh hoặc dùng file JSON `{}` để quay về mặc định; xóa/đổi tên stylesheet riêng để dùng stylesheet đi kèm.

Kiểm tra chuyên biệt: `scripts/test_ui_config.py` kiểm tra export/import, file lỗi, giá trị sai, override muộn, khôi phục widget, font, icon, template style và khởi động với config riêng.
