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
| `ui.json.bak` | Bản config trước lần áp dụng mẫu gần nhất trong Cài đặt |
| `ui.themes/*.json` | Các mẫu người dùng nhập thêm vào bộ chọn giao diện |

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
| `_ai_guide` | Prompt/schema chi tiết cho AI đọc và chỉnh config; metadata, không thực thi |
| `_preset` | Metadata `id`, `name`, `description` của một mẫu; không chọn bảng màu thay cho `appearance.theme` |
| `appearance` | `theme`: `dark`/`light`/`null`; `font_family` và `font_size` cho giao diện chung |
| `themes.dark`, `themes.light` | Các token màu `bg`, `surface`, `raised`, `text`, `muted`, `accent`, `line`, màu cú pháp và trạng thái; dùng `#RRGGBB` hoặc `#AARRGGBB` |
| `editor_font` | `family`, `size`; `null` để tiếp tục dùng cài đặt editor đã lưu. `highlight_weight`: 100–900, mặc định 900 (rất đậm) cho từ khóa, số, chuỗi và chú thích. Giá trị trong file có ưu tiên hơn cài đặt editor trong ứng dụng |
| `reader_font` | Font và cỡ chữ mặc định của trang đọc Markdown |
| `motion` | `enabled` bật/tắt hiệu ứng xuất hiện; `popup_duration_ms` là thời lượng fade của hộp thoại thường |
| `workspace` | `mode`: `floating`/`docked`/`null`; `preset`: `free`/`sublime`/`code`/`solve`/`author`; `restore_geometry`: dùng lại kích thước cửa sổ đã lưu; `split`: cấu hình chia vùng |
| `popup` | Lề giới hạn màn hình, danh sách preset kích thước, các nút hệ thống cho hộp thoại và Online |
| `values` | Các giá trị trình bày đã tách từ từng màn hình, bao gồm kích thước, spacing, margin, caption, tooltip, shortcut và style cục bộ |
| `labels` | Đổi tên hiển thị theo chuỗi gốc, ví dụ `"Input": "Dữ liệu vào"`; các chuỗi không khai báo giữ nguyên |
| `widgets` | Ghi đè thuộc tính Qt và layout theo tên/lớp/thành phần cha, kể cả popup tạo sau khi tải config |
| `icons` | Đường dẫn ảnh thay thế icon theo tên, như `copy`, `input`, `output`, `settings`, `app`, `brand` |

## Chọn mẫu và preview trong Cài đặt

Mở **Cài đặt → Giao diện**. Có sẵn **MagIDE Dark, MagIDE Light, Ocean, Forest,
Paper**. Danh sách có ô màu nhỏ; preview lớn hiển thị nền, chữ, cú pháp, vùng chọn,
Input/Output và trạng thái AC/lỗi. Các mẫu đi kèm hiện chỉ đổi bảng màu.

Chọn mẫu chỉ đổi preview. **Lưu** mới merge mẫu vào file config đang dùng và áp
dụng giao diện; **Hủy** giữ giao diện đang dùng. Lựa chọn **Cấu hình hiện tại**
cho phép giữ nguyên config đã chỉnh tay. Mẫu không khai báo mục nào thì giữ mục
đó; object merge đệ quy, mảng (như `widgets`) thay toàn bộ. File `.qss` và
`.blockly.css` riêng không bị thay bởi mẫu JSON.

Trước khi áp dụng mẫu, app lưu bản cũ vào `<tên-file>.json.bak`. Nếu JSON hỏng,
ghi file thất bại hoặc phát hiện file vừa bị sửa bên ngoài trong lúc ghi, app
không thay file gốc bằng mẫu. Các sửa tay đã lưu trước lúc bấm Lưu được đọc lại
để giữ những mục không bị mẫu ghi đè.

**Thêm mẫu JSON…** nhận config đầy đủ hoặc patch cùng schema; không cần sửa mã
ứng dụng. Mẫu được chép vào thư mục `<tên-config>.themes`, không sửa file mẫu
nguồn. Nhập mẫu là thao tác thêm vào thư viện, mẫu chỉ được áp dụng khi bấm Lưu.
Mẫu lỗi được báo trên trang cài đặt. Có thể chép JSON vào thư mục này rồi dùng
**Tải lại config** để cập nhật danh sách.

Metadata mẫu tùy chọn:

```json
{
  "version": 1,
  "_preset": {
    "id": "my-theme",
    "name": "Tên theme của tôi",
    "description": "Mô tả ngắn bảng màu và các mục mẫu thay đổi."
  },
  "appearance": {"theme": "dark"},
  "themes": {"dark": {"bg": "#14212b", "text": "#e1edf4", "accent": "#79cde3"}}
}
```

Các tên Ocean/Forest/Paper là tên mẫu, **không** phải giá trị mới của
`appearance.theme`; trường đó vẫn dùng `dark`/`light`/`null`. Mẫu có thể chứa
font/bố cục và các nhóm config khác. Nếu đồng thời đổi bố cục trong tab **Bố cục**,
lựa chọn bố cục chủ động đó được ưu tiên và ghi vào patch đang áp dụng.
Icon tương đối trong mẫu tính từ thư mục config đang dùng; nhập JSON không chép
các ảnh/font bên ngoài đi kèm.

Xem [mẫu Ocean có đầy đủ prompt AI](../config/ui.theme.example.json) và
[ảnh trang cài đặt](screenshots/theme-settings.png). Bảng mẫu đi kèm nằm trong
`apps/desktop/ui/presets.json`; thêm config mẫu mới không cần sửa UI.

## Màu cú pháp chi tiết

Editor C++/Python và preview dùng chung bộ nhận diện cú pháp. Có thể chỉnh các
token sau trong `themes.dark` hoặc `themes.light`, tất cả dùng màu hex:

| Token | Nội dung |
|---|---|
| `keyword` | Từ khóa điều khiển, khai báo |
| `type` | Kiểu dữ liệu, tên lớp và alias |
| `function` | Tên hàm định nghĩa/gọi hàm |
| `builtin` | Hàm/đối tượng chuẩn như `print`, `len`, `cin`, `cout` |
| `constant` | Hằng viết hoa, macro, `true`/`false`, `True`/`False`/`None` |
| `variable` | Tên biến còn lại |
| `operator` | Toán tử như `+`, `=`, `<<`, `**` |
| `bracket` | Dấu ngoặc `()[]{}` |
| `preprocessor` | Chỉ thị C++ như `#include`, `#define` |
| `decorator` | `@decorator` Python |
| `namespace` | Namespace C++ và module import Python |
| `number` | Số nguyên/thực, hex/binary, số mũ, dấu phân nhóm chữ số |
| `string` | Chuỗi/ký tự, raw string C++, triple string Python và header include |
| `comment` | Chú thích một/nhiều dòng |

`editor_font.highlight_weight` giữ độ đậm chung, mặc định **900**. Các nhóm được
nhận diện theo token/cách viết, không phân tích kiểu bằng compiler. Chuỗi và chú
thích được bảo vệ trước khi tô từ khóa/toán tử. Config cũ tự nhận màu mặc định
cho các token mới, không cần thêm đủ các key ngay.

## Prompt dành cho AI trong file config

`_ai_guide` được nhúng vào config mặc định, file export và các mẫu nhập qua UI.
File người dùng cũ chưa có hướng dẫn được bổ sung khi khởi động, mở file config
hoặc tải lại config hợp lệ, giữ các giá trị người dùng đang có.

Hướng dẫn bao gồm vai trò AI, yêu cầu đầu ra JSON, schema và giới hạn từng nhóm,
ý nghĩa từng token màu, thứ tự ưu tiên font/config/state, quy tắc QSS/placeholder,
selector widget, cách merge mảng/object, ví dụ patch và quy trình kiểm tra/khôi
phục. Đây là dữ liệu hướng dẫn, không chạy lệnh hay gửi dữ liệu cho AI.

Nút **Sao chép prompt cho AI** sao chép `_ai_guide` hiện tại. Gửi prompt cùng
config và yêu cầu của bạn cho AI, rồi lưu JSON đã chỉnh và bấm **Tải lại config**.
Có thể chỉnh `_ai_guide` theo nhu cầu; ứng dụng không dùng nội dung prompt để
thực thi hay thay đổi tài liệu đang mở.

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

## Bố cục Sublime / Tự do

Chọn **Cài đặt → Bố cục → Ghim → Sublime / Tự do**, hoặc thêm vào JSON:

```json
{
  "workspace": {
    "mode": "docked",
    "preset": "sublime",
    "split": {
      "code_percent": 68,
      "input_percent": 50,
      "drop_edge_percent": 23,
      "max_groups": 16
    }
  }
}
```

`code_percent` là chiều rộng vùng code, `input_percent` là chiều cao Input
trong cột phải (20–80%). `drop_edge_percent` là vùng cạnh nhận thao tác chia
(10–35%); `max_groups` giới hạn số nhóm (2–16). Tỷ lệ này dùng khi tạo mới
hoặc **Khôi phục bố cục**; tỷ lệ đã kéo được ưu tiên khi khôi phục phiên.
Quy tắc nhận cạnh và giới hạn nhóm áp dụng cho lần kéo tiếp theo sau reload.

`free` bắt đầu bằng một vùng code. Cả hai có trang **Code / Đề bài** riêng,
Terminal ẩn ban đầu. Kéo tab tài liệu tới cạnh để chia, thả giữa để gộp;
chuột phải trong nhóm có các lệnh tương đương. Trong Sublime, file `.inp`
được mở ở trên phải và `.out` ở dưới phải. Tab **Input/Output · chạy thử**
là stdin/stdout của phiên chạy; file dữ liệu mở từ đĩa là tài liệu riêng,
không tự thay thế stdin hoặc bị ghi đè bởi kết quả chạy.

Ví dụ chỉ chứa cấu trúc: [ui.sublime.example.json](../config/ui.sublime.example.json).
Màu, font và QSS tiếp tục dùng bộ config hiện có. Bố cục chia được lưu
riêng từng preset trong thiết lập ứng dụng; không lưu nội dung tài liệu
vào JSON bố cục. Khi mở lại file, ứng dụng đặt nó về nhóm đã lưu.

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
