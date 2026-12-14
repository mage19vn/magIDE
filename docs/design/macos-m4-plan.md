# Kế hoạch MagIDE cho Mac Apple M4

Ngày lập: 12/12/2026. Trạng thái: **chỉ lập kế hoạch, chưa triển khai hoặc kiểm thử trên Mac**.

Mốc tham chiếu: MagIDE 0.13.1. Tài liệu này bổ sung kế hoạch kỹ thuật và hướng dẫn thực hiện cho [yêu cầu thiết kế macOS](../../mac.md). Những tên script, spec và workflow ghi là “dự kiến” bên dưới chưa phải công cụ đã có trong repository.

## 1. Kết quả cần đạt

Tạo ứng dụng MagIDE chạy native trên Mac M4, cài bằng DMG và mở từ Finder. Giữ định dạng đề MGC/MGJ, cấu hình theme, template code và file tiến độ MGP tương thích với Windows. Không viết lại ứng dụng bằng Electron hoặc Swift.

Chia hai mốc để tránh coi một bản mở được cửa sổ là bản port hoàn tất:

- **Preview nội bộ:** mở được app arm64; soạn code, đọc đề, chạy/chấm C++ và Python, terminal, Blockly, Online, theme và lưu dữ liệu hoạt động. Tính năng chưa hoàn tất phải được thể hiện rõ; C++ debugger có thể chưa bật ở mốc này.
- **Bản ổn định:** thêm đầy đủ debugger C++, kiểm thử trên M4 thật, ký Developer ID, notarization, hướng dẫn compiler, cập nhật phù hợp macOS và kiểm tra hồi quy Windows.

Kiến trúc đầu tiên chỉ phát hành **arm64** cho Apple Silicon, Rust target `aarch64-apple-darwin`. Chưa đưa Intel, universal2 hay Rosetta vào cam kết hỗ trợ.

Đề xuất macOS tối thiểu **15.1**, nhưng đây là giả định cần xác minh ở bước 0. Phiên bản cuối cùng phải thỏa mãn đồng thời yêu cầu của mẫu Mac M4 thực tế, Python, Qt wheels, SDK và mọi binary đi kèm. Nếu bất kỳ thành phần nào cần phiên bản cao hơn, nâng baseline và ghi rõ trên trang tải.

## 2. Quyết định công nghệ

| Thành phần | Lựa chọn đề xuất | Lý do và điều kiện chốt |
| --- | --- | --- |
| Giao diện | Python + PySide6 Widgets hiện có | Dùng lại editor, layout, đề, cài đặt và logic ứng dụng |
| Python phát triển | CPython 3.12 arm64 | Phải xác nhận bộ wheel thực tế; chốt patch version sau spike |
| Qt/WebEngine | Bộ PySide6 tương thích, cùng release đã kiểm thử | Kiểm tra tên package, dependency và wheel macOS; không giả định requirements Windows cài được nguyên trạng |
| Core | Rust, `aarch64-apple-darwin` | Dùng lại giao thức JSON-line và core hiện tại |
| Đóng gói | PyInstaller, `.app` windowed theo kiểu onedir | Tạo spec riêng cho Mac; kiểm tra bundle có WebEngine và runtime đầy đủ |
| Python chạy bài | Runtime CPython arm64 độc lập, relocatable, đóng cùng app | Chạy bài Python và helper debug khi máy người dùng không cài Python |
| C++ mặc định | Apple Clang, C++17 | Tìm bằng `xcrun`, yêu cầu Xcode Command Line Tools |
| C++ GNU tùy chọn | Homebrew GCC native arm64 | Dành cho `bits/stdc++.h`, PBDS và đặc tính GNU; cần kiểm thử riêng |
| Debug Python | `bdb` và worker hiện có | Kiểm tra subprocess, đường dẫn và sự kiện trên macOS |
| Debug C++ | LLDB qua Debug Adapter Protocol | Viết adapter về sự kiện debug hiện tại; không thay tên `gdb` thành `lldb` |
| Terminal | PTY POSIX hiện có + shell người dùng | Kiểm thử zsh, resize, Unicode và quản lý tiến trình |
| Lưu trữ | QStandardPaths + sidecar MGP khi thư mục đề ghi được | Không ghi config, log hoặc tiến độ vào `.app` |
| Phân phối | DMG có `.app`, Developer ID, hardened runtime, notarization | Preview cục bộ có thể ký ad-hoc; bản công khai phải đi hết quy trình tin cậy |
| CI | GitHub Actions runner macOS arm64 + kiểm thử M4 thủ công | Runner arm64 không thay thế việc thử trên phần cứng M4 |
| Cập nhật đầu tiên | Tải DMG đúng nền tảng, người dùng thay app | Chưa tự thay bundle đang chạy; updater tự động là hạng mục sau |

PyInstaller hỗ trợ lựa chọn kiến trúc và ký ứng dụng macOS; cần kiểm tra toàn bộ dependency native cùng kiến trúc, không chỉ binary chính. Xem [ghi chú nền tảng PyInstaller](https://pyinstaller.org/en/stable/feature-notes.html).

## 3. Kiểm kê source và phần phải thay đổi

| Khu vực hiện có | Nhận định từ source | Công việc cho Mac |
| --- | --- | --- |
| `apps/desktop/main.py` | Đã chọn tên core không có `.exe` khi ngoài Windows | Đưa core vào bundle, chỉ định đường dẫn build có target khi chạy dev |
| `apps/desktop/terminal_backend.py` | Đã có `pty.openpty`, resize POSIX và kill process group | Dùng lại; kiểm thử controlling TTY, zsh, EOF, Ctrl+C và thu dọn con |
| `crates/core-cli/src/process_tree.rs` | Đã có nhánh Unix tạo/kill process group | Kiểm tra TLE/Stop/process cháu thực tế trên macOS |
| `apps/desktop/toolchains.py` | Discovery chủ yếu theo Windows/MinGW và PATH | Thêm discovery Apple Clang, Python đi kèm và GCC tùy chọn |
| `apps/desktop/dialogs.py` | Có mặc định bundled `python/python.exe` | Chuyển sang resolver theo nền tảng; không dùng frozen GUI executable làm Python chạy bài |
| `apps/desktop/debug_worker.py` | C++ debug đang theo GDB-MI, Python theo bdb | Tách transport/backend để thêm LLDB-DAP, giữ Python debugger |
| `crates/core-cli/src/runner.rs` | Truyền toolchain và cấu hình helper debug | Truyền loại debugger và đường dẫn helper rõ ràng; giữ tương thích giao thức |
| `apps/desktop/window_controls.py` | Có thanh cửa sổ tùy biến | Dùng controls macOS, kiểm tra dialog, focus, Dock và full screen |
| `apps/desktop/preferences.py` | Mặc định font mang đặc điểm Windows | Dùng font hệ thống và monospace thực sự có trên Mac |
| `apps/desktop/submission_progress.py` | Sidecar hiện ở `package.parent / magide-progress.mgp` | Thêm vị trí ghi thay thế cho đề trong bundle hoặc thư mục chỉ đọc |
| `apps/desktop/updates.py` | Chọn installer Windows và chạy helper `.exe` | Tách chọn asset theo nền tảng; Mac dùng luồng DMG riêng |
| `scripts/build_portable.py` | Chặn ngoài Windows; đóng gói `.exe`, winpty | Giữ pipeline Windows, tạo pipeline Mac riêng |
| `scripts/build_embedded_python.py` | Đóng runtime Python theo cấu trúc Windows | Tạo cách chuẩn bị runtime Mac độc lập |
| `scripts/test_terminal.py` | Test backend hiện bị giới hạn Windows | Thêm test POSIX; không lấy việc test bị skip làm bằng chứng hỗ trợ |

Đây là kết quả đọc source, chưa phải xác nhận các nhánh POSIX đã chạy đúng trên macOS.

## 4. Thiết kế chi tiết

### 4.1. Bundle và runtime

Cấu trúc mục tiêu, vị trí chính xác sẽ được chốt sau spike PyInstaller:

```text
MagIDE.app/
  Contents/
    Info.plist
    MacOS/             executable khởi động GUI
    Frameworks/        Qt, Python và thư viện native theo spec
    Helpers/           core/helper/runtime executable theo layout đã kiểm chứng
    Resources/         UI, assets, Blockly, examples, licenses, docs, stdlib
```

Không áp cấu trúc Windows vào Mac. Spec phải bảo đảm executable/helper, framework và thư viện có đường dẫn nạp hợp lệ sau khi di chuyển app sang máy khác. Kiểm tra bằng `file`, `lipo`, `otool`, và chạy trên máy không có môi trường phát triển.

Runtime Python chạy bài là thành phần riêng với Python nhúng để chạy GUI của PyInstaller. `sys.executable` trong app đóng gói không mặc nhiên là trình thông dịch có thể chạy `student.py`.

Ứng viên runtime là bản `install_only` CPython arm64 của python-build-standalone. Bước thử nghiệm phải xác nhận relocation, stdlib, extension modules cần thiết, subprocess, SSL nếu sử dụng và quyền ký lại. Pin bản phát hành, URL artifact, SHA-256 và license; không tải “latest” khi build release. Tham khảo [định dạng distributions của dự án](https://gregoryszorc.com/docs/python-build-standalone/main/distributions.html).

Đặt resolver runtime dùng chung cho runner, debugger và Blockly. Tôn trọng đường dẫn người dùng đã cấu hình; mặc định dùng runtime kèm app. Không phụ thuộc Python tại `/usr/bin` hoặc virtualenv của người build.

### 4.2. Compiler và môi trường Finder

Thứ tự chọn compiler: cấu hình rõ ràng của người dùng → biến môi trường được hỗ trợ → discovery hệ thống. Finder thường không có PATH giống shell, nên discovery không chỉ dựa vào `.zshrc`.

- Apple Clang: dùng `xcrun --find clang++`, xác minh executable bằng `--version` và một bài compile/run C++17 nhỏ.
- Nếu thiếu Command Line Tools, hiện hướng dẫn `xcode-select --install`; ứng dụng không tự chạy cài đặt hệ thống.
- `/usr/bin/g++` có thể là Apple Clang; không dùng tên file để kết luận đó là GNU GCC.
- Profile GNU: tìm `brew`, lấy prefix bằng lệnh của brew, tìm `g++-*` theo phiên bản số và xác nhận `--version`. Không cố định duy nhất `/opt/homebrew` và không sắp xếp phiên bản bằng chuỗi.
- Có thể hướng dẫn người dùng tự chạy `brew install gcc` khi cần GNU C++. Không đóng gói một MinGW Windows vào app Mac.
- Kiểm thử cả `bits/stdc++.h` và PBDS với profile GNU. Không thêm header giả để tuyên bố tương thích toàn bộ GNU trên Apple Clang.
- Đường dẫn có dấu cách/tiếng Việt truyền bằng danh sách argument, không ghép shell command.

Mức giới hạn bộ nhớ/thời gian và kết quả chấm phải được đo lại. Process group phục vụ hủy tiến trình, không phải sandbox bảo mật hoặc bằng chứng rằng MLE giống Windows.

### 4.3. Debugger

Định nghĩa lớp adapter có cùng sự kiện UI: started, stopped, breakpoint, stack, variables, output, exited, error. Đọc giao thức hiện tại trước khi chốt schema để tránh làm hỏng Windows.

Python dùng worker bdb hiện tại với runtime đi kèm. C++ dùng LLDB-DAP: kiểm tra `xcrun --find lldb-dap`, sau đó đường dẫn cấu hình hoặc LLVM đã cài. Không giả định mọi bản Command Line Tools đều chứa adapter này. Nếu thiếu, cung cấp hướng dẫn cài công cụ phù hợp; bản ổn định chỉ bật debugger khi probe thành công.

Adapter phải xử lý handshake, launch, breakpoint trước khi run, continue, step in/over/out, stack, biến, stderr, thoát bất thường và stop. Đánh giá debug executable do app biên dịch dưới quyền cùng người dùng; không yêu cầu tắt SIP hoặc cấp `get-task-allow` hàng loạt cho app phát hành. Xem [tài liệu LLDB-DAP](https://lldb.llvm.org/use/lldbdap.html).

### 4.4. Dữ liệu, phiên làm việc và tiến độ học sinh

- Giữ định dạng MGC/MGJ và `progress_key` ổn định giữa Windows và Mac.
- Đề ngoài app trong thư mục ghi được tiếp tục dùng sidecar MGP cạnh gói đề để chuyển máy/gửi giáo viên. Lịch sử không lưu code; AC vẫn được giữ qua các phiên.
- Đề mẫu nằm trong `.app` ánh xạ tiến độ về Application Support theo định danh gói/bài, không theo đường dẫn cài app.
- Đề ngoài app nhưng thư mục chỉ đọc: lưu dự phòng vào vùng dữ liệu ứng dụng, hiển thị vị trí thực và cho xuất tiến độ. Không báo đã lưu khi ghi thất bại.
- Config, theme, template, recovery, cookies, cache và file tạm dùng QStandardPaths tương ứng. Giữ tổ chức QSettings `Mage` và tên ứng dụng `MagIDE-PySide6`, trừ khi có migration riêng.
- Chỉ thực thi/chấm từ workspace tạm ghi được; không tạo executable trong tài nguyên bundle hoặc DMG.
- Kiểm tra phục hồi phiên: mở lại cùng bài phải dùng lại trang code đã tồn tại, giữ bản sửa chưa lưu và không tạo tab trùng.
- Khi import/export dữ liệu, kiểm tra dấu tiếng Việt, Unicode normalization, phân biệt hoa thường và đường dẫn qua symlink.

Phải kiểm tra tính toàn vẹn chữ ký `.app` trước và sau một phiên sử dụng đầy đủ để phát hiện ghi nhầm vào bundle.

### 4.5. Giao diện và phím tắt

Áp dụng các tiêu chí trong [mac.md](../../mac.md), đồng thời giữ các tính năng mới của 0.13.x:

- Layout Sublime/Free: đề và code riêng trang; kéo tab chia vùng; input/output bên phải; terminal mặc định ẩn.
- Theme preset, preview màu, import config, hướng dẫn AI trong config, tô đậm syntax và các nhóm highlight mở rộng.
- Dùng system font cho UI, chọn monospace thực sự có trên máy; kiểm tra tiếng Việt và Retina.
- Ưu tiên Qt StandardKey cho thao tác chuẩn; kiểm tra mapping Ctrl/Meta thực tế trước khi sửa.
- Dự kiến `Cmd+B` bật/tắt sidebar và `Cmd+J` chèn template, có hiển thị trong menu/cài đặt. Chèn template phải giữ chọn ngôn ngữ và một lần undo.
- Terminal vẫn cần `Ctrl+C` gửi interrupt; không đổi toàn bộ Ctrl thành Cmd bằng thay thế chuỗi.
- Kiểm tra menu ứng dụng, Quit, Settings, cửa sổ con, traffic lights, full screen, Spaces, nhiều màn hình và VoiceOver.

### 4.6. WebEngine và ký số

QtWebEngineProcess, resources, locales và plugin cần được đóng gói đủ. Helper có yêu cầu entitlements riêng; dùng file và hướng dẫn đi kèm đúng phiên bản Qt đã pin, không chép bộ entitlement tùy ý từ phiên bản khác. Xem [Qt WebEngine deployment](https://doc.qt.io/qtwebengine/qtwebengine-deploying.html).

Quy trình dự kiến: hoàn tất bundle → kiểm tra dependency → ký các Mach-O/framework/helper từ trong ra ngoài → ký app ngoài cùng với hardened runtime → kiểm tra chữ ký → tạo/ký DMG → gửi notarization → chờ Accepted → staple/validate DMG → thử tải/cài thực tế.

Không dùng `codesign --deep` để thay cho việc ký đúng các thành phần bên trong; có thể dùng nó trong bước xác minh. Không mặc định tắt Chromium sandbox, Gatekeeper hoặc SIP để làm app chạy. Entitlement phải được xác định bằng lỗi và nhu cầu thực tế của từng executable.

Nếu phát hành thêm ZIP chứa `.app`, cần quy trình notarize/staple app tương ứng trước khi tạo ZIP cuối. Không suy ra rằng notarize DMG tự làm mọi bản ZIP khác đạt yêu cầu. Hướng dẫn gốc: [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) và [tùy chỉnh workflow](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow).

### 4.7. Release và cập nhật

Asset đề xuất: `MagIDE-<version>-macos-arm64.dmg`, kèm checksum và release notes ghi phiên bản macOS tối thiểu, yêu cầu compiler và giới hạn debugger nếu là preview.

Updater Windows hiện tìm installer Windows trong latest release. Vì vậy **không đăng một release ổn định chỉ có DMG làm latest** khi client Windows chưa xử lý được tình huống đó.

Chọn một trong hai đường triển khai:

1. Preview Mac dùng prerelease riêng, không thay latest stable của Windows.
2. Release ổn định dùng chung tag, chuẩn bị đủ asset Windows và Mac trong draft rồi mới publish; parser chọn đúng nền tảng. Nếu cần lịch phát hành độc lập, thiết kế channel/endpoint riêng trước.

Bản Mac đầu tiên thông báo phiên bản mới, kiểm tra nguồn tải tin cậy và tải DMG; người dùng thoát app rồi thay ứng dụng. Giữ nguyên dữ liệu trong Application Support. Tự cập nhật bằng Sparkle hoặc cơ chế khác chỉ được lên hạng mục riêng sau khi đánh giá tích hợp Python/Qt, chữ ký feed, rollback và app đang chạy.

## 5. Các bước thực hiện và điều kiện hoàn tất

Ước lượng ban đầu: **18–30 ngày công** cho một người nắm source, chưa tính chờ tài khoản/chứng chỉ, máy kiểm thử hoặc vấn đề dependency. Đo lại sau bước 0; các khoảng dưới đây không phải cam kết ngày phát hành.

| Bước | Công việc và file dự kiến | Đầu ra / điều kiện chuyển bước | Ước lượng |
| --- | --- | --- | --- |
| 0. Chốt khả thi | Kiểm tra Mac M4, OS, Python/Qt wheels, Rust target, WebEngine, runtime standalone, LLDB-DAP | Có bộ version pin và demo GUI + WebEngine + core arm64; ghi blocker rõ ràng | 2–3 ngày |
| 1. Chạy source | Toolchain resolver, defaults, đường dẫn core/runtime; dự kiến thêm `scripts/doctor_macos.py` | Run/chấm C++/Python từ source; mở app từ Finder không phụ thuộc PATH shell | 2–3 ngày |
| 2. Dữ liệu và UI | QStandardPaths, MGP fallback/export, font, controls, menu, shortcut, session | Không ghi bundle; giữ tiến độ/template; layout và tab không bị nhân bản | 2–4 ngày |
| 3. Terminal và tiến trình | Test/tinh chỉnh PTY POSIX và process groups | Resize, interrupt, Stop/TLE, Unicode, tiến trình con/cháu đều được xử lý | 1–2 ngày |
| 4. Debug | Adapter LLDB-DAP, worker Python, runner bridge | Breakpoint/step/biến/thoát/stop qua UI; Windows GDB không hồi quy | 3–5 ngày |
| 5. Bundle preview | Dự kiến `scripts/build_macos_runtime.py`, `scripts/build_macos.py`, `installer/macos/MagIDE.spec` | `.app` arm64 chuyển máy chạy được, đủ runtime/WebEngine/Blockly/assets/licenses | 3–4 ngày |
| 6. Tin cậy và CI | Dự kiến `scripts/verify_macos_bundle.py`, entitlements theo executable, `.github/workflows/macos-build.yml` | Build có nguồn gốc rõ, ký/notarize/staple thành công, không lộ credential | 2–4 ngày |
| 7. Kiểm thử phát hành | Matrix mục 7, manual M4, updater, tài liệu sử dụng và rollback | Đạt gate ổn định; chuẩn bị draft đủ nền tảng trước publish | 3–5 ngày |

Quan hệ phụ thuộc: 0 → 1 → 2/3 → 5 tạo preview; 4, 6 và 7 cần xong trước bản ổn định đầy đủ. Có thể phát triển debugger sau khi preview đã chạy, nhưng không ghi “đầy đủ tính năng” khi chưa nghiệm thu.

Mỗi bước nên là một thay đổi nhỏ có thể review, có bằng chứng chạy trên Mac và giữ kiểm thử Windows. Chưa tạo các file dự kiến trong lần lập kế hoạch này.

## 6. Runbook cho người thực hiện trên Mac

### 6.1. Chuẩn bị máy và xác nhận kiến trúc

Cần Mac M4 thật, quyền cài công cụ phát triển, dung lượng build và mạng tải dependency. Để phát hành công khai cần Apple Developer Program và Developer ID Application hợp lệ; xem [tạo chứng chỉ Developer ID](https://developer.apple.com/help/account/certificates/create-developer-id-certificates).

Các lệnh dưới đây dùng zsh trên Mac, không chạy từ PowerShell Windows:

```sh
uname -m
sw_vers
xcode-select --install
```

`uname -m` phải trả `arm64`. Lệnh cài Command Line Tools mở quy trình tương tác; chờ hoàn tất rồi mới tiếp tục:

```sh
xcode-select -p
xcrun --find clang++
xcrun clang++ --version
xcrun --find lldb-dap
```

Nếu không tìm thấy LLDB-DAP, ghi vào kết quả bước 0 và chọn nguồn cung cấp phù hợp; lỗi đó không có nghĩa compiler Clang cũng bị thiếu.

Cài Git, Rust bằng rustup và CPython 3.12 arm64 từ nguồn tin cậy. Có thể dùng Homebrew để quản lý công cụ phát triển, nhưng app phát hành không được phụ thuộc Homebrew của người build.

```sh
python3.12 -c 'import platform, sys; print(sys.version); print(platform.machine())'
rustc -vV
cargo --version
rustup target add aarch64-apple-darwin
```

Kiểm tra Python là arm64 và Rust host/target phù hợp. Nếu máy đang chạy Terminal dưới Rosetta, sửa môi trường trước, không tiếp tục build x86 rồi đổi tên artifact.

### 6.2. Xác minh dependency và chạy source

Clone repository, checkout commit đã chọn và chuyển tới thư mục gốc. Tạo môi trường riêng:

```sh
python3.12 -m venv .venv-mac
source .venv-mac/bin/activate
python -m pip install --upgrade pip
python -m pip download --only-binary=:all: --dest build/macos-wheel-check -r requirements.txt
```

Đây là **gate kiểm tra**, không đảm bảo requirements hiện tại đã đúng cho Mac. Nếu một package/version không có wheel arm64, kiểm tra metadata và chọn bộ dependency tương thích ở bước 0; ghi/pin lại bộ đã kiểm thử trước khi cài tiếp. Không lặng lẽ dùng wheel Intel hoặc tự build Qt như một bước cài thông thường.

Sau khi requirements đã được xác nhận hoặc cập nhật trong giai đoạn triển khai:

```sh
python -m pip install -r requirements-build.txt
python -c 'from PySide6 import QtCore; from PySide6.QtWebEngineWidgets import QWebEngineView; print(QtCore.qVersion())'
cargo build --locked --target aarch64-apple-darwin
cargo test --locked --target aarch64-apple-darwin
python run.py --core "$PWD/target/aarch64-apple-darwin/debug/magide-core"
```

Đường dẫn `--core` ở đây là chủ ý: build theo target nằm trong `target/aarch64-apple-darwin`, khác đường dẫn generic mà discovery hiện tại thường dò. Kiểm tra option của launcher tại thời điểm triển khai nếu nó thay đổi.

Thử mở đề, compile/run C++17 và Python, terminal, Blockly và trang Online ngay từ source. Việc import WebEngine thành công chưa chứng minh subprocess WebEngine hoạt động; phải mở trang và tương tác thực tế.

### 6.3. Chuẩn bị runtime và build preview

Các lệnh dưới đây là **giao diện script đề xuất, chưa tồn tại để chạy ngay**. Khi triển khai, script phải có `--help` và kiểm tra kiến trúc/version đầu vào:

```sh
python scripts/doctor_macos.py
python scripts/build_macos_runtime.py --manifest installer/macos/runtime-lock.json
cargo build --locked --release --target aarch64-apple-darwin
python scripts/build_macos.py --arch arm64 --mode preview
python scripts/verify_macos_bundle.py dist/macos/MagIDE.app
```

`runtime-lock.json` cũng là file dự kiến, chứa version/URL/hash/target/license của runtime. Preview cần giữ log dependency, commit SHA và manifest artifact; không nhúng đường dẫn tuyệt đối của máy build vào cấu hình mặc định.

Verifier phải duyệt executable, `.dylib`, `.so`, framework và helper bằng cách nhận dạng Mach-O, không chỉ dựa extension. Ví dụ lệnh kiểm tra thủ công cho một binary:

```sh
file dist/macos/MagIDE.app/Contents/MacOS/MagIDE
lipo -archs dist/macos/MagIDE.app/Contents/MacOS/MagIDE
otool -L dist/macos/MagIDE.app/Contents/MacOS/MagIDE
```

Kiểm tra cả deployment target và rpath bằng `otool -l`/công cụ SDK phù hợp. Binary cần slice arm64; dependency không được trỏ tới virtualenv, thư mục build hoặc Homebrew trên máy người đóng gói. Đường dẫn thư viện hệ thống Apple hợp lệ được phép.

### 6.4. Ký và notarize bản công khai

Chuẩn bị signing identity và keychain profile notarization ngoài repository. Không đưa password, certificate private key hoặc API key vào config ứng dụng, log hay tài liệu.

Build release phải nhận signing identity từ môi trường CI/keychain, ký bên trong theo spec/manifest rồi ký app ngoài cùng. Sau khi quy trình ký đã được triển khai, dùng các lệnh xác minh sau:

```sh
codesign --verify --deep --strict --verbose=2 dist/macos/MagIDE.app
codesign -dv --verbose=4 dist/macos/MagIDE.app
```

Tạo DMG cuối cùng bằng bước đóng gói đã triển khai; ký container bằng Developer ID. Với tên artifact minh họa `MagIDE-VERSION-macos-arm64.dmg`, gửi bằng profile keychain đã cấu hình:

```sh
xcrun notarytool submit dist/macos/MagIDE-VERSION-macos-arm64.dmg --keychain-profile magide-notary --wait
xcrun stapler staple dist/macos/MagIDE-VERSION-macos-arm64.dmg
xcrun stapler validate dist/macos/MagIDE-VERSION-macos-arm64.dmg
```

Chỉ chạy staple sau khi notarization trả Accepted. Khi lỗi, tải log notarization và sửa đúng binary/entitlement bị từ chối, rồi build/ký lại. Kiểm tra Gatekeeper trên app cài từ bản tải xuống có quarantine, thử cả mạng tắt sau khi staple; không hướng dẫn người dùng tắt bảo vệ hệ thống.

### 6.5. CI và phát hành

Workflow dự kiến có các job: kiểm tra source → build core/runtime/app → kiểm tra Mach-O/resources → smoke UI phù hợp → ký/notarize trong environment được bảo vệ → upload artifact. Publish release là bước riêng sau gate thủ công M4.

Theo [tài liệu GitHub hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), nhãn `macos-15` có runner arm64 tại thời điểm lập kế hoạch. Pin nhãn rõ ràng, in `uname -m` và assert arm64; kiểm tra lại thông số khi triển khai. Runner này không phải cam kết phần cứng M4.

CI ký dùng keychain tạm và secret trong môi trường release, dọn sau job kể cả khi thất bại. Giữ Windows workflow nguyên khả năng phát hành; chạy hồi quy Windows khi sửa module dùng chung. Không đưa khóa ký vào pull request không tin cậy.

Trước publish: tải artifact từ CI, thử trên M4 không có virtualenv/Qt/Python của người build, kiểm tra checksum, chữ ký, phiên bản và installer. Tạo draft theo chiến lược mục 4.7; không thay asset sau khi người dùng đã tải mà vẫn giữ cùng tên/version.

## 7. Ma trận nghiệm thu

Mỗi hàng cần ghi máy/OS, commit, artifact hash, kết quả và log/ảnh khi có lỗi. Test headless bổ trợ logic; không thay test UI và Finder trên Mac thật.

| Nhóm | Ca kiểm tra bắt buộc | Kết quả mong đợi |
| --- | --- | --- |
| Cài đặt | Tải DMG bằng trình duyệt, mở, kéo vào Applications, launch Finder | Gatekeeper chấp nhận, đúng icon/version, không cần Terminal để chạy |
| Độc lập môi trường | Máy/user sạch, không venv/Python/Homebrew của người build | GUI và bài Python chạy bằng runtime đi kèm; thiếu compiler có hướng dẫn rõ |
| Kiến trúc | Tất cả native binary và helper | Có arm64, không cần Rosetta, không link về máy build |
| Layout | Sublime/Free, đề/code riêng trang, kéo tab, input/output, terminal mặc định | Không mất nội dung, không nhân tab khi mở lại đề |
| UI Mac | Retina, resize, full screen, Spaces, nhiều màn hình, trackpad, VoiceOver | Font rõ, controls đúng, focus/menu không bị kẹt |
| Editor | Tiếng Việt IME, ký tự tổ hợp, undo/redo, highlight đậm và theme preview | Không mất chữ; theme/config thủ công vẫn hoạt động |
| Template | Cmd+J với template cũ, chọn ngôn ngữ, một lần undo | Chèn đúng code mẫu đã lưu và giữ thiết lập sau restart |
| Sidebar | Cmd+B từ editor và các vùng focus liên quan | Bật/tắt sidebar theo binding, không nuốt nhập liệu ngoài phạm vi |
| C++ | Clang C++17, lỗi compile, đường dẫn có dấu cách/tiếng Việt | Chạy/chấm đúng; thông báo lỗi có vị trí hợp lệ |
| GNU C++ | `bits/stdc++.h`, PBDS với profile GCC | Thành công khi đúng compiler; chẩn đoán rõ khi chọn nhầm Clang |
| Python | stdin/stdout/stderr, Unicode, lỗi, bdb, subprocess | Dùng runtime đúng, không gọi lại GUI làm interpreter |
| Tiến trình | Stop/TLE, tiến trình con/cháu, chạy nhiều lần, stdin chờ | Thu dọn toàn cây thuộc phiên chạy, không ảnh hưởng tiến trình khác |
| Terminal | zsh, resize, Ctrl+C, EOF, Unicode, đóng/mở panel | PTY hoạt động, không rò tiến trình/FD hoặc treo UI |
| Debug | Breakpoint/step/stack/biến/stop cho C++ và Python | Sự kiện đúng UI, lỗi adapter xử lý rõ, không cần tắt SIP |
| Đề và Blockly | MGC/MGJ, đề mẫu offline, sinh/chạy Blockly | Đọc được tài nguyên bundle, runtime và assets đầy đủ |
| WebEngine | Online đăng nhập, cookies, điều hướng, offline/lỗi TLS | Helper khởi động sau ký; dữ liệu phiên lưu ngoài bundle |
| Gam | Các luồng Gam hiện có, cấu hình và lỗi mạng | Không mất thiết lập; không đưa thông tin nhạy cảm vào log |
| MGP | Nộp/AC/restart, copy đề+MGP Windows ↔ Mac | `progress_key` giữ nguyên, AC bền vững, file không chứa code |
| Chỉ đọc | Đề trong `.app`, mở từ DMG, thư mục ngoài chỉ đọc | Ghi về nơi hợp lệ, có xuất tiến độ; chữ ký app không đổi |
| Recovery | Crash/restart khi code chưa lưu, cùng bài mở lại | Phục hồi đúng và dùng lại tab hiện hữu |
| Cập nhật | Windows asset + Mac asset; Mac preview; lỗi mạng | Chọn đúng nền tảng, Windows latest không bị phá, dữ liệu còn sau thay app |
| Rollback | Cài bản trước sau cập nhật; config version khác | Có backup/migration rõ, không mất tiến độ và template |

## 8. Rủi ro và cách quyết định

| Rủi ro | Bước xử lý / tiêu chí chốt |
| --- | --- |
| Version Qt hiện tại không có wheel Mac phù hợp | Dừng ở bước 0, chọn bộ dependency đã chứng minh, không hứa giữ nguyên pin Windows |
| Runtime Python khó relocation/ký | Thử bundle nhỏ trước; chỉ tiếp tục khi chạy được trên user/máy sạch |
| WebEngine lỗi sau hardened runtime | Đối chiếu entitlement/helper đúng Qt và log notarization; không tắt sandbox làm mặc định |
| Khác biệt GNU và Apple Clang | Hai profile rõ ràng, sample kiểm tra, ghi yêu cầu compiler trong hướng dẫn |
| LLDB-DAP thiếu hoặc không tương thích | Probe/cấu hình đường dẫn, pin adapter đã thử; preview thể hiện giới hạn, stable phải đạt test |
| Không có Developer ID hoặc M4 kiểm thử | Có thể tiếp tục preview nội bộ; chưa đánh dấu đủ điều kiện phát hành công khai |
| MGP cạnh đề không ghi được | Fallback ngoài bundle + xuất dữ liệu, giữ định danh bài và báo trạng thái lưu |
| Release Mac ảnh hưởng Windows latest | Prerelease hoặc draft đủ asset, test parser theo nền tảng trước publish |

Thông tin cần thu thập khi bắt đầu triển khai: mẫu Mac M4 cụ thể, macOS thực tế, thiết bị kiểm thử thứ hai hoặc user sạch, Apple Developer Team/signing identity và ưu tiên hỗ trợ GNU C++. Những thông tin này không ngăn việc lưu bản kế hoạch hiện tại; không cần tự suy ra credential hay số Team ID.

## 9. Checklist trước khi gọi là bản Mac ổn định

- [ ] Chốt baseline macOS và khóa dependency/runtime bằng version + checksum.
- [ ] Tất cả binary cần thiết chạy arm64, không phụ thuộc máy build.
- [ ] Source và bundle chạy trên M4 thật; có kiểm thử user/môi trường sạch.
- [ ] C++/Python, chấm bài, debug, PTY, Blockly, Online và Gam đạt matrix.
- [ ] Layout, theme, highlight, Cmd+J, sidebar và recovery giữ đúng hành vi hiện tại.
- [ ] MGP nhẹ, không code, giữ AC và chuyển được giữa Windows/Mac.
- [ ] Không ghi vào `.app`; kiểm tra chữ ký vẫn đạt sau phiên sử dụng.
- [ ] DMG ký, notarize Accepted, staple hợp lệ và Gatekeeper qua bản tải thực tế.
- [ ] Luồng cập nhật/rollback và release Windows được kiểm thử.
- [ ] Có hướng dẫn cài compiler, chọn GNU profile, cấu hình debugger và vị trí dữ liệu.
- [ ] Release notes ghi đúng giới hạn đã kiểm chứng; đủ asset trước publish.

Tất cả ô còn để trống có chủ ý: tài liệu này là kế hoạch thực hiện, không phải báo cáo đã build hay đã phát hành MagIDE cho Mac.
