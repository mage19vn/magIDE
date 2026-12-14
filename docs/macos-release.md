# MagIDE cho macOS: build, kiểm thử và release

Ngày cập nhật: 12/12/2026. Mốc source: **0.13.1**. Trạng thái: **đã thêm mã port và pipeline preview; chưa build/chạy trên Mac trong phiên này**. Không có DMG đã xác nhận hoặc bản Mac công khai để tải từ thay đổi này.

## Phạm vi bản đầu

Apple Silicon **arm64**, baseline dự kiến **macOS 15.1+**, giữ PySide6 Widgets + Rust. M4 là máy nghiệm thu chính; Intel, universal2 và Rosetta chưa nằm trong cam kết. Baseline còn phải qua phép thử trên macOS tối thiểu, không suy ra từ Info.plist.

Thiết kế chi tiết: [thiết kế preview](design/macos-preview.md), [yêu cầu UX](../mac.md), [kế hoạch M4 ban đầu](design/macos-m4-plan.md).

| Tính năng | Cách triển khai trong source | Điều kiện xác nhận |
| --- | --- | --- |
| C++17 chạy/chấm | Dò Apple Clang qua `xcrun`, giữ compiler tùy chọn | Compile/run/chấm thực tế trên app đóng gói |
| Python chạy/chấm/debug | Runtime CPython arm64 riêng, không dùng executable GUI | Máy không cài Python; breakpoint, step, biến |
| Terminal | POSIX PTY có controlling TTY, shell riêng | zsh, Unicode, resize, Ctrl+C, đóng cây tiến trình |
| Blockly/Online | Tài nguyên offline và QtWebEngineProcess trong app | Smoke Blockly và form HTTP cục bộ, sandbox bật |
| Dữ liệu | QStandardPaths; tiến độ đề trong app/thư mục chỉ đọc lưu ngoài bundle | Chữ ký bundle còn hợp lệ sau khi dùng |
| Cập nhật | Chọn DMG Mac, kiểm tra SHA-256 rồi mở; người dùng thay app | Thử nâng cấp từ bản cài trước, giữ bản nháp/MGP |
| Debug C++ | Preview hiện thông báo giới hạn | LLDB-DAP chưa triển khai; bắt buộc trước stable theo kế hoạch M4 |

Apple Clang không cung cấp GNU `bits/stdc++.h`/PBDS. Dùng header C++ chuẩn hoặc cấu hình GNU GCC riêng. Preview không tự cài compiler, Homebrew hay debugger. Bộ chấm vẫn là chạy cục bộ với giới hạn thời gian/output; chưa bổ sung sandbox hoặc MLE.

## Build trên máy Mac Apple Silicon

Cần Git, Python 3.12 arm64, Rust và Xcode Command Line Tools. Chạy từ repository vừa checkout, tránh dùng virtualenv hoặc thư mục `build` của Windows.

```sh
xcode-select --install  # chỉ khi chưa có Command Line Tools
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-macos-build.txt
rustup target add aarch64-apple-darwin
cargo test --locked
cargo build --locked
QT_QPA_PLATFORM=cocoa python scripts/test_macos.py
python scripts/build_macos.py
python scripts/package_macos.py
```

Đầu ra: `dist/macos/MagIDE.app`, `MagIDE-0.13.1-macos-arm64.dmg`, file `.sha256`, `release-status.json`. Evidence nằm ở `build/macos/evidence`. Lần đóng gói tiếp theo cần thư mục output mới nếu DMG đã tồn tại.

Runtime được tải từ URL cụ thể và kiểm tra SHA-256 trong `config/macos-runtime.json`; build không tra “latest”. Runtime đã pin: CPython 3.12.16, distribution ngày 20261211. Có provenance và license đi kèm. Chỉ cập nhật pin sau khi kiểm tra nguồn, license, checksum và chạy lại toàn bộ smoke; không lấy checksum trực tiếp từ cùng download trong lúc build.

PyInstaller đóng GUI thành onedir `.app`; runtime chạy bài được chép riêng để giữ layout relocatable. Bước đóng gói kiểm tra kiến trúc mọi Mach-O, ký từ trong ra ngoài, chép app sang đường dẫn tiếng Việt, chạy smoke dưới PATH tối thiểu rồi xác minh lại chữ ký. Online smoke dùng server loopback, không đăng nhập/tạo bài nộp trên dịch vụ thật.

`macos-preview.yml` chạy trên runner `macos-15`, kiểm tra `platform.machine() == arm64`, upload DMG nội bộ và evidence. Có thể chạy thủ công ở GitHub Actions sau khi workflow có trên remote; phiên làm việc này chưa push hoặc chạy workflow. Workflow không tạo GitHub Release và không thay latest Windows.

## Ký Developer ID và notarization

DMG mặc định ký **ad-hoc**, chỉ dành cho nghiệm thu nội bộ. Nó chưa đáp ứng điều kiện phát hành công khai. Không hướng dẫn người dùng tắt Gatekeeper/SIP hoặc tắt sandbox WebEngine.

Trên máy phát hành, cài Developer ID Application certificate vào keychain và tạo profile `notarytool` theo tài khoản Apple của người phát hành. Không lưu certificate, mật khẩu hay API key trong repository. Sau khi build mới:

```sh
python scripts/package_macos.py \
  --app dist/macos/MagIDE.app \
  --identity 'Developer ID Application: YOUR ORGANIZATION (TEAMID)' \
  --notary-profile MagIDE-notary \
  --output dist/macos-notarized
```

Script lấy entitlements helper từ đúng wheel Qt đang pin, không áp quyền debugger lên toàn app. Quy trình: ký nested Mach-O/framework/app → verify → smoke bản di chuyển → tạo/ký DMG → submit và đợi `Accepted` → staple/validate → Gatekeeper assessment → checksum cuối. Nếu notarization thất bại, dừng và không đăng DMG. Xem kết quả `notarization.json`; dùng request ID để lấy log bằng `xcrun notarytool log` khi cần.

Script chỉ tạo DMG. Nếu muốn ZIP, phải notarize và staple app trước khi tạo ZIP; không suy ra ZIP đạt yêu cầu từ việc DMG đã notarize. Trước công bố cần thêm thử nghiệm tải DMG qua trình duyệt trên máy sạch có quarantine, vì assessment nội bộ không thay thế lần tải/cài thật.

## Kế hoạch release

Lịch là số ngày làm việc từ **D0 = có runner Mac và máy M4 nghiệm thu**. Đây là ước lượng, không phải ngày phát hành đã cam kết. Maintainer giữ quyết định phát hành; người phụ trách macOS thực hiện build/ký; QA lưu evidence theo commit.

| Mốc | Dự kiến | Công việc và đầu ra bắt buộc |
| --- | --- | --- |
| P0: xác nhận build | D0–D1 | Chạy workflow trên commit đã review; giải quyết lỗi wheel, Mach-O, runtime, WebEngine; lưu pip freeze/macOS/Rust/provenance |
| P1: preview nội bộ | D2–D3 | DMG ad-hoc chạy được trên M4; QA toàn bộ MAC-01… trong mac.md; biên bản lỗi, ảnh sáng/tối/Retina; ghi rõ thiếu debug C++ |
| P2: beta công khai | D4–D6 | Developer ID, notarization Accepted, thử máy sạch; thử nhóm nhỏ 3–5 người; prerelease riêng, không đặt latest |
| P3: hoàn thiện stable | D7–D10+ | LLDB-DAP: launch/breakpoint/step/stack/variables/stop; test GNU GCC/PBDS, bảo toàn dữ liệu, hồi quy Windows; gia hạn nếu debugger chưa đạt |
| P4: stable chung | Sau khi đủ gate | Chốt APP_VERSION dự kiến 0.14.0 cho cả hai nền tảng; build từ cùng commit, đủ bộ cài Windows + DMG Mac, checksum và notes trước publish |

Preview công khai nếu được chọn dùng tag riêng, ví dụ `v0.13.1-macos-preview.1`, giữ `prerelease=true`, không trở thành latest. Version hiển thị trong app và tên DMG vẫn là 0.13.1; ghi rõ commit và số preview trong release notes. Không tạo tag `v0.13.1` mới hoặc sửa asset Windows hiện hành. Stable chỉ bump version sau khi code freeze và đồng bộ tên asset/updater.

## Gate nghiệm thu

- [ ] Pipeline arm64 thành công; không có test bị skip được tính là đã xác nhận.
- [ ] Cài từ DMG trên M4 sạch không có Python/Rust; mở Finder với PATH mặc định.
- [ ] Máy baseline 15.1+ và macOS hiện hành; ghi chính xác OS/chip/RAM/commit, không ghi chung “Mac đã test”.
- [ ] C++17/Python: Run, Judge AC/WA/CE/RE/TLE/OLE, stdin Unicode, Stop và process cháu không còn chạy.
- [ ] Python debug: breakpoint, step, stack, locals, continue/stop; stable phải thêm các ca tương tự cho LLDB-DAP.
- [ ] Terminal zsh: controlling TTY, Ctrl+C ngắt chương trình, Cmd+C/V/A thao tác văn bản, resize, đóng app không để tiến trình tồn tại.
- [ ] Blockly offline, online clipboard/login fixture, giữ isolation; thử tải trang thật có sự đồng ý của người dùng, không tự nộp.
- [ ] Cmd+N/O/S/Z/F/J/B, Settings/About/Quit ở menu app, undo template, cửa sổ native, Retina và font tiếng Việt.
- [ ] Popup/Spaces/full screen, tháo màn hình, sáng/tối, Full Keyboard Access, VoiceOver; dữ liệu giữ khi đổi layout.
- [ ] MGC/MGJ/MGP từ Windows mở được trên Mac và ngược lại, phục hồi draft, progress đề mẫu không ghi vào app.
- [ ] Chữ ký còn hợp lệ sau phiên làm việc; Gatekeeper/notarization/staple đạt với DMG tải thực tế qua trình duyệt.
- [ ] Nâng cấp bằng DMG giữ cấu hình và bản nháp; Windows updater/installer/editor/terminal không hồi quy.

Mỗi lỗi chặn gồm bước tái hiện, expected/actual, log, ảnh, OS/chip và commit. Không phát hành stable khi có lỗi mất dữ liệu, startup, chữ ký, chạy/chấm sai hoặc còn thiếu debugger đã cam kết. Có thể phát hành preview với giới hạn ghi rõ và bằng chứng các luồng preview đạt.

## Rollout và rollback

Beta mở cho 3–5 người trước, theo dõi 48 giờ sau cài/nâng cấp: startup, crash, compiler discovery, kết quả chấm và phục hồi dữ liệu. Stable theo dõi thêm 72 giờ. Maintainer lưu DMG/bộ cài/checksum/evidence của phiên bản trước.

Nếu gặp lỗi mất dữ liệu hoặc chạy/chấm sai: dừng quảng bá và phát hành mới, gắn ghi chú lỗi trên release, chỉ dẫn tải lại bản trước; không xóa dữ liệu trong Application Support và không đổi schema trong đợt sửa khẩn. Updater chỉ nhận version tăng, nên phát hành bản vá có số cao hơn thay vì mong client tự downgrade. Với Mac người dùng thoát app và thay bằng DMG trước; giữ cấu hình/draft và chỉ phục hồi từ backup khi được yêu cầu. Không thay nội dung asset đã công bố dưới cùng tên/version.

## Mẫu release notes

```text
MagIDE <version> for macOS — <internal preview / beta / stable>
Commit: <sha>; tested: <OS + chip>; minimum verified macOS: <version>
Download: MagIDE-<version>-macos-arm64.dmg (Apple Silicon only)
SHA-256: <digest>; Developer ID: <team>; notarization: <request-id>
Install: mở DMG, kéo MagIDE.app vào Applications, mở Finder.
C++: cần Xcode Command Line Tools; GNU headers/PBDS cần compiler riêng.
Supported and verified: <liệt kê từ evidence>.
Known limitations: <debug C++ nếu preview; các lỗi còn mở>.
Update: thoát app, thay .app bằng DMG mới; dữ liệu nằm ngoài bundle.
```

Nguồn kỹ thuật đã đối chiếu: [PyInstaller macOS](https://pyinstaller.org/en/stable/feature-notes.html), [Qt WebEngine deployment](https://doc.qt.io/qtwebengine/qtwebengine-deploying.html), [runner GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [runtime pinned](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211), [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution).
