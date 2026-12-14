# Thiết kế MagIDE macOS preview

Đích đầu tiên: Apple Silicon/M4, macOS 15.1+ dự kiến. Giữ cấu trúc editor, đề, input/output, terminal và Gam hiện có. Tài liệu này mô tả quyết định đã đưa vào source và cách nghiệm thu; không phải ảnh chụp hoặc chứng nhận app đã chạy trên Mac.

## Bố cục và hành vi

```text
Menu bar macOS: MagIDE / Tệp / Sửa / Chạy / Bài toán / …
┌ ● ● ● ─────────────────── MagIDE ───────────────────────┐
│ Toolbar: mở · lưu · ngôn ngữ · chạy · dừng · trạng thái │
├──────────┬──────────────────────────────┬──────────────┤
│ Thư mục  │ Tab Đề / Code, chia vùng kéo │ Input        │
│ Cmd+B    │                              ├──────────────┤
│          │ Editor là vùng làm việc chính│ Output       │
├──────────┴──────────────────────────────┴──────────────┤
│ Terminal / Debug (ẩn khi không cần, mở từ launcher)     │
├───────────────────────────────────────────────────────┤
│ Dòng:cột · UTF-8 · LF/CRLF · ngôn ngữ · trạng thái lưu  │
└───────────────────────────────────────────────────────┘
```

Sơ đồ thể hiện phân cấp thông tin, không cố định kích thước pixel. Giữ các layout Free/Sublime/legacy mà người dùng chọn; bản Mac không tự ghi đè layout hay theme cũ. Native Cocoa quản lý title bar/traffic lights và full screen của cửa sổ cấp ứng dụng. Kích thước popup là thay đổi cửa sổ thường, riêng với full screen của hệ thống.

Font UI mặc định theo hệ thống từ cấu hình hiện có, editor Mac dùng Menlo. Cỡ chữ/theme vẫn chỉnh được. Các font Windows trong tài nguyên cũ có thể được Qt fallback; QA phải rà các panel phụ/Gam, dấu tổ hợp tiếng Việt và Retina trước stable.

## Bàn phím và menu

Qt ánh xạ `ControlModifier`/shortcut `Ctrl+…` sang Command trên Mac, còn `MetaModifier` là phím Control vật lý. Vì vậy giữ mapping Qt cho lệnh editor; riêng terminal đổi đường xử lý Control vật lý sang byte điều khiển PTY.

| Thao tác | Phím Mac | Hành vi |
| --- | --- | --- |
| New/Open/Save/Find/Undo | Cmd+N/O/S/F/Z | Giữ lệnh editor và khả năng undo |
| Sidebar / mẫu code | Cmd+B / Cmd+J | Bật/tắt cây, chèn mẫu trong một lần undo |
| Run | Cmd+Enter | Chạy snapshot theo ngôn ngữ chọn |
| Popup zoom | Cmd+ / Cmd− / Cmd0 | Chỉ nội dung panel đang focus; toolbar giữ cỡ |
| Terminal copy/paste/select all | Cmd+C/V/A | Sao chép/dán/chọn văn bản |
| Terminal interrupt | Ctrl+C vật lý | Gửi ETX cho foreground process của PTY |
| Settings/About/Quit | Menu ứng dụng | QAction có menu role rõ ràng; Settings dùng Cmd+, theo cấu hình |

Debug C++ preview hiện dialog giải thích giới hạn khi được gọi; không gửi tên LLDB vào transport GDB-MI. Python debug vẫn qua worker bdb và runtime đi kèm. Cần kiểm tra function keys/Fn và IME trong các ca QA mac.md.

## Runtime và dữ liệu

```mermaid
flowchart LR
  Finder --> GUI[MagIDE.app: PySide6]
  GUI --> Core[Rust core arm64]
  Core --> Python[CPython riêng trong Resources]
  Core --> Clang[Apple Clang qua xcrun]
  GUI --> PTY[POSIX PTY + controlling terminal]
  GUI --> Web[QtWebEngineProcess]
  GUI --> Data[Application Support / Caches]
  Core --> Work[Workspace tạm ngoài app]
```

Bundle chứa code/tài nguyên/runtime; không dùng làm vùng ghi. `PYTHONDONTWRITEBYTECODE` ngăn child Python tạo cache trong runtime đã ký. Tiến độ của đề mẫu thuộc `.app` dùng key theo vị trí tương đối trong bundle để giữ khi di chuyển app; đề ngoài app ghi sidecar khi thư mục cho phép, nếu chỉ đọc thì lưu vùng ứng dụng. Định dạng và problem key MGP giữ nguyên.

Finder không cần nạp `.zshrc`: `xcrun --find clang++` xác định compiler mặc định. Đường dẫn người dùng cấu hình được ưu tiên. Khi thiếu CLT, dialog Toolchain hướng dẫn `xcode-select --install`; không tự chạy trình cài.

Updater Mac chọn đúng DMG, giữ kiểm tra URL/size/SHA-256 hiện có, sau đó mở DMG bằng hệ thống. Không tự thay app đang chạy. Mỗi bản stable phải có asset Windows tương ứng để client Windows cũ vẫn nhận latest hợp lệ.

## Bằng chứng cần thu

Ảnh sáng/tối ở 100% và Retina, cửa sổ chính/popup/Settings, bản ghi bàn phím với IME tiếng Việt, VoiceOver và full screen/Spaces/nhiều màn hình. Lưu cùng commit/OS/chip và kết quả smoke bundle. Những ca native này còn chờ máy Mac; test giả lập platform trên Windows chỉ xác minh nhánh logic.

Xem [build và kế hoạch release](../macos-release.md) để biết lệnh chạy, giới hạn preview, điều kiện stable và rollback.
