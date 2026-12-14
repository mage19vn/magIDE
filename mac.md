# MagIDE cho macOS — yêu cầu thiết kế và kế hoạch kiểm thử

> Cập nhật 12/12/2026: đã bổ sung mã port, build `.app`/DMG và workflow preview Apple Silicon. Chưa có kết quả chạy/ký trên Mac trong phiên triển khai này. Xem [thiết kế đã triển khai](docs/design/macos-preview.md) và [hướng dẫn build, gate nghiệm thu, kế hoạch release](docs/macos-release.md). Các yêu cầu QA dưới đây vẫn phải được kiểm chứng trên Mac thật.

Tài liệu bàn giao cho người thiết kế, người port ứng dụng và tester. Đây là yêu cầu cho bản macOS tương lai, không phải báo cáo tính năng đã chạy trên Mac. Đợt thay đổi hiện tại chỉ sửa UI popup của bản đang phát triển; chưa triển khai hoặc xác nhận bản macOS.

## 1. Mục tiêu và phạm vi

Giữ luồng viết code, chạy thử, đọc đề, chấm offline, soạn đề, Contest, Blockly và Online hiện có. Thiết kế phù hợp cách dùng cửa sổ/bàn phím của macOS, thay vì sao chép nguyên thanh cửa sổ Windows. Gam thuộc MagIDE; Bầy Mo là dự án riêng, không đưa vào phạm vi bản Mac này.

Phải xác nhận phiên bản macOS tối thiểu và kiến trúc phát hành trước khi chốt thiết kế. Lập ma trận Apple Silicon và Intel nếu dự kiến hỗ trợ cả hai; xác minh wheel Qt/Python, Rust target và công cụ debug cho từng kiến trúc. Không ghi hỗ trợ universal nếu chưa build và test thực tế.

## 2. Ngôn ngữ giao diện

- Dùng font hệ thống cho UI và font monospace có trên máy cho code; kiểm tra tiếng Việt, dấu tổ hợp, emoji trong dữ liệu, không phụ thuộc Segoe UI/Consolas.
- Giữ phân cấp hiện có: editor là vùng chính, khung công cụ phụ có tiêu đề rõ, thanh thao tác riêng, trạng thái nằm cạnh nội dung liên quan.
- Theme sáng/tối phải giữ màu code, thông báo, selection và focus dễ đọc. Xác định có theo appearance hệ thống hay theo cài đặt riêng; đổi theme không làm mất dữ liệu.
- Kiểm tra Retina và màn ngoài có scale khác nhau, vùng bấm, đường viền và icon SVG không mờ. Không dùng kích thước pixel vật lý làm kích thước UI.
- Tôn trọng Reduce Motion và Increase Contrast khi có thiết kế hiệu ứng. Tránh animation tự chạy trong các khung công cụ.

## 3. Cửa sổ chính và khung popup

Giữ các bố cục Nổi / Viết code / Giải bài / Soạn đề. Dữ liệu, undo, selection, tab đang chọn và tác vụ phải còn nguyên khi tách, ghim, thu hoặc mở lại khung.

### Thanh cửa sổ và hành vi

- Cửa sổ cấp ứng dụng dùng điều khiển hệ thống macOS; để dành không gian cho traffic lights, không vẽ thêm bộ nút Windows chồng lên.
- Không thêm nút hình vuông phóng to trong thanh công cụ popup. Full screen của cửa sổ hệ thống và đổi kích thước khung là hai hành vi cần phân biệt.
- Xác định rõ vai trò từng cửa sổ: cửa sổ chính, tool panel và hộp thoại modal. Kiểm tra Qt WindowType.Tool trên macOS thực tế, tránh panel biến mất ngoài ý muốn khi chuyển app.
- Toolbar popup giữ tên, mô tả khi đủ rộng, menu cỡ nội dung, menu kích thước/bố cục và hành động thu khung có nhãn truy cập.
- Gọn / Thoải mái / Đọc rộng là cửa sổ thường giới hạn trong màn hình khả dụng, không đưa ứng dụng sang Space full screen.
- Kéo cạnh/góc resize, kéo tiêu đề di chuyển. Xử lý safe area, menu bar, Dock, màn hình có notch và nhiều màn hình. Tháo màn ngoài phải thu hồi được mọi panel.
- Chốt và test quy tắc panel theo cửa sổ chính khi chuyển Space/full screen, Mission Control, ẩn app và kích hoạt lại. Panel không tự luôn nổi trên ứng dụng khác.
- Nút thu panel chỉ ẩn panel, không xóa dữ liệu hoặc dừng bài đang chạy. Đóng cửa sổ chính, đóng tài liệu và thoát app cần có hành vi riêng.

### Input / Output

- Input giữ dữ liệu stdin, bộ đếm dòng, sao chép và xóa có undo. Dán tiếng Việt, dòng rỗng, tab và newline phải giữ nội dung đúng.
- Output là chỉ đọc, có sao chép và tùy chọn ngắt dòng. Trạng thái chạy và lưu stdout ở chân khung, không cuộn mất theo output.
- Đổi ngắt dòng, font, theme hoặc kích thước không đổi stdout, không mất kết quả. Test chuỗi dài, lượng output lớn và chương trình còn đang stream.
- Vùng thao tác không tràn ở chiều rộng nhỏ; cuộn hai ngón không vô tình đổi cỡ chữ. Phím bổ trợ cho zoom phải được chốt rõ.

### Trang xem bài và công cụ khác

- Đề bài giữ tên, mã, độ khó, giới hạn, mục lục, đề/ví dụ/bài nộp và hành động nộp; tránh hai thanh tiêu đề lặp điều khiển cửa sổ.
- Mục lục đổi sang menu ở khung hẹp, ví dụ Input/Output xếp dọc. Copy ví dụ và dùng làm stdin vẫn thao tác được bằng bàn phím.
- Terminal, Debug và khung Chạy thử dùng cùng ngôn ngữ chrome, nhưng giữ nút chuyên môn như ngắt tiến trình/bước chạy ở vùng nội dung.
- Hộp thoại cài đặt, mở/lưu file, export và xác nhận cần xem xét dùng native dialog hoặc sheet theo cửa sổ sở hữu. Không làm panel khác khóa bàn phím ngoài phạm vi modal.
- Online/Blockly: kiểm tra WebEngine focus, clipboard, zoom, IME và cuộn trackpad; không đổi trang khi resize hoặc đổi Space.

## 4. Bàn phím, menu và accessibility

- Dùng shortcut theo nền tảng cho New/Open/Save/Copy/Paste/Undo/Find và Preferences/Quit. Ưu tiên QKeySequence.StandardKey nơi phù hợp; rà các Ctrl hardcode.
- Chốt phím Chạy, Dừng, Nộp và Terminal để không đụng shortcut hệ thống/IME. F11 không được coi là cách duy nhất vì hàng phím chức năng có thể cần Fn hoặc đã gán cho macOS.
- Chốt Command + / Command − / Command 0 cho cỡ nội dung. Escape thoát trạng thái tạm hoặc hủy dialog trước, không làm mất tab hoặc bài đang chạy.
- Menu ứng dụng nằm đúng vị trí macOS, có About / Preferences / Quit; tên lệnh và shortcut trong menu, tooltip, tài liệu phải khớp.
- Tab/Shift+Tab đi qua điều khiển theo thứ tự có ý nghĩa; Enter/Space kích hoạt, focus luôn nhìn thấy. Kiểm tra Full Keyboard Access.
- Test VoiceOver: tên panel, tên nút icon, trạng thái bật/tắt ngắt dòng, thông báo lỗi và trạng thái tác vụ. Không phát thông báo lại theo từng ký tự stdout/stream AI.
- Native drag, contextual menu, trackpad và chuột ngoài đều dùng được; không dùng hover làm cách duy nhất truy cập tính năng.

## 5. Công việc kỹ thuật cần đánh giá khi port

Các mục dưới đây là đầu việc để người triển khai xác minh, không phải yêu cầu tester tự sửa code.

| Khu vực | Việc cần làm | Điểm tham chiếu hiện tại |
| --- | --- | --- |
| Đóng gói | Pipeline build trên macOS, tạo .app, đặt resource/core đúng bundle; xác định DMG hoặc ZIP, ký và notarize nếu phát hành | scripts/build_portable.py hiện chặn nền tảng ngoài Windows; .github/workflows/windows-release.yml |
| Python/Qt | Xác nhận bản Python và các gói PySide6/WebEngine có binary đúng kiến trúc; giữ license và các resource offline | requirements.txt, scripts/build_embedded_python.py |
| Rust core | Build đúng target, bỏ phụ thuộc đuôi .exe trong đường dẫn; kiểm tra protocol Unicode, timeout và cancel/process tree trên macOS | apps/desktop/main.py, core_client.py, crates/core-cli/src/process_tree.rs |
| Toolchain | Phát hiện clang++/Python và đường dẫn người dùng chọn; không giả định g++/GDB Windows | apps/desktop/toolchains.py, debug_worker.py |
| Debug | Chốt debugger C++ được hỗ trợ, quyền attach và trải nghiệm khi thiếu debugger; không cam kết LLDB tương thích protocol GDB nếu chưa có adapter | apps/desktop/debug_worker.py, crates/core-cli/src/main.rs |
| Terminal | Kiểm chứng POSIX PTY, shell mặc định, resize/Unicode/cancel; pywinpty/ConPTY chỉ thuộc Windows | apps/desktop/terminal_backend.py, terminal_ui.py |
| Đường dẫn | Đúng Application Support/Caches, đường dẫn có dấu/khoảng trắng, symlink, khác biệt filesystem phân biệt hoa thường | preferences.py, recovery.py, package_io.py |
| WebEngine | Thu thập helper/framework/resource vào .app, kiểm tra code signing, isolation của phiên Online và asset Blockly offline | apps/desktop/online, apps/desktop/blockly |
| Updater | Thiết kế luồng cập nhật .app riêng; không gọi EXE/Inno Setup/PowerShell từ bản Mac; xác minh chữ ký và rollback | apps/desktop/updates.py, scripts/update_helper.py |
| Gam | Kiểm tra cửa sổ trong suốt, di chuyển theo màn hình, focus, click-through và thứ tự lớp cửa sổ trên macOS | apps/desktop/agent/widgets.py, motion.py |

Không coi việc mở được cửa sổ chính là đủ chứng minh bản port hoạt động. Không thay nền tảng của bản Windows để đáp ứng checklist Mac trong cùng đợt sửa popup này.

## 6. Ma trận kiểm thử bàn giao

Với mỗi build, ghi version/commit, macOS, chip, RAM, scale, theme, số màn hình và cấu hình bàn phím. Ghi rõ test với bản .app đã cài hay chạy từ source.

| Mã | Tình huống | Kết quả cần đạt |
| --- | --- | --- |
| MAC-01 | Mở .app lần đầu từ gói phát hành | Khởi động theo quy trình phân phối đã công bố; nếu lỗi có thông báo và log để chẩn đoán |
| MAC-02 | Mở riêng Input, Output, Đề bài, Terminal, Debug | Không có nút vuông phóng to trong chrome của ứng dụng; tên và hành động rõ |
| MAC-03 | Chọn ba kích thước, kéo resize, thu và mở lại | Không đổi Space/full screen; khung trong vùng khả dụng; dữ liệu và undo còn nguyên |
| MAC-04 | Tách/ghim và đổi bốn bố cục | Không nhân đôi widget, không mất stdin/stdout/tab, focus quay lại hợp lý |
| MAC-05 | Main full screen, chuyển Space, ẩn app, Mission Control | Panel theo quy tắc đã chốt, không nằm trên ứng dụng khác hoặc mất không lấy lại được |
| MAC-06 | Màn Retina + màn ngoài, tháo/cắm và đổi màn chính | Khung không kẹt ngoài màn; icon/chữ rõ, không mất vùng bấm |
| MAC-07 | Zoom 75–200%, Command +/-/0, trackpad | Chỉ popup đang dùng đổi cỡ; toolbar vẫn thao tác được; editor khác không bị đổi |
| MAC-08 | Input nhiều dòng/Unicode; xóa rồi undo | Nội dung khôi phục đúng; sao chép không sửa selection hoặc dữ liệu |
| MAC-09 | Output dài, streaming, wrap, copy, lưu | UI không khóa; byte stdout lưu đúng; trạng thái cuối và đường dẫn lưu rõ |
| MAC-10 | Đọc đề hẹp/rộng, mục lục, ví dụ, nộp bài | Không tràn ngang ngoài chủ đích; thao tác bàn phím/copy ví dụ đúng |
| MAC-11 | Chạy C++/Python, stdin/EOF, TLE, Stop | Compiler được phát hiện; tiến trình con kết thúc; có verdict/lỗi dễ hiểu |
| MAC-12 | Debug C++/Python và thiếu debugger | Breakpoint/step/stop đúng với backend công bố; thiếu công cụ có hướng dẫn |
| MAC-13 | Terminal, Unicode, resize và Ctrl+C | Phiên PTY còn đúng kích thước; ngắt tác vụ theo quy tắc shell; không crash |
| MAC-14 | Blockly offline, MGJ/MGC, export/import | Tài nguyên có trong bundle; kết quả/gói không phụ thuộc đường dẫn Windows |
| MAC-15 | Online và clipboard | Chọn đúng source, copy đúng; session theo lựa chọn; người dùng tự nộp |
| MAC-16 | Lưu/khôi phục với đường dẫn có dấu và khoảng trắng | Không mất dữ liệu sau đóng/mở hoặc khôi phục bản nháp |
| MAC-17 | VoiceOver, Full Keyboard Access, theme/contrast | Đọc đúng tên/trạng thái; focus không mất; không bị mắc kẹt trong popup |
| MAC-18 | Cập nhật, hủy cập nhật, lỗi mạng/chữ ký | Theo luồng Mac đã triển khai; bản cũ và dữ liệu còn dùng được |

## 7. Cách báo lỗi và tiêu chí nghiệm thu

Mỗi lỗi gồm mã test, môi trường, bước tái hiện, kết quả mong đợi/thực tế, ảnh hoặc video, log đã bỏ key/token, mức độ và tần suất. Phân biệt lỗi bản port với lỗi thiết kế đã chốt chưa phù hợp.

Chỉ nghiệm thu những kiến trúc/phiên bản macOS đã chạy thực tế. Không còn lỗi mất dữ liệu, crash, panel không lấy lại được hoặc tác vụ không dừng. Chốt giới hạn còn lại bằng ghi chú phát hành; test chưa chạy ghi Not tested, không đánh dấu Pass.
