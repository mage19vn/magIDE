# Kế hoạch phát triển MagIDE

Trạng thái 2026-11-20: đã triển khai M0–M3 trên Windows. M3 theo phạm vi tab soạn đề,
M3.2/core 0.5.0 bổ sung recipe phức hợp, UI form/preview, cận phụ thuộc, ngân sách và validator;
xem `docs/reports/M3.2.md` và `docs/test-generation.md`.
M3.3 bổ sung khai báo ý nghĩa/vai trò biến, bố cục dòng Input và gợi ý biến trong phạm vi;
xem `docs/features/M3.3.md` và `docs/reports/M3.3.md`.
M3.4 cho nhập giới hạn toán (2^64, n^2, n-1) và tự viết khuôn Input;
xem `docs/features/M3.4.md` và `docs/reports/M3.4.md`.
M3.5 thêm ô chọn test, chọn tất cả/bỏ chọn, xóa theo bộ lọc và phím Delete;
xem `docs/features/M3.5.md` và `docs/reports/M3.5.md`.
Ngày 22/11/2026: M3.6/core 0.6.0 đã thêm sinh test Blockly offline, khối sinh đề và thuật toán,
preview/trace, lưu/phục hồi, mẫu và bản portable kèm Python; `docs/blockly.md` hướng dẫn sử dụng.
Thiết kế `docs/features/M3.6-blockly.md`, kết quả và giới hạn kiểm chứng `docs/reports/M3.6.md`.
M4.1 ngày 22/11/2026 đã triển khai cửa sổ UniEdu, sao chép mã và phiên website riêng;
`docs/online.md`, thiết kế `docs/features/M4-online-submission.md`, kết quả `docs/reports/M4.1.md`.
Kiểm thử form bằng HTTP fixture thực; UAT đăng nhập/nộp UniEdu thật chưa xác nhận do môi trường chặn mạng.
M4.2 ngày 22/11/2026 đã triển khai workbench ghim, giao diện tối/sáng và panel logo loading;
xem [thiết kế](docs/features/M4.2-uiux-workbench.md), [hướng dẫn](docs/workbench.md)
và [kết quả kiểm chứng](docs/reports/M4.2.md). Bố cục nổi cũ vẫn chọn được;
quyết định workbench mới thay mặc định popup M0 bên dưới theo yêu cầu cập nhật.
M4.3 theo yêu cầu tiếp theo: logo giữ khoảng 5 giây và phóng lớn dần; trả bố cục nổi làm mặc định,
bố cục ghim chỉ chọn trong Cài đặt. [Báo cáo M4.3](docs/reports/M4.3.md), [hướng dẫn hiện tại](docs/workbench.md).
M4.5 bổ sung checkbox ghi nhớ đăng nhập online, chuyển phiên hiện tại sang cache lưu trên máy
và kiểm tra qua các tiến trình riêng. [Báo cáo M4.5](docs/reports/M4.5.md).
M4.6 gom icon thành nhóm thu/mở chung, lưu trạng thái. [Báo cáo](docs/reports/M4.6.md).
Kế hoạch/tiến độ: [AG1 — Agent hỗ trợ code và tạo đề/sinh test](docs/features/AG1-agent.md); M4.7 đã triển khai Gam và vòng công cụ native, bốn adapter; các tiện ích cấu hình/kiểm chứng provider rộng còn mở rộng.
Cập nhật UI AG1: **Gam**, pet bò desktop có animation/kéo thả và bong bóng chat kiểu Facebook,
tách khỏi cụm Công cụ; có mốc duyệt tạo hình và prototype trước khi triển khai AI.
AG1 bổ sung nhiều AI do người dùng tự thêm: hồ sơ kết nối, nhóm AI, hỏi song song/tổng hợp và phân vai; bản AG1-A phải có nhiều cấu hình hoạt động thật, không hoãn toàn bộ sang giai đoạn sau. Chi tiết mục 7–9 của kế hoạch AG1.
M4.7 đã thêm runtime Gam với 3 ngoại hình/36 khung và mây bay, chat nổi, nhiều AI/tổng hợp/phân vai; native tools cho diff/Core/NoCode/file/Blockly/reference/staging/commit qua một dispatcher, bốn giao thức và giới hạn tác vụ. [Hướng dẫn](docs/gam.md), [báo cáo M4.7](docs/reports/M4.7.md).
file sinh/NoCode và hai loại JSON; xem `docs/reports/M3.md`. Checklist các pha trước
giữ lịch sử kế hoạch; kết quả thực tế của từng mốc nằm trong `docs/reports/`.
Nguồn yêu cầu: `spec.md`, `MagIDE.spec` và trao đổi về giao diện nhẹ, đẹp, chạy/debug thuận tiện.
Lựa chọn giao diện: **Python 3.12 + PySide6 / Qt Widgets**.
Core: **Rust**, giữ định hướng trong yêu cầu gốc; cần cài thêm toolchain Rust ở giai đoạn chuẩn bị.

M0 chạy qua `run.py` hoặc `dev.cmd run` sau khi cài `requirements.txt`. Các module ngoài M0 và thời lượng phía dưới là kế hoạch, không đồng nghĩa đã triển khai. Bản Python thay thế base C++ và quy trình CMake trước đó.

Điều chỉnh M0 ngày 19/11/2026 theo yêu cầu popup chat Facebook: Đề bài/Input/Output/Terminal
mặc định thu về icon tròn nổi ở góc phải editor; bấm mở popup kéo được, nút − thu nhỏ.
Bốn khung không ghim vào bố cục editor. Giữ nội dung, lưu vị trí/kích thước/trạng thái mở,
đổi phiên bản bố cục để bỏ dock cũ; cập nhật UI smoke cho mở/thu, kéo, restore và migration.
Các mục dock/ghim bên dưới là định hướng cũ, được thay thế bằng yêu cầu này cho bốn khung.

## 1. Hướng sản phẩm và các mốc sử dụng được

M1 được yêu cầu triển khai trong phiên 19/11/2026, mở rộng Debug cho cả Python và C++.
Phạm vi/code plan cụ thể: `docs/features/M1.md`; kiểm chứng: `docs/reports/M1.md`.
Mã M1 và debug worker đã triển khai; UI/debug worker được kiểm tra riêng, Rust qua metadata.
Chưa đóng mốc M1 vì thiếu linker MSVC, tải GNU bị chặn mạng và chưa chạy integration runner.

Ưu tiên hoàn thành trọn luồng nhỏ trước: mở một tệp C++/Python → nhập stdin → chạy → xem kết quả → dừng được. Từ nền này mở rộng sang chấm offline, tạo đề và sinh test. Giao diện phải dùng được trong khi tiến trình con biên dịch/chạy/chấm.

| Mốc | Người dùng làm được gì | Điều kiện kết thúc |
|---|---|---|
| M0 — bản nền | Mở app, đổi bố cục, chạy/debug bằng một thao tác | PySide6 UI chạy được; build Rust và kiểm chứng giao tiếp core |
| M1 — IDE chạy thử | Viết C++/Python, nhập stdin, xem stdout/stderr, hủy chạy | Chạy vô hạn/ghi log nhiều không làm treo UI |
| M2 — chấm offline | Mở gói bài, nộp, xem từng test và kết quả tổng | Phân biệt AC/WA/TLE/RE/CE/OLE và lỗi hệ thống |
| M3 — giáo viên dùng thử | Soạn Markdown, nhập test, thêm lời giải mẫu, sinh test cơ bản | Lưu/mở lại gói; kiểm chứng output và seed |
| M4 — bản Windows đầu tiên | Toàn bộ luồng trên, copy mã và mở trang nộp online | Bản portable chạy trên máy sạch, đạt tiêu chí hiệu năng |
| M5 — mở rộng | Java/Pascal, gợi ý bằng LSP, macOS | Mỗi khả năng có bộ kiểm chứng riêng |
| M6 — nghiên cứu riêng | Scratch và tổ chức thi nhiều máy nếu được yêu cầu | Có đặc tả được duyệt trước khi ước lượng triển khai |

M4 là bản ứng dụng cục bộ. Mức cô lập đủ dùng để chấm mã lạ trong kỳ thi cần một cổng nghiệm thu riêng ở mục 17; không suy ra từ việc đã có nút Nộp.

## 2. Framework và công cụ

### 2.1. Lựa chọn giao diện

Chọn **Qt Widgets qua PySide6** để chạy trực tiếp bằng Python, giữ các thành phần native Qt cần cho editor, tab, cây tệp, bảng kết quả, menu và khung nổi. Phong cách hiện đại dùng token màu/khoảng cách và title bar tùy chỉnh; công việc chạy/chấm nặng do Rust xử lý riêng.

- `QMainWindow`: vỏ ứng dụng, menu, toolbar và trạng thái.
- `QPlainTextEdit`: editor; bổ sung số dòng, tô màu theo block, tìm kiếm, thụt lề.
- `QTabWidget`: nhiều tệp; mỗi tab giữ document riêng.
- `QTreeView` + `QFileSystemModel`: cây tệp, tránh nạp toàn bộ cây bằng tay.
- `QDockWidget`: Input, Output, Đề bài, Terminal có thể nổi/kéo/thả.
- `QSplitter`: tỷ lệ editor/preview 40/60 ở chế độ tạo đề.
- `QAbstractTableModel`: danh sách test và kết quả, cập nhật theo lô.
- `QProcess`: khởi động Rust core và nhận sự kiện bất đồng bộ.
- `QSettings`, `QSaveFile`, `QStandardPaths`: cấu hình, lưu an toàn và thư mục dữ liệu phù hợp OS.

Qt xác nhận khả năng float/dock của `QDockWidget`; ô thu nhỏ kiểu chat là thành phần MagIDE phải viết thêm. Tham khảo [Qt Widgets](https://doc.qt.io/qt-6/qtwidgets-index.html), [QDockWidget](https://doc.qt.io/qt-6/qdockwidget.html), [QPlainTextEdit](https://doc.qt.io/qt-6/qplaintextedit.html).

### 2.2. Phạm vi thay đổi sang PySide6

PySide6 cho phép chạy UI bằng `.py`, không cần build/link C++ hoặc cài Qt SDK. Cài PySide6-Essentials để chỉ lấy các module Qt cần ở M0. Đổi binding không tự bảo đảm hết lag; vẫn đo hiệu năng, giới hạn log và tránh block UI. [Qt for Python](https://doc.qt.io/qtforpython-6/gettingstarted.html).

FLTK là hướng đáng xem nếu ưu tiên kích thước tối thiểu, nhưng cần đánh giá thêm công sức dựng editor và UI tùy biến đúng mô tả. Với phạm vi hiện tại, dùng Qt Widgets là quyết định triển khai đề xuất; không duy trì nhiều framework song song. [FLTK](https://www.fltk.org/).

### 2.3. Bộ công cụ và trách nhiệm

| Công cụ | Dùng để làm gì | Thời điểm |
|---|---|---|
| Python 3.12 + PySide6-Essentials | UI và mô hình hiển thị, Qt Core/Gui/Widgets | Ngay từ P0 |
| Qt SVG | Icon SVG nếu gói icon cần; không dùng engine trình duyệt | P1 |
| pip + venv | Cài dependency UI vào môi trường riêng | P0 |
| VS Code Python/debugpy | Breakpoint, stack, biến cục bộ, debug UI | P0 |
| Rust stable + Cargo | Core chạy/chấm/sinh test | P0 |
| serde/serde_json | Manifest và giao thức JSON | P1 |
| Tokio | I/O và tiến trình bất đồng bộ | P2 |
| windows crate | Job Objects và quản lý vòng đời cây tiến trình Windows | P2 |
| tempfile, sha2 | Thư mục tạm riêng, dấu vết dữ liệu | P2/P4 |
| SplitMix64 v1 trong core | PRNG có seed, version và golden fixture; M3 không thêm dependency random | P6 |
| Python smoke + unittest, QtTest khi cần | Kiểm thử UI/service Python quan trọng | P1 trở đi |
| cargo test / clippy / fmt | Kiểm thử và chất lượng Rust | P1 trở đi |
| Git, CI | Theo dõi thay đổi, build/test trên môi trường sạch | P0 trở đi |
| PyInstaller | Đóng gói Python/PySide6/core vào thư mục portable | P1 thử sớm, P9 hoàn thiện |
| Python 3.12 hiện có, GCC hiện có | Chạy bài Python, biên dịch bài C++ | P2 |

Ghi phiên bản Python/PySide6/Rust đã kiểm chứng trong báo cáo; giữ `Cargo.lock` và tạo khóa dependency Python cho bản release sau khi chọn bộ package chạy được. M0 dùng khoảng tương thích trong `requirements.txt`; chưa gọi đây là build tái lập hoàn toàn. Tài liệu API có thể mới hơn bản cài, chỉ dùng API có trong khoảng phiên bản hỗ trợ.

### 2.4. Hiện trạng máy đã kiểm tra

- Python 3.12.10: `C:/Users/Admin/AppData/Local/Programs/Python/Python312/python.exe`.
- MinGW GCC 15.1.0: `D:/GCC/mingw64/bin/g++.exe`.
- CMake 4.0.1, Ninja và GDB tìm thấy cùng bộ công cụ hiện có.
- Rust stable MSVC đã xuất hiện sau khi người dùng cài; PySide6 cần cài riêng vào đúng interpreter.

UI chỉ cần Python và `pip install -r requirements.txt`; không yêu cầu Qt SDK/CMake/MinGW kit. GCC đã có dùng cho bài C++ ở M1. Rust vẫn cần toolchain và linker hoạt động để build core.

P0 chốt Python x64, phiên bản PySide6 và debugger Python. Nếu Rust dùng target MSVC thì cần build tools tương ứng; nếu chọn GNU thì kiểm chứng MinGW linker. UI/core trao đổi qua tiến trình, không cần binding ABI Python/Rust.

## 3. Cách chạy và debug khi phát triển

### 3.1. Chạy bằng một file

`dev.cmd` ở thư mục gốc có các lệnh:

```text
dev.cmd setup        Tạo .venv, cài PySide6
dev.cmd doctor       Kiểm tra Python, PySide6 và Rust nếu có
dev.cmd run          Mở UI Python, dùng core đã build nếu có
dev.cmd build        Build core Rust
dev.cmd ui-test      Kiểm tra UI riêng
dev.cmd test         Kiểm tra UI, Rust và kết nối thật
dev.cmd release      Build Rust Release và đóng gói bằng PyInstaller
```

`python run.py` mở UI ngay khi interpreter có PySide6. Trong VS Code chọn `.venv/Scripts/python.exe`, mở cấu hình MagIDE (PySide6), đặt breakpoint và F5 để debug Python. Core Rust là tiến trình riêng; log có request_id. `dev.cmd run` không tự build Rust và không gắn debugger.

### 3.2. Chạy bản phát hành

PyInstaller tạo `dist/MagIDE/MagIDE.exe` cùng runtime Python/Qt và core. Bản portable không cần cài Python để mở UI; runtime cho bài nộp vẫn là công cụ ngoài được chọn riêng. Phân phối cả thư mục và kiểm chứng trên máy sạch. [PyInstaller](https://pyinstaller.org/en/stable/operating-mode.html).

### 3.3. Trình tự bootstrap dự kiến

1. Ghi lại toàn bộ công cụ hiện có; không thay đổi PATH toàn máy.
2. Tạo venv và cài requirements.txt.
3. Cài Rust toolchain phù hợp; ghi quyết định GNU/MSVC vào ADR.
4. Tạo entry run.py, Cargo workspace và dev.cmd.
5. Chạy cửa sổ tối thiểu, build core trả hello, nối hai tiến trình.
6. Kiểm chứng F5 dừng đúng breakpoint và `dev.cmd run` chạy từ thư mục có khoảng trắng.
7. Đóng gói bản cửa sổ tối thiểu, chạy với PATH không chứa Qt để phát hiện DLL thiếu.

## 4. Kiến trúc và cấu trúc mã nguồn

```text
run.py / MagIDE.exe đóng gói (PySide6 Widgets, luồng UI)
  ├─ Editor / FileTree / FloatingPanels / ProblemBuilder / Results
  ├─ Application services + document/session models
  └─ CoreClient (QProcess, JSON Lines)
        ↕ stdin/stdout có cấu trúc, stderr dành cho log core
magide-core.exe (Rust)
  ├─ protocol + job scheduler
  ├─ toolchains + compiler adapters
  ├─ runner + OS backend
  ├─ judge + checker
  ├─ problem package + validator
  └─ generator + reference solution pipeline
        ↕ tiến trình compiler/runtime của lời giải
```

Chỉ UI phụ trách widget/hiển thị; core phụ trách dữ liệu bài, chạy/chấm và bộ sinh. UI không tự viết một engine chấm thứ hai. Việc đọc manifest nhỏ để hiển thị có thể dùng model trả từ core; chỉnh sửa nội dung giữ ở document UI và gửi yêu cầu lưu có revision.

Cấu trúc dự kiến:

```text
dev.cmd
run.py
requirements.txt / requirements-build.txt
Cargo.toml / Cargo.lock
apps/desktop/
  main.py / main_window.py / core_client.py
  smoke.py / theme.qss
  editor/{code_editor,document_manager,syntax_highlighter}.py
  panels/{panel_manager,compact_panel_bar}.py
  problem/{problem_editor,test_table_model,reference_panel}.py
  judge/{submission_controller,result_table_model}.py
  services/{settings_service,toolchain_model}.py
crates/core-cli/src/{main,protocol,scheduler}.rs
crates/engine/src/{toolchains,runner,judge,checker,problem,generator}/
crates/engine/src/platform/{windows,unix}.rs
tests/{fixtures,protocol,integration}/
examples/problems/{sum,array_sum,matrix_sum}/
scripts/{build,deploy,doctor}/
docs/{adr,features,reports,ui,testing}/
dist/                         Kết quả build, không commit
```

Quy tắc: core không import UI; service không thao tác widget trực tiếp; platform backend không chứa logic checker; adapter ngôn ngữ không xử lý bảng điểm. Chỉ tạo module khi có công việc tương ứng, không dựng framework plugin tổng quát trước khi có nhu cầu.

## 5. Hợp đồng giao tiếp UI/core

### 5.1. Lựa chọn ban đầu

Dùng một core sống theo vòng đời app, giao tiếp **JSON Lines UTF-8** qua pipe. Mỗi dòng là một object JSON, ký tự xuống dòng trong chuỗi phải escape. Đây là giao thức nội bộ, không phải HTTP và không mở cổng mạng. Qt `QProcess` hỗ trợ I/O tiến trình; Tokio có API tiến trình bất đồng bộ. [QProcess](https://doc.qt.io/qt-6/qprocess.html), [Tokio process](https://docs.rs/tokio/latest/tokio/process/index.html).

### 5.2. Trường bắt buộc và ví dụ

```json
{"protocol_version":1,"request_id":"r-001","method":"run","params":{"snapshot_id":"s-001","language":"cpp","stdin_file":"input.txt","limits":{"wall_ms":3000,"output_bytes":8388608}}}
```

Đường dẫn trong ví dụ được giải quyết theo workspace của yêu cầu đã tạo, không theo cwd ngầm định của UI. Core xác thực quyền truy cập thư mục job trước khi dùng.

Sự kiện tối thiểu: `hello`, `accepted`, `compile_started`, `compile_finished`, `run_started`, `output_chunk`, `test_finished`, `finished`, `failed`. Mỗi sự kiện có `request_id`, `seq`; event tiến độ không thay thế event kết thúc.

- `hello`: protocol version, core version, capabilities theo OS.
- `output_chunk`: stream stdout/stderr, dữ liệu base64 hoặc text có quy tắc decode; giữ byte gốc ở tệp kết quả.
- `finished`: kết quả cuối, thời gian, exit code, đường dẫn output, lý do bị dừng.
- `failed`: lỗi hệ thống/cấu hình có code, message, retryable; không dùng để thay WA của bài.
- `cancel`: tham chiếu request cần hủy, có tính lặp an toàn.

### 5.3. Giới hạn và khôi phục

- Một job chạy/chấm/sinh test nặng tại một thời điểm trong bản đầu; nút xung đột bị vô hiệu hóa với lý do. Yêu cầu `cancel` và truy vấn trạng thái vẫn được xử lý.
- Trần một message 1 MiB; output chia chunk nhỏ, không nhét toàn bộ bộ test vào JSON. Trần là giá trị đề xuất, chốt sau spike.
- Đọc pipe từng phần, xử lý được JSON bị chia qua nhiều lần đọc hoặc nhiều dòng trong một lần đọc.
- Log nội bộ core chỉ ghi stderr, không làm hỏng stdout giao thức.
- Chỉ phát terminal event một lần; UI bỏ qua tiến độ trễ của request đã kết thúc.
- Core mất kết nối: đánh dấu job gián đoạn, giữ tệp nguồn, cho khởi động lại core sau thông báo; không tự gửi lại lần nộp.
- UI đóng bình thường: gửi hủy, chờ giới hạn ngắn rồi kết thúc core; UI chết: EOF/Job Object phải giúp dọn tiến trình liên quan.

## 6. Thiết kế UI cụ thể

### 6.1. Hệ thống thị giác

Hướng thiết kế: nền trung tính tối, tương phản rõ, một màu nhấn dịu; tối giản đường viền và bóng, tránh blur/hiệu ứng liên tục. Tạo `design-tokens.json` hoặc bảng token được biên dịch vào resource, không rải mã màu trong từng widget.

| Token/chi tiết | Giá trị khởi đầu để thử |
|---|---|
| Khoảng cách | 4, 8, 12, 16, 24 px logic |
| Bo góc | 6–8 px cho panel/input, nhỏ hơn ở tab |
| Chữ giao diện | Font hệ thống, khoảng 10–11 pt, kiểm tra dấu tiếng Việt |
| Chữ editor | Monospace có trên máy, 11–12 pt, điều chỉnh zoom |
| Icon | SVG đơn sắc 16/20 px; lưu nguồn/giấy phép bộ icon |
| Trạng thái | Có chữ/icon đi kèm màu, không chỉ đổi xanh/đỏ |
| Hiệu ứng | Không cần animation ở bản nền; nếu thêm, ngắn và tắt được |

Đây là thông số thiết kế đề xuất, kiểm tra ở scale 100/125/150/200%. Lưu theme token để bổ sung chế độ sáng khi có yêu cầu; chưa cần xây bộ tùy biến theme phức tạp.

### 6.2. Bố cục IDE

```text
Menu: Tệp | Sửa | Chạy | Bài toán | Nộp | Hiển thị | Trợ giúp
Toolbar: [Ngôn ngữ] [Chạy] [Dừng] [Nộp offline] [Sao chép mã]
┌───────────────┬──────────────────────────────────────────┐
│ Cây tệp       │ Tab main.cpp | ...                        │
│ rộng ~220 px  │ Editor là vùng lớn nhất                   │
│ có thể ẩn     │                                          │
├───────────────┴──────────────────────────────────────────┤
│ Ô thu gọn: [Input] [Output] [Đề bài] [Terminal]            │
│ Trạng thái: C++ | GCC... | Đã lưu | core sẵn sàng          │
└──────────────────────────────────────────────────────────┘
```

- Mỗi panel có nút thu gọn, đóng, nổi/ghim; thu gọn giữ nguyên model và chỉ ẩn widget.
- Ô thu gọn báo có output mới/lỗi mà không giành focus khỏi editor.
- Lưu geometry/state do app tạo; clamp vị trí theo màn hình hiện tại khi restore.
- Đề bài và Input có thể hiện đồng thời. Không mở popup modal để xem log chạy.
- Mục Hiển thị có Reset bố cục và bật/tắt từng khung.
- Phím tắt đề xuất: Ctrl+O mở tệp, Ctrl+S lưu, Ctrl+F tìm, Ctrl+Enter chạy; nút Dừng luôn truy cập được khi job đang chạy. Chốt phím nộp sau thử để tránh bấm nhầm.

### 6.3. Chế độ giáo viên

- Editor Markdown 40%, preview 60%; splitter cho kéo thay đổi và lưu tỷ lệ.
- Metadata bài ở form riêng không che vùng nhập lâu dài.
- Danh sách test có ID, nguồn (thủ công/sinh), seed, trạng thái output và trạng thái duyệt.
- Khung sinh test theo từng bước: cấu trúc input → giới hạn → nhóm test → preview → tạo output → duyệt.
- Khung lời giải mẫu giữ mã và ngôn ngữ; lỗi compile hiện ngay trong khung đó và có liên kết log.

### 6.4. Preview Markdown

P0 thử `QTextDocument`/`QTextBrowser` với heading, bảng, code fence, ảnh cục bộ và tiếng Việt; tắt HTML bằng MarkdownNoHTML và kiểm soát resource loader để chỉ đọc tài nguyên trong gói. Chỉ mở link http/https qua thao tác người dùng; không tự tải ảnh từ mạng. Qt có API Markdown và cờ MarkdownNoHTML. [QTextDocument](https://doc.qt.io/qt-6/qtextdocument.html).

LaTeX không được coi là tính năng tự có của preview native. P0 ghi rõ giới hạn; nếu cần công thức trước M4, làm spike renderer ra SVG offline, đo chi phí và xin duyệt phạm vi trước khi tích hợp. Không âm thầm đưa Chromium/WebEngine vào bản nhẹ chỉ để preview. Đề vẫn có thể dùng ảnh công thức nhập sẵn trong phạm vi preview cơ bản.

## 7. Thiết kế runner và adapter ngôn ngữ

### 7.1. Luồng chạy một tệp

1. UI đóng băng buffer hiện tại thành snapshot có ID/revision, không ghi đè tệp gốc.
2. Core kiểm tra adapter, công cụ, cấu hình và quota trước khi nhận job.
3. Tạo thư mục tạm riêng; đặt mã nguồn/input vào đó.
4. Biên dịch nếu cần, lưu stdout/stderr compiler; compile lỗi trả CE.
5. Tạo môi trường run riêng, truyền stdin, đọc stdout/stderr đồng thời với ghi stdin để tránh deadlock.
6. Theo dõi wall time, output, bộ nhớ nếu có backend hỗ trợ; nhận yêu cầu hủy.
7. Đóng stdin khi đã gửi hết; khi hết hạn/hủy phải dừng cả cây tiến trình và thu hồi handle.
8. Chờ process kết thúc, hoàn tất log, trả kết quả, dọn workspace sau thời gian lưu đã cấu hình.

Bản đầu chỉ hỗ trợ lời giải đơn tệp, giao tiếp stdin/stdout, batch không tương tác. Include cục bộ nhiều tệp, thư viện riêng, tương tác và đọc/ghi tên tệp bài thi cần một đặc tả riêng. Người dùng vẫn có thể mở thư mục nhiều tệp để biên tập.

### 7.2. Hợp đồng adapter

`detect_toolchain`, `probe_version`, `prepare_source`, `compile_command`, `run_command`, `diagnostic_parser`, `capabilities`.

| Ngôn ngữ | Tệp | Chuỗi xử lý | Điểm phải kiểm chứng |
|---|---|---|---|
| C++ | .cpp | GCC/Clang → executable → stdin/stdout | C++17 mặc định cho bài, UTF-8 path, thiếu DLL runtime |
| Python | .py | python -u → stdin/stdout | Chọn đúng interpreter, gửi EOF, traceback |
| Java | .java | javac → java -cp workspace Main | Tên lớp public, classpath, UTF-8, JVM có bộ nhớ nền |
| Pascal | .pas | fpc → executable | Thư mục output, mode compiler, lỗi runtime |
| Scratch | .sb3 | Chưa chốt runtime | ask/answer, sự kiện, RNG, thời gian và output không tương đương console |

Không dùng shell cho lệnh biên dịch/chạy. Cờ compiler do profile xác định; không cho manifest bài tùy ý biến thành lệnh shell. Có timeout riêng cho probe/compile/run. Bài Python dùng đường dẫn interpreter ngoài gói UI; không phụ thuộc Python dùng cho công cụ build.

### 7.3. Giá trị mặc định đề xuất

| Tham số | Chạy thử | Chấm |
|---|---|---|
| Wall time | 3.000 ms | Theo manifest, ví dụ 1.000 ms/test |
| Compile timeout | 30 giây | 30 giây/lần nộp |
| Tổng stdout + stderr | 8 MiB | 8 MiB/test |
| Bộ nhớ | 256 MiB nếu backend hỗ trợ | Theo manifest nếu backend hỗ trợ |
| Số job nặng | 1 | 1, test chạy tuần tự |

Thời gian dùng đồng hồ monotonic, đo từ khi process được phép chạy đến khi kết thúc. Đây là wall time gồm startup runtime; ghi rõ để người ra đề chọn giới hạn Python/Java phù hợp. Giới hạn bộ nhớ ban đầu có thể là commit memory ở backend Windows, không được gọi nhầm là RSS. Không so kết quả tốc độ giữa các máy như cùng một máy chấm chuẩn.

## 8. Bộ chấm và kết quả

- Biên dịch đúng snapshot một lần; mỗi test có run directory riêng.
- Bản đầu chạy hết test để giáo viên xem chất lượng, trừ CE/hủy/lỗi hệ thống. Kết quả tổng có thứ tự ưu tiên ổn định được ghi trong contract: CE → lỗi hệ thống → hủy → verdict không AC đầu tiên theo thứ tự test → AC.
- Trạng thái job `cancelled`/`system_error` không phải verdict của thí sinh.
- Checker token mặc định tách ASCII whitespace, so byte token; byte-exact là lựa chọn riêng. Ký tự Unicode trong token được giữ nguyên, không tự normalize.
- OLE là output vượt quota; RE là mã thoát/crash không bình thường khi không có bằng chứng limit. TLE do supervisor đánh dấu timeout.
- MLE chỉ công bố khi có bằng chứng từ OS backend; lỗi cấp phát rồi exit chung không đủ để tự suy ra MLE.
- Khi nhiều điều kiện dừng xảy ra gần nhau, supervisor chốt một nguyên nhân đầu tiên bằng trạng thái nguyên tử; không để UI tự quyết định verdict.
- Thời gian compile hiển thị riêng. Điểm ban đầu là số test đạt/tổng test và trạng thái toàn bài, chưa có subtask/partial score phức tạp.
- Ghi kết quả gồm source hash, package hash, toolchain/version, limit, checker và thời gian; giữ mức dữ liệu đủ tái hiện, không cần cơ sở dữ liệu lớn ở bản đầu.

## 9. Định dạng bài toán và lưu trữ

### 9.1. Chọn thư mục trước, archive sau

**Cập nhật M2 (2026-11-20):** theo yêu cầu mới, bản M2 dùng một JSON tự chứa statement Markdown,
solution và input/answer inline. Schema thực tế: [định dạng M2](docs/problem-format.md).
Mẫu DZERO27 thay các đề tổng số dự kiến. Cấu trúc thư mục bên dưới là hướng mở rộng về sau,
không phải định dạng mà bản M2 hiện tại nạp/chấm.

M4 ưu tiên gói bài dạng thư mục có manifest JSON. Archive `.magide` chỉ bổ sung sau khi có nhu cầu trao đổi thuận tiện và kiểm tra giải nén. Cách này giảm rủi ro ZIP traversal và làm dữ liệu dễ kiểm tra trong giai đoạn đầu.

```text
sum/
  problem.json
  statement.md
  assets/
  tests/001.in
  tests/001.out
  generator/config.json
  private/reference.cpp
```

Manifest mẫu để chốt schema:

```json
{
  "schema_version": 1,
  "id": "sum",
  "title": "Tổng hai số",
  "statement": "statement.md",
  "languages": ["cpp", "python"],
  "limits": {"wall_ms": 1000, "memory_mib": 256, "output_bytes": 8388608},
  "checker": {"type": "tokens", "version": 1},
  "tests": [
    {"id": "001", "input": "tests/001.in", "answer": "tests/001.out", "visibility": "sample"}
  ]
}
```

`private/` là phân tách dữ liệu, không phải cơ chế bảo mật trên cùng máy. Khi chia sẻ đề công khai phải có thao tác xuất loại bỏ lời giải mẫu và test không muốn chia sẻ; gói đề không có answer không chấm offline được.

### 9.2. Kiểm tra dữ liệu

- Mã bài/test duy nhất; giới hạn dương; checker/ngôn ngữ/version hợp lệ.
- Đường dẫn tương đối, từ chối đường dẫn tuyệt đối, `..` thoát gói, symlink/reparse point ra ngoài thư mục cho phép.
- Test có input và answer, trừ bản nháp đang tạo output. File rỗng vẫn hợp lệ; thiếu file khác file rỗng.
- Test giữ raw bytes; cảnh báo không phải UTF-8 khi preview thay vì sửa nội dung test.
- Lưu manifest bằng tệp tạm + replace an toàn. Import/sinh batch vào staging rồi commit; hủy/lỗi không được khiến manifest trỏ vào output chưa tạo.
- Quota đề xuất: nguồn 5 MiB/tệp, test 64 MiB/tệp, tổng gói 1 GiB; có thông báo vượt quota, điều chỉnh sau pilot.
- Không tự chuyển schema cao hơn thành schema thấp hơn; bản app cũ báo không hỗ trợ và giữ nguyên dữ liệu.

## 10. Bộ sinh test NoCode

### 10.1. Cấu trúc có thể thực hiện được

Không dừng ở các ô “min/max”; bộ sinh cần mô tả được khuôn input và quan hệ kích thước cơ bản:

1. Khai báo scalar số nguyên `n` trong khoảng đóng.
2. Khai báo vector dài bằng hằng số hoặc biến `n` đã khai báo.
3. Khai báo chuỗi có alphabet và độ dài hằng/biến.
4. Khai báo matrix có rows/cols hằng hoặc biến đã khai báo.
5. Chỉ rõ từng dòng, dấu phân cách và newline kết thúc.

Biến chỉ được tham chiếu biến trước đó, không `eval` biểu thức tùy ý. v1 hỗ trợ hằng và biến; quan hệ `n-1`, tổng nhiều biến, đồ thị/cây/permutation là mở rộng cần đặc tả sau.

Ví dụ form cho tổng dãy: dòng 1 là `n`; dòng 2 là vector `a`, length=`n`, giá trị [-1000,1000]. Giáo viên tạo nhóm n nhỏ, n lớn, toàn giá trị biên, trùng lặp và ngẫu nhiên. Mỗi nhóm có số test và seed gốc.

### 10.2. Tính tái lập

- Ghi `generator_schema_version`, `engine_version`, thuật toán PRNG, seed và cấu hình chuẩn hóa.
- Seed riêng mỗi test dẫn xuất ổn định từ seed gốc + ID test; bỏ/thêm test không vô tình thay toàn bộ test cũ.
- Dùng ChaCha có seed nhưng pin cả phương pháp lấy mẫu khoảng số nguyên; không chỉ ghi seed rồi giả định mọi phiên bản thư viện cho cùng kết quả. [rand_chacha](https://docs.rs/rand_chacha/latest/rand_chacha/).
- Có golden fixture: config+seed → hash input; thay đổi thuật toán phải tăng engine version.
- Validator kiểm tra min≤max, kích thước hợp lệ, tham chiếu tồn tại, ước lượng byte trước khi sinh; cấu hình quá quota bị từ chối sớm.

### 10.3. Lời giải mẫu và chất lượng

- Compile mẫu một lần, chạy từng input để tạo answer; quota tương tự runner, có giới hạn riêng do giáo viên cấu hình.
- Ghi source hash + input hash + toolchain/version vào metadata answer.
- Mã mẫu/input thay đổi thì output liên quan chuyển `stale`; output thủ công có nguồn riêng.
- Không ghi đè test thủ công khi chưa chọn rõ; preview ít nhất 3 input trước khi tạo hàng loạt.
- Lỗi ở một test dừng batch theo mặc định, giữ staging để xem lỗi nhưng không xác nhận gói chấm hợp lệ.
- Bộ mẫu kiểm chứng gồm một lời giải đúng và vài lời giải sai có chủ đích; test phải bắt được lỗi sai đã biết. Đây là bằng chứng thực tế cho chất lượng, không phải bảo đảm toàn diện.

## 11. Nộp online và phạm vi tổ chức thi

- Nút Sao chép lấy đúng buffer hiện tại, có xác nhận nhẹ và số ký tự; không tự nộp.
- Bài online có `problem_url`, `submit_url` đã xác thực http/https. Mở bằng trình duyệt hệ thống để giữ app gọn.
- Hiển thị đề trong app từ Markdown đã nhập/được phép cung cấp; chưa có chức năng scrape mọi website hay nhúng trang đăng nhập.
- Không báo bài “đã nộp” chỉ vì đã copy/mở URL. Kết quả online do người dùng xem trên hệ thống đích.
- Giáo viên có thể chuẩn bị đề/test và chấm cục bộ. Nhận bài tập trung, tài khoản, leaderboard, đồng bộ nhiều máy và chống gian lận cần dự án LAN/server riêng sau khi được yêu cầu; không nằm trong M4.

## 12. Backlog triển khai theo thứ tự phụ thuộc

Ước lượng cho một lập trình viên làm toàn thời gian, ngày công 6–8 giờ tập trung, chưa gồm thời gian chờ duyệt hoặc nghiên cứu Scratch. Đây là ước lượng để chia việc, sẽ cập nhật sau hai mốc đầu. Các bước trong cùng pha có thể tách thành issue; không hiểu số ngày là cam kết lịch cố định.

| Pha | Ngày công | Phụ thuộc | Sản phẩm bàn giao |
|---|---:|---|---|
| P0 — chốt môi trường và spike | 5 | Không | ADR, kit, benchmark cửa sổ nền, schema/giao thức nháp |
| P1 — nền dự án và UI | 6 | P0 | dev.cmd, cửa sổ, dock, core hello, portable sớm |
| P2 — runner C++/Python | 10 | P1 | CLI chạy mã có cancel/timeout/output quota |
| P3 — IDE tích hợp | 12 | P2 | Editor, file manager, floating panels, M1 |
| P4 — gói bài và chấm | 10 | P2, P3 | Validator, checker, bảng kết quả, M2 |
| P5 — soạn đề và test thủ công | 10 | P4 | Builder 40/60, import test, lưu/mở |
| P6 — lời giải mẫu và NoCode | 12 | P5 | Generator phiên bản hóa, staging, seed, M3 |
| P7 — online và hoàn thiện UX | 8 | P3, P5, P6 | Copy/open URL, layout restore, lỗi rõ ràng |
| P8 — hiệu năng và kiểm chứng | 9 | P7 | Benchmark, kiểm chứng hồi quy các luồng cốt lõi |
| P9 — đóng gói và pilot | 8 | P8 | Portable Windows, hướng dẫn, bản M4 |
| **Tổng M4** | **90** | | **Khoảng 18 tuần công việc** |

Thêm dự phòng 20–30%: khoảng 108–117 ngày công, tương đương 22–24 tuần nếu làm 5 ngày/tuần. Nếu làm 15–20 giờ/tuần, lịch thực có thể kéo dài tương ứng. Không lấy việc có AI hỗ trợ làm cơ sở tự động giảm thời gian kiểm chứng hệ điều hành/runner.

### P0 — chốt công nghệ, 5 ngày

- [ ] P0.1 Ghi môi trường, phiên bản OS/CPU/RAM/SSD và phiên bản toolchain; chốt Windows x64 trước. Đầu ra: `docs/environment.md`.
- [ ] P0.2 Cài PySide6 vào venv và Rust; chạy cửa sổ Widgets và build core nhỏ. Đầu ra: ADR-001 UI, ADR-002 core/IPC và phiên bản môi trường.
- [ ] P0.3 Thử dock nổi, kéo panel, thu thành chip và phục hồi trên hai màn hình/scale. Đầu ra: ghi hình hoặc ảnh bố cục, danh sách giới hạn widget.
- [ ] P0.4 Thử preview Markdown native với bảng, ảnh, code, dấu Việt và công thức; ghi rõ nội dung nào chưa hỗ trợ. Đầu ra: ADR-003 preview.
- [ ] P0.5 Chốt protocol v1, manifest v1, trạng thái job/verdict và budget hiệu năng. Đầu ra: schema + benchmark nền.
- [ ] P0.6 Đo bản deploy tối thiểu; ghi giấy phép thành phần sẽ phân phối. Không coi “mã nguồn mở” là thay thế việc xác định giấy phép cụ thể.

**Kết thúc:** build/debug được trên máy hiện tại và chọn được kit chạy trên máy đích. Nếu preview/độ gọn không đạt, giải quyết ở spike trước khi viết toàn UI.

### P1 — nền ứng dụng, 6 ngày

- [ ] P1.1 Tạo Python/Cargo workspace và dev.cmd setup/doctor/run/build/ui-test/test/release.
- [ ] P1.2 Tạo main window, toolbar, status bar, resource icon và token thiết kế.
- [ ] P1.3 Tạo CoreClient đọc/ghi JSON từng phần, hello handshake, báo thiếu core/version mismatch.
- [ ] P1.4 Tạo scheduler tối thiểu nhận job/hủy; log stderr có request ID.
- [ ] P1.5 Lưu cấu hình ở thư mục người dùng, tạo log có rotation và tắt log chi tiết mặc định.
- [ ] P1.6 Thử deploy portable; tạo CI build/test chỉ khi đã có remote được phép sử dụng, trước đó chạy kiểm tra local.

**Kết thúc:** double click app mở được, `dev.cmd run` build gia tăng, F5 dừng breakpoint, lỗi core không làm thoát UI.

### P2 — runner, 10 ngày

- [ ] P2.1 Viết ToolchainRegistry: đường dẫn thủ công ưu tiên, sau đó PATH; probe có timeout, phát hiện thiếu DLL/quyền chạy.
- [ ] P2.2 Viết adapter C++ và Python; thống nhất tên tệp tạm, std/flags và environment.
- [ ] P2.3 Viết supervisor: stdin/stdout/stderr đồng thời, giới hạn byte và wall clock; lưu raw output.
- [ ] P2.4 Viết Windows Job Object backend: tạo/assign tiến trình trước khi cho chạy, kill-on-close, cấm breakaway theo thiết kế; kiểm chứng không bỏ sót child.
- [ ] P2.5 Phân loại compile error, runtime error, timeout, output limit và lỗi khởi động; ghi capability bộ nhớ theo bằng chứng OS.
- [ ] P2.6 Thêm hủy trong lúc compile/run và shutdown khi pipe EOF.
- [ ] P2.7 Kiểm chứng với đường dẫn khoảng trắng/dấu Việt, stdin lớn, không đọc stdin, stderr đầy, tiến trình con và vòng lặp vô hạn.

**Kết thúc:** CLI core chạy/chấm thử một mã đơn giản mà không cần UI; hết hạn/hủy không còn process con. Nguồn tham khảo vòng đời job: [Windows Job Objects](https://learn.microsoft.com/en-US/windows/win32/procthread/job-objects).

### P3 — IDE và editor, 12 ngày

- [ ] P3.1 DocumentManager: nhiều tab, dirty state, encoding, newline, lưu atomic, hỏi lưu khi đóng.
- [ ] P3.2 FileTree: mở thư mục, tạo/đổi tên/xóa có xác nhận; file bị sửa bên ngoài phải thông báo trước khi ghi đè.
- [ ] P3.3 Editor: số dòng, current line, tab/space, indent, bracket pairing đơn giản, tìm/thay thế, zoom.
- [ ] P3.4 Tô màu C++/Python theo block; gợi ý keyword và từ trong document, không gọi dịch vụ mạng.
- [ ] P3.5 PanelManager: dock/float, title bar, chip thu nhỏ, badge output mới, restore/clamp/reset bố cục.
- [ ] P3.6 Snapshot buffer khi chạy; kết quả gắn revision cũ, sửa tiếp không khiến nhãn kết quả trỏ sai mã.
- [ ] P3.7 Nối Chạy/Dừng/Input/Output/Terminal, progress và trạng thái lỗi rõ ràng.
- [ ] P3.8 Tối ưu log theo lô, giới hạn số dòng hiển thị; kiểm tra gõ khi chương trình đang in nhiều.

**Kết thúc M1:** tệp chưa lưu chạy được từ snapshot, nguồn gốc giữ nguyên; output binary không làm parser crash; hủy hoạt động khi editor vẫn phản hồi.

### P4 — gói bài và judge, 10 ngày

- [x] P4.1 Chốt parser/validator JSON tự chứa theo yêu cầu M2 mới, trường input/answer bắt buộc và tên IO an toàn.
- [x] P4.2 Viết checker tokens/byte-exact; chỉ thêm checker số thực nếu được chốt riêng với NaN/Inf và sai số.
- [x] P4.3 Viết pipeline compile-once/run-each, lưu version/hash và kết quả theo test.
- [x] P4.4 Tạo bảng kết quả model/view và phần tổng hợp; không dùng hàng nghìn widget cho từng ô.
- [x] P4.5 Tách test sample/private ở hiển thị; xuất đề công khai không chứa private/reference.
- [x] P4.6 Theo yêu cầu mới: DZERO27 từ SampleDe.png, solution C++/Python và 115 test đã sinh/kiểm chứng.
- [x] P4.7 Hai solution AC 115/115, kiểm tra các verdict và nộp UI lặp lại; xem docs/reports/M2.md.

**Kết thúc M2:** AC, WA, CE, RE, TLE, OLE và lỗi dữ liệu được phân biệt; hủy giữa các test không tạo kết quả toàn bài giả.

### P5 — tạo đề và test thủ công, 10 ngày

- [x] P5.1 Model bài nháp/revision, form metadata, validate trường và validate gói khi xuất.
- [x] P5.2 Editor/preview 40/60, debounce 250 ms, giữ tỷ lệ vị trí cuộn preview.
- [ ] P5.3 Nhập ảnh vào assets và chuẩn hóa đường dẫn; chặn resource ngoài gói.
- [x] P5.4 Nhập cặp .in/.out, báo nhiều Output cùng stem; giữ cặp thiếu ở trạng thái draft, preview UTF-8 có quota.
- [x] P5.5 Test input-only, sửa/xóa/đổi thứ tự theo ID ổn định.
- [x] P5.6 Batch staging/commit, ghi JSON atomic và recovery dùng chung với editor; lỗi không thay test cũ.
- [x] P5.7 Mở lại bản soạn giữ test/metadata/config; ảnh chưa thuộc bản JSON inline M3.

P5.3 assets/ảnh để lại cho gói archive. M3 giữ Markdown text và chặn resource ngoài như M2;
không đánh dấu phần ảnh đã hoàn thành.

**Kết thúc:** một giáo viên tạo được bài hoàn chỉnh từ Markdown và tệp test mà không sửa JSON bằng tay.

### P6 — lời giải mẫu và NoCode, 12 ngày

- [x] P6.1 Nhập/paste C++/Python, chọn ngôn ngữ, compile một lần khi tạo Output; hiện lỗi compiler/runtime.
- [x] P6.2 Answer staging, provenance, SHA-256 nguồn/input và stale.
- [x] P6.3 Scalar/vector/string/matrix, kích thước hằng hoặc tham chiếu scalar trước; ghép scalar cùng dòng.
- [x] P6.4 Validator, ước lượng Input lớn nhất và quota số lượng/kích thước.
- [x] P6.5 SplitMix64 v1, seed mỗi test theo nhóm, golden fixture kiểm chứng byte.
- [x] P6.6 Form ba bước, 24 tình huống/4 phân bố, tổng test tự lấp random, xem trước và hủy batch;
  file stdout/folder; popup nhập tay ba mẫu; miền giá trị BigNum từ bản 0.4.1.
- [x] P6.7 Duyệt preview Input rồi tạo Output/commit nguyên lô; quản lý/duyệt Output trong bảng test.
- [x] P6.8 Tổng dãy, ma trận và chuỗi chạy reference thật; bài ma trận chấm lời giải sai thành WA.

**Kết thúc M3:** cùng config/seed/version sinh input giống byte; sửa reference làm answer liên quan stale; test chưa đủ answer không được dùng nộp.

### P7 — hoàn thiện luồng, 8 ngày

- [ ] P7.1 Thêm Sao chép mã và Mở trang nộp, validate URL và phản hồi kết quả đúng ý nghĩa.
- [ ] P7.2 Hoàn thiện shortcut, menu theo focus và trạng thái hành động khi job chạy.
- [ ] P7.3 Xử lý tắt app khi chưa lưu/có job; không mất buffer do core crash.
- [ ] P7.4 Kiểm tra font tiếng Việt, bàn phím, high-DPI và panel trên màn hình nhỏ 1366×768.
- [ ] P7.5 Viết trang hướng dẫn toolchain với link chính thức và trường chọn executable.
- [ ] P7.6 Rà trạng thái rỗng, thiếu test, thiếu compiler, không có quyền ghi và sai phiên bản bài.

**Kết thúc:** người dùng hoàn thành luồng từ mở bài đến chấm/copy online mà không cần đọc log kỹ thuật để biết bước kế tiếp.

### P8 — hiệu năng và kiểm chứng, 9 ngày

- [ ] P8.1 Chạy ma trận kiểm thử mục 14, sửa lỗi theo mức ảnh hưởng.
- [ ] P8.2 Đo cold/warm start, RAM private bytes, UI latency và thư mục deploy bằng cùng một kịch bản.
- [ ] P8.3 Profile điểm nghẽn đo được; sửa cập nhật log, tô màu, model test và preview theo kết quả.
- [ ] P8.4 Kiểm chứng 100 lượt run/cancel, theo dõi process/handle/workspace rò rỉ.
- [ ] P8.5 Kiểm chứng chế độ không mạng và PATH thiếu công cụ; không để yêu cầu online chặn editor.
- [ ] P8.6 Ghi giới hạn còn lại vào release notes, không gắn nhãn hỗ trợ cho capability chưa đạt.

**Kết thúc:** không còn lỗi mất dữ liệu/treo app/process mồ côi; báo cáo hiệu năng có máy đo và cách tái hiện.

### P9 — phát hành và pilot, 8 ngày

- [ ] P9.1 Build Release, deploy Qt DLL/plugin/core và kiểm tra không phụ thuộc đường dẫn máy dev.
- [ ] P9.2 Chạy trên máy/VM Windows sạch không Qt SDK, Rust, Python; UI phải mở được, bài Python báo thiếu runtime.
- [ ] P9.3 Kiểm tra riêng khi máy có GCC/Python, đường dẫn người dùng có dấu và thư mục cài chỉ đọc.
- [ ] P9.4 Viết hướng dẫn dev/run/debug, hướng dẫn học sinh, hướng dẫn giáo viên và giới hạn chấm cục bộ.
- [ ] P9.5 Pilot với khoảng 2 giáo viên và 3–5 người giải nếu có người tham gia; nếu chưa có, ghi rõ chưa kiểm chứng với người dùng thật.
- [ ] P9.6 Sửa lỗi chặn luồng pilot, tạo checksum/version/changelog và bản portable M4. Chỉ công bố/phát hành lên dịch vụ ngoài khi đã được cho phép.

**Kết thúc M4:** bộ artifact chạy độc lập, mở/sửa/chạy/chấm/tạo bài/sinh test/copy-online được kiểm chứng và có hướng dẫn ngắn.

## 13. Yêu cầu hiệu năng có thể đo

Các con số dưới đây là **mục tiêu kỹ thuật đề xuất**, chưa phải benchmark hay lời hứa. Đo trên máy dev đã ghi cấu hình và ít nhất một máy Windows 4 nhân/8 GiB RAM/SSD; cố định power mode và build Release. Không đưa thời gian compiler/runtime của bài vào RAM/thời gian UI mà không ghi rõ.

| Chỉ số | Mục tiêu ban đầu | Cách đo |
|---|---|---|
| Warm start đến editor phản hồi | ≤1,5 giây | 10 lượt, ghi median và p95 |
| Cold start | ≤3 giây | Ít nhất 3 lượt sau điều kiện cold được mô tả |
| RAM idle UI + core | ≤150 MiB private bytes tổng | Sau mở app 30 giây, chưa tải bài |
| CPU idle | Trung bình <1% toàn máy | 60 giây không thao tác, không poll liên tục |
| Độ trễ gõ/phản hồi editor | p95 ≤30 ms với tệp 10.000 dòng | Probe event loop + thao tác mẫu, ghi độ dài từng dòng |
| UI khi chấm/in nhiều | p95 event-loop delay ≤50 ms, không đứng >200 ms | Chạy job sinh output lớn trong lúc gõ/kéo panel |
| Portable chưa nén | Mục tiêu ≤120 MiB | Đo cả thư mục Qt/UI/core; loại compiler và bộ test |
| Hủy job | Dừng process tree trong khoảng ≤1 giây sau khi nhận hủy | 20 lần trên job vô hạn/child process |
| Rò rỉ | Không còn process con; tài nguyên ổn định sau chu kỳ | 100 lượt run/cancel và mở/đóng panel |

Nếu bản nền không đạt kích thước/RAM, phân tích dependency trước; chưa thêm editor LSP hoặc renderer nặng. Nếu budget không thực tế với bộ Qt đã chọn, báo số đo và quyết định điều chỉnh công khai ở P0/P8.

Biện pháp bắt buộc: không wait/block trên UI thread; đọc/ghi lớn chuyển worker/core; log append theo lô khoảng 30–60 ms; giới hạn log hiển thị khoảng 5.000 dòng; preview debounce; syntax highlight theo block; bảng test dùng model; đường nạp file lớn có cảnh báo và chế độ hạn chế tô màu. Throttling UI không được làm mất raw log đã lưu hoặc che việc vượt output quota.

## 14. Ma trận kiểm chứng

| Nhóm | Kịch bản cần kiểm chứng | Kết quả mong đợi |
|---|---|---|
| Buffer | Chạy tab chưa lưu rồi sửa tiếp | Kết quả gắn đúng snapshot |
| File | Unicode path, file read-only, file bị đổi ngoài app | Không mất dữ liệu; lỗi dễ hiểu |
| Compiler | Thiếu g++, lỗi syntax, compiler treo | Missing tool/CE/compile timeout tách biệt |
| Runner | Vòng lặp vô hạn, child sống lâu hơn parent | Dừng toàn cây, không treo UI |
| Pipe | Ghi stdout/stderr nhiều, không đọc stdin, input lớn | Không deadlock, có quota và EOF |
| Output | Byte không UTF-8, file rỗng, CRLF/LF | Preview an toàn, checker theo cấu hình |
| Judge | AC/WA/CE/RE/TLE/OLE, hủy giữa test | Trạng thái ổn định, không tự biến lỗi hệ thống thành WA |
| Memory | Vượt commit limit trên backend Windows | Chỉ MLE khi có bằng chứng đúng |
| Package | Test thiếu, ID trùng, schema lạ, đường dẫn thoát gói | Từ chối có chỉ vị trí lỗi |
| Generator | Seed giống, kích thước phụ thuộc n, quota vượt | Input tái lập, hợp lệ, từ chối sớm |
| Reference | Mã lỗi/timeout, đổi mã sau tạo answer | Batch không commit thiếu, output stale |
| IPC | Message chia đoạn, trễ, hủy lặp, core crash | Không crash UI, kết thúc request đúng một lần |
| Layout | Đổi DPI/rút màn hình/restore state | Khung vẫn truy cập và reset được |
| Offline | Ngắt mạng trước mở app/chạy/chấm | Luồng cục bộ vẫn dùng được |
| Deploy | Máy sạch, PATH không Qt, không runtime bài | UI chạy; thiếu compiler được hướng dẫn |

Unit test cho parser/checker/generator/state machine; integration test dùng executable nhỏ và fixture có mục tiêu; Python smoke/unittest và QtTest khi cần cho document save/cancel, routing sự kiện. Đánh giá đẹp/mượt, high-DPI và pilot bằng thao tác thực tế. Không thêm snapshot test cho mọi pixel hoặc test chỉ chép lại mã triển khai.

## 15. Quy trình một chức năng từ plan đến hoàn thành

Theo `spec.md`, trước khi code chức năng phải có plan/báo cáo và xét duyệt. Kế hoạch này là tài liệu bao quát; khi bắt đầu pha, tạo bản công việc cụ thể đủ để duyệt theo lô hợp lý, tránh xin lại cùng một phạm vi đã được duyệt.

1. Tạo `docs/features/FEATURE-ID.md`: vấn đề, luồng UI, đầu vào/đầu ra, module sửa, giới hạn và tiêu chí nghiệm thu.
2. Ghi lựa chọn chưa rõ bằng ADR ngắn có phương án chọn, lý do và cách kiểm chứng.
3. Trình phạm vi/code plan cụ thể theo yêu cầu xét duyệt gốc, sau đó triển khai phạm vi đã được duyệt.
4. Code theo luồng nhỏ dùng được, không thêm chức năng ngoài yêu cầu.
5. Chạy kiểm tra liên quan và cập nhật `docs/reports/FEATURE-ID.md`: thay đổi, kết quả kiểm chứng, số đo nếu có, hạn chế còn lại.
6. Demo đường đi chính và một đường lỗi quan trọng; đánh dấu hoàn thành theo bằng chứng.

Khi code, xác định đúng skill Ponytail và Taste theo tên công cụ thực tế có sẵn; dùng Ponytail cho quy trình kỹ thuật phù hợp và Taste cho tham chiếu thiết kế khi kết nối dùng được. Không coi hai skill là tính năng runtime hay dependency của sản phẩm. Chưa thực hiện các bước code/thiết kế qua dịch vụ ngoài trong tài liệu này.

## 16. Hướng mở rộng sau M4

| Hạng mục | Ước lượng thêm | Cách làm | Cổng hoàn thành |
|---|---:|---|---|
| Java | 5–7 ngày | Adapter javac/java, class Main, profile JVM | Compile/runtime/memory/startup kiểm chứng |
| Pascal | 3–5 ngày | Adapter FPC, output path và mode | Các verdict cơ bản đúng |
| LSP C++/Python | 10–15 ngày | clangd và server Python được chọn, process riêng | Completion/diagnostic không block UI |
| macOS | 10–15 ngày | Build Qt/Rust trên Mac, clang, process-group backend | Portable/app bundle và giới hạn được công bố |
| Gói archive | 3–5 ngày | Export/import có schema, quota, chống traversal | Round-trip giữ byte; không thoát thư mục |
| Công thức offline | Spike 2–3 ngày trước khi ước lượng | Renderer SVG/cache hoặc lựa chọn khác được duyệt | Công thức mẫu đúng, budget gói không vượt bất ngờ |
| Scratch | Spike 5–10 ngày, triển khai chưa ước lượng | Chốt runtime .sb3, I/O, sự kiện, resource limits | Đặc tả riêng và prototype tái lập |
| Kỳ thi LAN/server | Chưa ước lượng | Chốt thu bài, danh tính, phân phối đề, sandbox | Có spec riêng và máy chấm đáng tin cậy |

Gợi ý theo LSP dựa trên giao thức giữa editor và language server; cần xử lý document version, UTF-16 positions và phản hồi trễ, không chỉ chạy server. [LSP](https://microsoft.github.io/language-server-protocol/).

Các hạng mục không mặc định cộng hết vào M4. Ưu tiên Java/Pascal trước LSP đầy đủ; macOS chỉ công bố hỗ trợ sau khi có máy thử và kiểm chứng backend.

## 17. Rủi ro cụ thể và cổng quyết định

| Rủi ro | Xử lý trong kế hoạch | Khi cần quyết định |
|---|---|---|
| Python/PySide6/runtime không khớp | Venv riêng, doctor, deploy trên máy sạch | P0/P1 |
| UI đẹp nhưng nặng/khó dùng | Token đơn giản, không blur, benchmark, pilot | P0/P3/P8 |
| Console bị flood làm lag | Quota core, đọc đồng thời, batch UI, cap view | P2/P3 |
| Lời giải tạo child thoát giám sát | Job Object trước khi resume, kill tree, kiểm chứng | P2 |
| Giới hạn nhớ không đồng nhất | Capability rõ, báo metric đúng, không tự gán MLE | P2/P4 |
| Lời giải mẫu sai | Giáo viên duyệt, test mẫu/mutant, provenance | P6 |
| Test NoCode sai khuôn input | Layout/biến kích thước/validator riêng | P6 |
| Test ẩn/lời giải bị đọc ở máy học sinh | Tách export công khai; không hứa bí mật trên máy đó | P4/trước pilot thi |
| Timeout bị nhầm là sandbox | Giới hạn chấm cục bộ được công bố; thiết kế sandbox riêng | Trước chấm mã lạ trong kỳ thi |
| Phạm vi IDE quá lớn | M1 editor cơ bản, LSP/multi-file/interactor là mở rộng | Mỗi lần duyệt pha |

Job Objects quản lý vòng đời/tài nguyên; tự chúng không ngăn đọc tệp hoặc truy cập mạng. Trước khi dùng cho kỳ thi với mã không tin cậy, cần threat model, sandbox có kiểm soát filesystem/network và kiểm chứng độc lập phù hợp OS. Nếu chưa đạt, chỉ nghiệm thu mức chạy/chấm cục bộ với giới hạn đã công bố.

## 18. Việc đầu tiên khi bắt đầu triển khai

Phạm vi đề xuất cho lần duyệt đầu: **P0 + P1**, tổng khoảng 11 ngày công, bàn giao cửa sổ Qt Widgets có editor tạm, bốn panel nổi/thu gọn, core Rust trả hello, `dev.cmd`, F5 và bản portable nền kèm số đo.

Sau mốc đó mới triển khai runner bằng kit/protocol đã kiểm chứng. Cấu trúc chi tiết và ước lượng P2 trở đi sẽ được hiệu chỉnh bằng số liệu build, kích thước gói, độ trễ UI và độ phức tạp backend Windows thu được.
