# Cài đặt và cập nhật MagIDE trên Windows

Từ **0.8.0**, MagIDE hỗ trợ bộ cài Windows x64 và cập nhật từ GitHub Releases của
[`mage19vn/magIDE`](https://github.com/mage19vn/magIDE/releases).

[Tải bộ cài MagIDE 0.13.0 cho Windows x64](https://github.com/mage19vn/magIDE/releases/download/v0.13.0/MagIDE-Setup-0.13.0-windows-x64.exe)
hoặc mở [trang phát hành](https://github.com/mage19vn/magIDE/releases/tag/v0.13.0)
để xem ghi chú và checksum. Bản 0.13.0 thêm bố cục Sublime/Tự do, theme có preview,
tiến độ nộp đi kèm gói đề, highlight chi tiết và Ctrl+J chèn code mẫu đã lưu.

## Dành cho người dùng

1. Cài bản đầu bằng `MagIDE-Setup-0.13.0-windows-x64.exe`.
   Bộ cài mặc định dùng `%LOCALAPPDATA%\Programs\MagIDE`, không yêu cầu quyền quản trị.
2. Sau khi mở khoảng 8 giây, MagIDE kiểm tra bản ổn định mới; sau đó kiểm tra mỗi 6 giờ.
   Có thể tắt tại **Trợ giúp → Tự kiểm tra phiên bản mới**.
3. **Trợ giúp → Kiểm tra cập nhật…** kiểm tra theo yêu cầu.
4. Khi có bản mới, nhấn **Update**. App tải nền, hiện tiến độ, xác minh dung lượng và
   SHA-256, rồi dùng luồng lưu/đóng hiện tại trước khi chạy bộ cài. Bộ cài hiện tiến độ
   nâng cấp và mở lại MagIDE sau khi hoàn tất. Không tự khởi động lại Windows.
5. **Để sau / Hủy** dừng lượt kiểm tra hoặc tải. Khi đang chạy/chấm/sinh test hoặc Gam
   đang làm việc, app giữ gói đã tải và yêu cầu kết thúc tác vụ rồi nhấn Update lại.
   Nếu hủy lưu/đóng cửa sổ, bộ cài chưa được chạy.

Cài đặt editor, Gam và bản nháp tiếp tục dùng hồ sơ `Mage/MagIDE-PySide6` hiện tại.
Bộ cài và gỡ cài đặt không xóa hồ sơ này hay các tệp bài làm bên ngoài thư mục cài.
Không đặt bài làm trong thư mục ứng dụng.

Các bản **0.7.2 trở về trước chưa có updater**: cần cài bộ cài mới một lần. Những lần
sau mới dùng nút Update. Bản chạy bằng `python run.py` chỉ kiểm tra/thông báo phiên bản;
không tự sửa mã nguồn hoặc môi trường Python. Bản portable 0.8.0 cũng có updater; khi
cập nhật sẽ chuyển sang bản cài theo tài khoản, còn thư mục portable cũ giữ nguyên.

## Tạo bộ cài ở máy phát triển

Cần Windows x64, Python 3.12 x64, Rust và Inno Setup 6/7 có compiler `ISCC.exe`.

```powershell
.\dev.cmd release
.\dev.cmd installer
```

Kết quả: `dist/installer/MagIDE-Setup-0.12.0-windows-x64.exe` và `.exe.sha256`.
Nếu compiler không ở vị trí chuẩn, đặt `MAGIDE_ISCC` hoặc truyền `--iscc`:

```powershell
.\.venv\Scripts\python.exe scripts/build_installer.py --iscc 'C:\Tools\Inno Setup\ISCC.exe'
```

Với bundle tạo ở vị trí khác:

```powershell
.\.venv\Scripts\python.exe scripts/build_installer.py --source dist/MagIDE-0.12.0/MagIDE
```

`scripts/build_portable.py` build riêng `MagIDEUpdater.exe` trước khi đóng gói UI.
Trước khi cài, app sao chép updater vào thư mục cache của lượt tải. Updater chạy bên
ngoài thư mục ứng dụng, đợi PID cũ thoát, kiểm tra lại SHA-256 rồi mới gọi installer;
vì vậy tiến trình updater không khóa Python/Qt/EXE đang được thay thế.

AppId của bộ cài nằm cố định trong `installer/MagIDE.iss`; **không đổi AppId giữa các
bản phát hành**. `UsePreviousAppDir` giúp nâng cấp vào đúng vị trí người dùng từng chọn.

## Phát hành qua GitHub

Workflow: [`.github/workflows/windows-release.yml`](../.github/workflows/windows-release.yml).
Thư mục hiện tại cần được đưa vào repo GitHub nêu trên, bao gồm workflow và tài nguyên
offline; không đưa `dist`, `build`, `.venv` hoặc dữ liệu cá nhân/API key lên repo.

1. Tăng `APP_VERSION` trong `apps/desktop/version.py`, ví dụ `0.12.0`.
2. Commit và push mã nguồn lên `mage19vn/magIDE`.
3. Tạo/push tag khớp chính xác, ví dụ:

   ```powershell
   git tag v0.12.0
   git push origin v0.12.0
   ```

4. GitHub Actions kiểm tra phiên bản, chạy kiểm thử updater/editor, đóng gói, cài hai
   lần vào cùng thư mục để thử nâng cấp, chạy smoke bản cài và thử gỡ cài đặt. Sau đó,
   `scripts/test_installer.py` kiểm chứng updater EXE và mở lại app bằng bộ cài có
   AppId test riêng; log/JSON nằm trong artifact **MagIDE-installer-test-evidence**.
   Chỉ khi các bước thành công, workflow tải bộ cài/checksum lên **draft release**.
5. Kiểm tra draft, sửa ghi chú rồi **Publish release**, đánh dấu bản ổn định là Latest.
   Repo/release cần công khai để người dùng tải mà không phải nhập GitHub token.

Cũng có thể chạy **Actions → Windows installer → Run workflow** để lấy artifact
kiểm thử; chạy thủ công không tạo release. Khi chạy lại một tag đã có draft, tải
artifact mới rồi cập nhật draft thủ công; workflow không ghi đè bản phát hành cũ.

Tên asset bắt buộc: `MagIDE-Setup-<APP_VERSION>-windows-x64.exe`. App chỉ đọc stable
release mới hơn phiên bản đang chạy, không nhận draft/prerelease hoặc ZIP mã nguồn.
SHA-256 lấy từ trường `digest` của asset GitHub; asset thiếu digest bị từ chối cho
đến khi GitHub cung cấp giá trị. `.exe.sha256` phục vụ kiểm tra thủ công.

Nguồn tham khảo: [GitHub release assets API](https://docs.github.com/en/rest/releases/assets),
[tham số bộ cài Inno Setup](https://jrsoftware.org/ishelp/topic_setupcmdline.htm).

## Lỗi và kiểm chứng

- Mất mạng, bị giới hạn API, sai URL, sai hash, tải thiếu hoặc hết chỗ đĩa: báo lỗi,
  giữ app đang mở và cho tải lại. Không chạy tệp `.part`.
- Không lưu được bản nháp hoặc không khởi chạy được helper: hủy cập nhật và giữ cửa sổ.
- Updater đợi tối đa 120 giây cho app cũ thoát. Không cưỡng bức đóng phiên MagIDE khác.
- Nếu installer trả lỗi, helper hiện thông báo kèm đường dẫn log; mở lại MagIDE để
  thử lại. Đây không phải cơ chế rollback toàn bộ ứng dụng sau lỗi hệ thống/installer.
- Log từng lượt ở thư mục `update-*` trong cache Qt của MagIDE: `updater.log`, `setup.log`.
  Các tệp cache/log cũ có thể xóa khi không còn tiến trình cập nhật đang chạy.
- Bộ cài hiện chưa cấu hình chứng thư Authenticode. SHA-256 kiểm tra tính toàn vẹn
  theo metadata GitHub qua HTTPS, không thay thế chữ ký nhà phát hành.

Kiểm thử cục bộ không gọi GitHub hay chạy installer thật:

```powershell
.\dev.cmd update-test
.\dev.cmd editor-test
.\dev.cmd ui-test
```

`scripts/test_updates.py` dùng QNetworkReply mô phỏng với tín hiệu Qt thật, kiểm tra
metadata/redirect/stream/hash/hủy/timeout/lỗi đĩa và bàn giao updater qua luồng đóng app.
Trên Windows có thêm kiểm tra chờ PID bằng API hệ thống thật.

Kiểm thử installer/updater thật sau khi build bundle và có Inno Setup:

```powershell
.\.venv\Scripts\python.exe scripts/test_installer.py --source dist/MagIDE
```

Script compile bộ cài từ `installer/MagIDE.iss` với AppId riêng, cài vào thư mục mới
trong `build`, chạy UI/core smoke, sửa core để kiểm tra thay thế tệp, rồi gọi
**MagIDEUpdater.exe đã đóng gói**. Nó đợi PID test thoát, cài lại và mở app bằng
`--smoke-test --smoke-report`, sau đó gỡ cài và kiểm tra tệp bài làm bên ngoài còn
nguyên. App dùng hồ sơ smoke sẵn có, không mở workspace thật. Log/JSON được giữ tại
`build/installer-smoke-*`; test installer không được đưa vào `dist/installer`.

Đây là cài lại cùng phiên bản để kiểm tra bàn giao helper, thay tệp và mở lại.
Kiểm thử bản nháp/cài đặt của editor nằm trong `test_updates.py`/`test_editor.py`;
nâng qua hai release GitHub khác phiên bản vẫn cần kiểm chứng sau khi phát hành.
