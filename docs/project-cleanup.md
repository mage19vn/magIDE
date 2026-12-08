# Dọn và tách dự án — 2026-12-09

- Đối chiếu toàn bộ file Git bằng nội dung byte trước khi khôi phục `.git` về gốc.
- Chuyển `apps/bay_mo`, entrypoint, build/test, tài liệu và các bản đóng gói sang `../BayMo`.
- Gam giữ nguyên trong MagIDE; hai dự án không import mã của nhau.
- Xóa bản checkout trùng sau khi kiểm tra từng file và xác nhận không có file ngoài Git.
- Chỉ xóa `__pycache__` khi mọi file bên trong đều là `.pyc`.
- Giữ `.venv`, toolchain, Rust core, Python nhúng, license, updater và các đầu ra MagIDE hiện tại.
- Chuyển build/probe/log và các bản phát hành cũ sang `../MiniOnlineJudge-archive-2026-12-09`.
- File C++ cá nhân, yêu cầu UI cũ, ảnh tham chiếu và HTML preview được lưu trữ, không xóa.
- Giữ các test, fixture, tài liệu lịch sử và asset còn được tham chiếu; không suy luận “không dùng” chỉ từ tên file.

Manifest chi tiết nằm trong `../MiniOnlineJudge-archive-2026-12-09/cleanup-manifest.json`.
Bầy Mo giữ package `apps.bay_mo` để các import, đường dẫn asset và công cụ build vẫn hoạt động.
Bài kiểm tra/đóng gói Bầy Mo không còn yêu cầu file hoặc EXE lịch sử của MagIDE.

## Kiểm chứng

- 284 test đều qua: editor, updater, popup, thư viện đề, độ khó, MGJ/MGC, workspace, Gam/agent và Bầy Mo/vòng quay.
- Smoke test MagIDE, release smoke MagIDE và smoke test Bầy Mo đều qua.
- Xác minh hash Blockly, parse toàn bộ Python và kiểm tra hai ứng dụng không import nhau.
- Sau khi thay token test bằng giá trị giả rõ ràng, chạy lại 11 test Telegram: đều qua.
- Repository Bầy Mo: https://github.com/mage19vn/BayMo (riêng tư).
- Log chi tiết: `build/cleanup-validation/results.json`; chưa tạo bản cài hay phát hành phiên bản mới trong đợt dọn này.
