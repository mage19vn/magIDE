# Báo cáo triển khai source macOS preview

Ngày: 12/12/2026. Máy thực hiện: Windows, Python trong `.venv`, Qt offscreen. Đây là báo cáo source/test logic, **không phải chứng nhận ứng dụng chạy trên macOS**.

## Đã thêm

- Thiết kế và runbook release: `docs/design/macos-preview.md`, `docs/macos-release.md`.
- Native dialog flags/menu roles, font Mac, Cmd clipboard và Control vật lý cho PTY.
- Resolver dùng chung cho Python riêng và Apple Clang qua xcrun; hướng dẫn compiler, thông báo giới hạn debug C++ preview.
- Tiến độ đề trong signed bundle lưu ra Application Support; xử lý cả symlink giữa Frameworks và Resources.
- Launcher PTY nhận controlling terminal trước exec shell; tìm login shell và thu dọn foreground/background jobs.
- Spec arm64, runtime có URL/SHA-256 pin, icon ICNS, license/provenance, ký inside-out, DMG, notarization/staple/checksum.
- Verifier chép app sang đường dẫn Unicode, PATH tối thiểu, chạy Python/C++17/debug Python/TLE/cancel, smoke GUI/terminal/Blockly/Online fixture rồi verify chữ ký.
- Workflow preview macOS arm64 upload artifact/evidence; Windows CI chạy thêm test port.

## Kết quả kiểm tra tại máy hiện tại

| Bộ kiểm tra | Kết quả |
| --- | --- |
| `scripts/test_macos.py` | 12 passed, 2 skipped: PTY thật cần macOS/Linux |
| `scripts/test_updates.py` | 30 passed |
| `scripts/test_toolchains.py` | 4 passed, gồm chạy C++ qua core |
| `scripts/test_submission_progress.py` | 11 passed |
| `scripts/test_popup_controls.py` | 14 passed |
| `scripts/test_ui_config.py` | 13 passed |
| `scripts/test_editor.py` | 48 passed |
| `scripts/test_terminal.py` | 4 passed, 1 failed: không nhận KeyboardInterrupt khi Python sleep trong Windows ConPTY |
| Python/spec syntax và CLI `--help` | Passed |

Test terminal lỗi đã được chạy riêng và tái hiện với **hàm `TerminalView.keyPressEvent` gốc lấy từ HEAD**, nạp vào cùng test bằng AST, không sửa file source để đối chiếu. Nó cũng lỗi ở cùng assertion `KeyboardInterrupt`. Điều này xác nhận lỗi vẫn xảy ra với handler gốc trong môi trường này; không chứng minh mọi nguyên nhân nền tảng đã được xác định. Không sửa hoặc skip ca Windows đó để báo pipeline xanh.

## Chưa kiểm chứng

Build `.app`/DMG chưa chạy vì máy hiện tại không phải macOS. Chưa chạy GitHub Actions, Developer ID, notarization, Gatekeeper, kiểm thử M4, native WebEngine hoặc hai ca PTY POSIX. Các chức năng này được đưa vào pipeline/runbook để thực hiện trên Mac, không tính là passed dựa trên test mock ở Windows. Workflow YAML đã được rà soát nhưng chưa parse bằng actionlint hoặc chạy trên Actions.

LLDB-DAP chưa triển khai. Preview chặn thao tác debug C++ bằng thông báo; stable trong kế hoạch yêu cầu hoàn tất backend này và QA các lệnh debug. Chưa bổ sung phát hiện GNU GCC tự động; đường dẫn compiler riêng có thể cấu hình thủ công.

Workspace đã có sẵn `image.png`, kế hoạch `docs/design/macos-m4-plan.md` chưa tracked và hai file `examples/contests/demo-2027/*` báo thiếu/không có quyền truy cập khi kiểm tra Git. Các mục này không bị sửa hoặc phục hồi trong công việc port. Pipeline Mac phải chạy từ checkout đầy đủ và validator catalog không bỏ qua lỗi thiếu đề.

## Bước tiếp theo để có bản tải được

Đưa các thay đổi đã review lên repository và chạy **macOS Apple Silicon preview**. Giải quyết lỗi native thực tế nếu có, lưu evidence; sau đó nghiệm thu trên M4 theo `mac.md`. Chỉ ký Developer ID/notarize và phát hành beta/stable khi đạt các gate trong runbook. Phiên này chưa tạo tag, push commit hoặc công bố release.
