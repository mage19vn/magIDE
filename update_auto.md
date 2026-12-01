```powershell
codex.cmd --no-daemon --cd "D:\UIT_project\MiniOnlineJudge" --sandbox workspace-write --ask-for-approval on-request -c sandbox_workspace_write.network_access=true "Đọc update_auto.md và tiếp tục hoàn thiện auto update MagIDE. Được tải các gói cần thiết, build và kiểm thử; hỏi tôi trước khi push mã hoặc công bố release."
```

Chạy lệnh trên trong **PowerShell/Windows Terminal mở trực tiếp từ Windows**, để mở
phiên Codex CLI mới có yêu cầu quyền mạng. Không chạy nó như một lệnh con trong
phiên Codex đang bị giới hạn mạng. Lệnh không nâng quyền của phiên chat hiện tại.

`workspace-write` cho sửa dự án; `network_access=true` cho phép kết nối mạng trong
sandbox; `on-request` cho phép Codex xin quyền khi cài công cụ ngoài thư mục dự án.
`--no-daemon` mở CLI không dùng server nền đang có. Dùng `codex.cmd` vì PowerShell
trên máy này đang chặn shim `codex.ps1`. Các tùy chọn đã đối chiếu với
**codex-cli 0.172.0** đang cài và [cấu hình chính thức của OpenAI](https://developers.openai.com/codex/config-reference/).

Nếu cần cho phiên Codex quyền ghi ngoài dự án để cài công cụ, có thể tự chọn mở
phiên sau thay cho lệnh trên:

```powershell
codex.cmd --no-daemon --cd "D:\UIT_project\MiniOnlineJudge" --sandbox danger-full-access --ask-for-approval on-request "Đọc update_auto.md. Tải và cài công cụ cần cho MagIDE, build và kiểm thử auto update. Hỏi tôi trước khi push mã hoặc công bố release."
```

Lựa chọn thứ hai cấp quyền hệ thống tệp rộng hơn và quyền mạng trực tiếp; vẫn giữ
chế độ hỏi khi agent thấy cần. Nó không tự cấp quyền Windows Administrator, không
vượt chính sách quản trị được áp đặt, firewall hay proxy của máy. Nếu vẫn gặp lỗi
mạng, làm bước chẩn đoán ở cuối file. Không cần dùng cờ bỏ qua toàn bộ phê duyệt.

# Hoàn tất auto update MagIDE trên Windows

Tài liệu bàn giao ngày **01/12/2026**. Nguồn cập nhật đã cấu hình:
[`mage19vn/magIDE`](https://github.com/mage19vn/magIDE). Phiên bản ứng dụng hiện tại
là **0.8.0**, lấy từ `apps/desktop/version.py`.

## 1. Hiện trạng và việc còn lại

Đã có mã kiểm tra GitHub Releases, hộp thoại Update, tải/xác minh SHA-256, updater
EXE riêng, cấu hình bộ cài Inno Setup và workflow GitHub Actions.
Kiểm chứng mới nhất có **30/30 kiểm thử updater**, **48/48 kiểm thử editor**,
**13/13 kiểm thử Gam**, cùng bài cài thật → updater EXE → mở lại → gỡ cài thành công.
Xem `docs/reports/0.8.0-auto-update.md` để phân biệt kiểm thử cục bộ với phát hành thật.

Bundle đã build ở máy này:

```text
dist/auto-update-verified/MagIDE/MagIDE.exe
dist/auto-update-verified/MagIDE/_internal/MagIDEUpdater.exe
dist/installer/MagIDE-Setup-0.8.0-windows-x64.exe
dist/installer/MagIDE-Setup-0.8.0-windows-x64.exe.sha256
```

Bundle phải giữ cả thư mục `MagIDE`. Setup EXE riêng đã tạo và đối chiếu checksum.
Tiến độ:

- [x] Xác nhận HTTPS bằng Python và Qt Network của MagIDE.
- [x] Inno Setup **7.1.1 x64 portable** tại `.tools/inno/ISCC.exe`, chữ ký hợp lệ.
- [x] Tạo bộ cài **0.8.0** và file checksum.
- [x] Cài, mở, cài lại qua updater EXE, mở lại và gỡ bằng installer thật với AppId test riêng.
- [x] Push mã lên `main`, commit phát hành `5e15774`, tag `v0.8.0`.
- [x] Xác nhận repo `mage19vn/magIDE` là public.
- [x] Xác nhận quyền GitHub Actions và chạy workflow sau khi được phép push.
- [x] Workflow [46689391968](https://github.com/mage19vn/magIDE/actions/runs/46689391968) thành công; artifact/draft đã kiểm tra.
- [x] Công bố [0.8.0](https://github.com/mage19vn/magIDE/releases/tag/v0.8.0) làm Latest sau khi xác minh asset CI.
- [x] Qt Network tải được bộ cài công khai không đăng nhập, SHA-256 khớp; app 0.8.0 không báo lại cùng phiên bản.
- [ ] Tạo bản mới hơn, ví dụ **0.8.1**, để thử Update qua GitHub thật.
- [ ] Xác nhận tải → đóng app → cài → mở lại, giữ cài đặt/bản nháp.

Kiểm thử installer cục bộ dùng cùng bundle 0.8.0 và cùng script Inno, đổi AppId và
tham số mở lại sang smoke để tách khỏi hồ sơ thật. Đã xác nhận updater đợi PID,
thay lại core bị sửa và giữ tệp bài làm kiểm thử. Đây là **cài lại cùng phiên bản**;
chưa kiểm chứng nâng từ 0.8.0 lên 0.8.1 qua GitHub. Bản đầu đã phát hành công khai
sau khi người dùng cho phép push và yêu cầu có bản tải chia sẻ. Checkout Git nằm tại
`build/release-checkout`; thư mục dự án gốc vẫn không có `.git`.

Bản tải cho người dùng:
[MagIDE-Setup-0.8.0-windows-x64.exe](https://github.com/mage19vn/magIDE/releases/download/v0.8.0/MagIDE-Setup-0.8.0-windows-x64.exe).
Asset CI đã tải về `dist/github-v0.8.0`, khác bộ cài build cục bộ trong `dist/installer`.
SHA-256 phát hành: `dd0e1d9738f176de88e0c08f8155c1816a9329e6badb1cb5c17dd8055f31b462`.
Bằng chứng: `build/github-release-verification.json`, `build/public-update-verification.json`.

Kiểm thử mới có thể chạy lại sau khi build bundle:

```powershell
.\.venv\Scripts\python.exe scripts/test_installer.py --source dist/auto-update-verified/MagIDE
```

Script ghi bằng chứng vào `build/installer-smoke-*/result.json` cùng log cài/updater/gỡ.
Nó đăng ký bộ cài test theo tài khoản Windows và gỡ trong khối cleanup; cần quyền
chạy EXE/ghi registry của môi trường. Không chạy trên một lượt test khác chưa gỡ xong.

## 2. Những thứ cần tải/cài

Chỉ cài những mục còn thiếu. Nếu dùng bundle sẵn để tạo Setup, phần cần bổ sung
trước mắt là **Inno Setup**. Nếu build trên GitHub Actions, runner sẽ tự cài các
phụ thuộc được khai báo trong workflow.

| Công cụ/gói | Khi nào cần | Nguồn |
| --- | --- | --- |
| Inno Setup 7 x64, hoặc Inno Setup 6 | Tạo Setup EXE tại máy | [Trang tải chính thức](https://jrsoftware.org/inno-setup/downloads) |
| Python 3.12 x64 bản đầy đủ | Chạy mã nguồn, test và đóng gói lại | [Python cho Windows](https://www.python.org/downloads/windows/) |
| Rust/rustup và Cargo | Build lại core tại máy | [Cài Rust chính thức](https://rust-lang.org/tools/install/) |
| Visual Studio C++ Build Tools + Windows SDK | Khi dùng Rust toolchain MSVC trên Windows | [Hướng dẫn Rust/MSVC](https://rust-lang.github.io/rustup/installation/windows-msvc.html) |
| Git for Windows | Lấy/push mã nguồn và tag | [Git cho Windows](https://git-scm.com/downloads/win) |
| GitHub CLI (`gh`), tùy chọn | Đăng nhập, xem workflow/release bằng terminal | [Trang GitHub CLI](https://cli.github.com/) |
| Node.js/npm, tùy chọn | Chỉ cần nếu phải cài lại Codex CLI | [Node.js](https://nodejs.org/en/download) |

Không cần Node.js/npm để chạy MagIDE hoặc sử dụng tài nguyên Blockly đã có sẵn.
Không cần cài Python/Rust trên máy người dùng cuối của bộ cài MagIDE.

### 2.1. Kiểm tra công cụ hiện có

```powershell
Set-Location -LiteralPath 'D:\UIT_project\MiniOnlineJudge'
codex.cmd --version
git --version
cargo --version
rustc --version
.\.venv\Scripts\python.exe -c "import sys, struct; print(sys.version); print('Bits:', struct.calcsize('P') * 8)"
```

Python build phải là **64 bit**. Nếu đã có `.venv` tốt thì dùng lại.
Nếu cần tạo mới, cài Python 3.12 x64, mở terminal mới rồi chạy:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

`requirements-build.txt` đã bao gồm `requirements.txt` và PyInstaller. Hiện dự án ghim:

```text
PySide6-Essentials==6.12.0
PySide6-Addons==6.12.0
PySide6-WebEngine==6.12.0.140
PyInstaller>=6.10,<7
```

Không tự thay phiên bản ghim chỉ để bỏ qua lỗi cài gói; cần kiểm tra Python, kiến
trúc x64, nguồn PyPI và log trước. Không dùng embeddable Python làm môi trường build;
script dự án sẽ tạo runtime nhúng từ Python đầy đủ.

### 2.2. Cài Inno Setup

Cách thuận tiện nếu máy có `winget`:

```powershell
winget install --id JRSoftware.InnoSetup.7 -e -s winget -i
```

Đây là lệnh cài tương tác từ [hướng dẫn Inno Setup](https://jrsoftware.org/inno-setup/downloads).
Nếu không có winget, tải bản stable x64 từ trang trên, chạy installer và giữ thành
phần compiler. Không cần bản preview. Sau khi cài, mở lại terminal nếu PATH thay đổi.

Tìm compiler ở các vị trí chuẩn:

```powershell
Get-Command ISCC.exe -ErrorAction SilentlyContinue
Test-Path 'C:\Program Files\Inno Setup 7\ISCC.exe'
Test-Path 'C:\Program Files (x86)\Inno Setup 7\ISCC.exe'
Test-Path 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
```

`scripts/build_installer.py` tự dò PATH, `.tools/inno/ISCC.exe` và Program Files.
Nếu cài ở nơi khác, dùng đúng đường dẫn thực tế, ví dụ:

```powershell
$env:MAGIDE_ISCC = 'C:\Tools\Inno Setup\ISCC.exe'
```

Không cần sửa PATH toàn hệ thống nếu đã truyền `--iscc` hoặc đặt biến này.

## 3. Tạo bộ cài 0.8.0 ngay từ bundle đã có

Đây là cách nhanh nhất để hoàn thành phần còn thiếu ở máy hiện tại. Trước hết
xác nhận `apps/desktop/version.py` vẫn là **0.8.0** và bundle là bản vừa build từ
cùng mã nguồn. Nếu đã sửa mã/phiên bản sau lần build, dùng mục 4 để build lại.

```powershell
Set-Location -LiteralPath 'D:\UIT_project\MiniOnlineJudge'
.\.venv\Scripts\python.exe scripts/build_installer.py --source 'dist/auto-update-verified/MagIDE'
```

Nếu cần truyền compiler rõ ràng:

```powershell
.\.venv\Scripts\python.exe scripts/build_installer.py --source 'dist/auto-update-verified/MagIDE' --iscc '.tools/inno/ISCC.exe'
```

Thay đường dẫn `--iscc` bằng vị trí đã kiểm tra. Kết quả cần có:

```text
dist/installer/MagIDE-Setup-0.8.0-windows-x64.exe
dist/installer/MagIDE-Setup-0.8.0-windows-x64.exe.sha256
```

Kiểm tra checksum tại máy:

```powershell
$setupPath = '.\dist\installer\MagIDE-Setup-0.8.0-windows-x64.exe'
$actualHash = (Get-FileHash -LiteralPath $setupPath -Algorithm SHA256).Hash.ToLowerInvariant()
$expectedHash = ((Get-Content -LiteralPath "$setupPath.sha256" -Raw).Trim() -split '\s+')[0]
if ($actualHash -ne $expectedHash) { throw 'SHA-256 không khớp.' }
Write-Output 'SHA-256: OK'
```

File `.sha256` phục vụ đối chiếu thủ công. Updater trong ứng dụng lấy hash từ
trường `digest` của asset trên GitHub, không đọc sidecar này.

## 4. Build lại toàn bộ khi cần

Sau khi có Python, các gói build, Cargo và linker phù hợp:

```powershell
Set-Location -LiteralPath 'D:\UIT_project\MiniOnlineJudge'
.\dev.cmd update-test
.\dev.cmd editor-test
.\dev.cmd ui-test
.\dev.cmd release
.\dev.cmd installer
```

Lệnh `release` build core Rust Release, tạo Python nhúng, build updater riêng và
đóng gói UI bằng PyInstaller vào **`dist/MagIDE`**. Lệnh `installer` mặc định lấy
bundle từ vị trí này. Nó khác đường dẫn bundle vừa kiểm chứng `dist/auto-update-verified/MagIDE`.

Nếu cần chạy từng bước để chẩn đoán:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
cargo build --release --locked
.\.venv\Scripts\python.exe scripts/build_embedded_python.py
.\.venv\Scripts\python.exe scripts/build_portable.py
.\.venv\Scripts\python.exe scripts/build_installer.py
```

Dừng nếu một bước trả lỗi; đừng tiếp tục dùng bundle cũ và đặt tên phiên bản mới.
Nếu `cargo` báo thiếu `link.exe`, hoàn tất Visual Studio C++ Build Tools/SDK cho
MSVC, rồi mở terminal phát triển phù hợp. Máy đã cấu hình GNU toolchain/GCC tốt
có thể dùng lại cấu hình đó; không bắt buộc đổi toolchain chỉ vì thêm updater.

## 5. Thử bộ cài thật trước khi phát hành

Dùng máy thử hoặc VM Windows x64 để dễ quan sát và tránh lẫn hồ sơ đang làm việc.
Đóng các phiên MagIDE đang chạy trước khi thử cài đè.

1. Chạy `MagIDE-Setup-0.8.0-windows-x64.exe` và hoàn tất cài đặt.
2. Mặc định app ở `%LOCALAPPDATA%\Programs\MagIDE`; kiểm tra shortcut, mở app,
   editor, Gam và chạy code/chức năng có sẵn.
3. Tạo một bản nháp chưa đặt tên và thay một cài đặt dễ nhận biết. Đóng/mở app,
   kiểm tra bản nháp/cài đặt còn nguyên.
4. Chạy lại bộ cài vào cùng vị trí để xác nhận cài đè và mở app vẫn được.
5. Thử gỡ cài từ Windows Settings trên máy thử; kiểm tra app được gỡ, bài làm
   bên ngoài thư mục cài và hồ sơ người dùng vẫn còn.

Các bước này kiểm tra installer, chưa chứng minh Update qua GitHub. Bài kiểm tra
hai phiên bản thật nằm ở mục 8. Workflow hiện cũng cài hai lần và smoke app,
nhưng cần chạy thành công trên GitHub mới có kết quả CI thực tế.

## 6. Đưa thay đổi vào GitHub

### 6.1. Repo và đăng nhập

Repo dùng updater cần truy cập công khai: **https://github.com/mage19vn/magIDE**.
Updater hiện không đăng nhập GitHub và không nhúng token. Nếu repo mã nguồn cần
giữ private, cần chọn repo release public riêng và sửa cấu hình/workflow trước;
không thể dùng nguyên endpoint hiện tại cho người dùng chưa đăng nhập.

Đăng nhập bằng Git for Windows/Git Credential Manager khi `git push` yêu cầu,
hoặc cài GitHub CLI và đăng nhập:

```powershell
gh auth login
gh auth status
```

Không ghi token hoặc API key vào mã, Markdown hay workflow. Workflow dùng
`github.token` được GitHub cung cấp, đã khai báo `contents: write`.

### 6.2. Chọn đúng thư mục Git

Kiểm tra trước; nếu thư mục hiện tại đã là checkout thì dùng checkout đó:

```powershell
git -C 'D:\UIT_project\MiniOnlineJudge' rev-parse --show-toplevel
git -C 'D:\UIT_project\MiniOnlineJudge' remote -v
```

Nếu chưa có `.git`, lấy repo về một **thư mục mới** để giữ lịch sử remote:

```powershell
git clone https://github.com/mage19vn/magIDE.git 'D:\UIT_project\magIDE-release'
```

Không clone đè vào thư mục đang chứa dự án. Sao chép phần mã cần phát hành từ
`MiniOnlineJudge` sang checkout mới. Ví dụ sau không dùng `/MIR` và không xóa
tệp remote; kiểm tra diff để xử lý tệp cũ cần bỏ theo từng trường hợp:

```powershell
$sourceRoot = 'D:\UIT_project\MiniOnlineJudge'
$releaseRoot = 'D:\UIT_project\magIDE-release'
foreach ($folder in @('apps', 'crates', 'scripts', 'docs', 'examples', 'installer', '.github')) {
    robocopy (Join-Path $sourceRoot $folder) (Join-Path $releaseRoot $folder) /E /XD __pycache__ /XF *.pyc *.log
    if ($LASTEXITCODE -ge 8) { throw "Sao chép lỗi: $folder" }
}
$rootFiles = @('.gitignore', 'Cargo.toml', 'Cargo.lock', 'package.json', 'requirements.txt',
               'requirements-build.txt', 'run.py', 'dev.cmd', 'dev.local.example.ps1',
               'README.md', 'THIRD_PARTY_NOTICES.md', 'spec.md', 'MagIDE.spec',
               'DEVELOPMENT_PLAN.md', 'update_auto.md')
foreach ($name in $rootFiles) {
    $candidate = Join-Path $sourceRoot $name
    if (Test-Path -LiteralPath $candidate) { Copy-Item -LiteralPath $candidate -Destination $releaseRoot }
}
```

Nếu nhờ Codex thao tác checkout mới, mở phiên với `--cd` trỏ vào checkout đó
hoặc cấp thêm `--add-dir 'D:\UIT_project\magIDE-release'` cho phiên hiện tại.

Giữ tài nguyên offline trong `apps/desktop/assets`, các ví dụ và docs mà
`scripts/build_portable.py` liệt kê. Không commit `build`, `dist`, `target`, `.venv`,
`.tools`, `dev.local.ps1`, dữ liệu cá nhân hay các archive phát hành Bầy Mo ở root.
Không bỏ sót thư mục **`.github`** vì nó chứa workflow.

### 6.3. Commit và push

Các lệnh sau giả sử đang dùng checkout mới; đổi đường dẫn nếu dùng checkout khác:

```powershell
Set-Location -LiteralPath 'D:\UIT_project\magIDE-release'
git status --short
git diff --stat
git add apps crates scripts docs examples installer .github .gitignore Cargo.toml Cargo.lock package.json requirements.txt requirements-build.txt run.py dev.cmd dev.local.example.ps1 README.md THIRD_PARTY_NOTICES.md spec.md MagIDE.spec DEVELOPMENT_PLAN.md update_auto.md
git diff --cached --stat
git diff --cached
```

Kiểm tra staged diff đúng phạm vi trước khi commit/push, nhất là cấu hình mẫu và
dữ liệu ví dụ. Nếu Git yêu cầu tên/email, cấu hình danh tính cho checkout này.
Sau khi đồng ý nội dung:

```powershell
git commit -m "Add Windows installer and GitHub auto updates"
git push -u origin HEAD
```

Nếu push bị từ chối vì remote có commit mới, fetch và tích hợp thay đổi trước;
không dùng force push để bỏ qua lịch sử. Nếu một đường dẫn trong `git add` không
tồn tại trong bản dự án của bạn, điều chỉnh danh sách theo `git status`.

## 7. Build và công bố bản đầu 0.8.0 trên GitHub

1. Mở repo → **Settings → Actions → General**, cho phép workflow chạy theo chính
   sách repo. Workflow đã có quyền `contents: write`; nếu tổ chức hạn chế quyền
   token, cần chủ repo/quản trị cho phép tạo release.
2. Có thể chạy thử **Actions → Windows installer → Run workflow** trên nhánh đã
   chứa workflow. Nút chạy thủ công thường cần workflow nằm trên default branch.
3. Chờ job thành công. Tải artifact **MagIDE-Windows-installer**, giải nén rồi thử
   Setup. Chạy thủ công chỉ tạo artifact, **không tạo draft release**.
4. Khi sẵn sàng, tạo tag khớp `APP_VERSION` để workflow build và tạo draft.

Kiểm tra tag chưa tồn tại trước:

```powershell
git tag --list v0.8.0
git ls-remote --tags origin refs/tags/v0.8.0
```

Nếu tag đã dùng, không di chuyển/xóa tag đã phát hành để ghi đè binary. Chọn phiên
bản mới, cập nhật `APP_VERSION`, commit và build lại toàn bộ. Nếu chưa dùng:

```powershell
git tag v0.8.0
git push origin v0.8.0
```

Workflow nằm ở **`.github/workflows/windows-release.yml`**, thực hiện:

1. Đối chiếu tag với `apps/desktop/version.py`.
2. Cài Python packages và Inno Setup, build Rust Release.
3. Chạy kiểm thử updater/editor.
4. Build app, updater và Setup EXE/checksum.
5. Cài hai lần vào thư mục thử trên Windows runner, smoke app, thử gỡ cài;
   chạy thêm `scripts/test_installer.py` để kiểm chứng updater EXE và mở lại app.
6. Upload artifact và tạo **draft release** cho tag.

Mở **Releases**, kiểm tra draft có đúng:

```text
Tag: v0.8.0
MagIDE-Setup-0.8.0-windows-x64.exe
MagIDE-Setup-0.8.0-windows-x64.exe.sha256
```

Thử bộ cài, bổ sung ghi chú rồi nhấn **Publish release**; không đánh dấu prerelease,
chọn làm **Latest** cho bản ổn định. Draft chưa được updater thông báo.
ZIP/tarball mã nguồn GitHub tạo tự động không thay thế Setup EXE.

Workflow hiện dùng `gh release create`, không tự ghi đè draft/release đã tồn tại.
Nếu chạy lại tag mà draft đã có, lấy artifact và cập nhật asset của draft trước
khi publish. Với bản đã công bố, ưu tiên tạo phiên bản mới.

## 8. Kiểm tra Update thật từ 0.8.0 lên 0.8.1

Để kiểm tra đúng tính năng, phiên bản trên GitHub phải **lớn hơn** bản đang cài.
Cài 0.8.0 rồi chỉ publish 0.8.0 sẽ không hiện cập nhật mới.

1. Giữ máy thử đang cài **0.8.0**. Tạo bản nháp và thay cài đặt để đối chiếu.
2. Trong checkout, đổi `apps/desktop/version.py` thành:

   ```python
   APP_VERSION = "0.8.1"
   ```

3. Commit/push rồi tag bản mới:

   ```powershell
   git add apps/desktop/version.py
   git commit -m "Release MagIDE 0.8.1"
   git push
   git tag v0.8.1
   git push origin v0.8.1
   ```

4. Chờ workflow thành công, kiểm tra draft và bộ cài, rồi publish stable Latest.
   Đây sẽ là bản công khai thật; dùng ghi chú rõ ràng và thay đổi đã kiểm tra.
5. Trên máy đang cài 0.8.0, mở **Trợ giúp → Kiểm tra cập nhật…** hoặc chờ khoảng
   8 giây khi khởi động. Tự kiểm tra lặp mỗi 6 giờ nếu tùy chọn đang bật.
6. Xác nhận thông báo **0.8.1**, nhấn **Update** và quan sát tải/cài/mở lại.

Tiêu chí cần xác nhận:

- [ ] Chỉ một lần nhấn Update; installer chỉ hiện tiến độ, không yêu cầu Next.
- [ ] Ứng dụng cũ thoát trước khi thay tệp; app mới mở lại từ thư mục đã cài.
- [ ] Hộp cập nhật của app mới cho biết đang dùng 0.8.1; không báo lại 0.8.1 là bản mới.
- [ ] Cài đặt và bản nháp vẫn còn, không mất bài làm.
- [ ] Hủy tải không chạy installer. Hủy lưu/đóng app cũng không chạy installer.
- [ ] Khi Core/Gam đang làm việc, app chờ người dùng kết thúc tác vụ rồi nhấn Update lại.
- [ ] Mất mạng báo lỗi và cho thử lại; không cài tệp tải thiếu.
- [ ] Gỡ cài không xóa bài làm bên ngoài thư mục app và hồ sơ người dùng.

Có thể kiểm tra metadata công khai trong PowerShell **không đăng nhập**:

```powershell
$latest = Invoke-RestMethod -Uri 'https://api.github.com/repos/mage19vn/magIDE/releases/latest' -Headers @{ 'User-Agent' = 'MagIDE-release-check' }
$latest | Select-Object tag_name, draft, prerelease
$latest.assets | Select-Object name, size, digest, browser_download_url
```

Asset EXE cần có `digest` dạng **`sha256:` + 64 ký tự hex** và đúng tên
`MagIDE-Setup-<phiên bản>-windows-x64.exe`. App từ chối cài nếu GitHub chưa cung cấp
digest. Giữ AppId trong `installer/MagIDE.iss` và endpoint repo trong
`apps/desktop/updates.py` ổn định giữa các phiên bản.

## 9. Xử lý lỗi thường gặp

### Codex hoặc pip vẫn bị chặn mạng

Thử từ terminal Windows bình thường, ngoài agent:

```powershell
Invoke-WebRequest -Uri 'https://api.github.com/repos/mage19vn/magIDE/releases/latest' -Headers @{ 'User-Agent' = 'MagIDE-release-check' } -UseBasicParsing
.\.venv\Scripts\python.exe -m pip index versions PyInstaller
```

HTTP 404 từ GitHub nghĩa là đã kết nối được, nhưng chưa có stable release công khai
hoặc repo chưa truy cập được. `WinError 10013`/socket bị cấm là lỗi quyền mạng khác.
Nếu ngoài agent được nhưng trong agent không được, mở lại CLI trực tiếp bằng lệnh
đầu file và kiểm tra chính sách quản trị/permission profile đang áp dụng. Cờ CLI
không ghi đè hạn chế quản trị bắt buộc. Nếu ngoài agent cũng không được, kiểm tra
mạng/proxy của máy hoặc nhờ quản trị mạng; không tắt kiểm tra TLS để vượt lỗi.

### `codex` bị Execution Policy chặn hoặc chưa có Codex CLI

Dùng `codex.cmd`. Nếu chưa có CLI, cài Node.js/npm rồi:

```powershell
npm.cmd install -g @openai/codex
codex.cmd login
codex.cmd --version
```

Mở terminal mới nếu PATH chưa cập nhật. Không cần đổi Execution Policy toàn hệ
thống chỉ để dùng shim npm. Nếu không nhận `--no-daemon`, kiểm tra/cập nhật CLI hoặc
bỏ riêng tùy chọn đó; vẫn giữ tùy chọn sandbox/quyền mạng tương ứng.

### `Inno Setup compiler missing`

Cài Inno Setup có compiler, kiểm tra `Test-Path` rồi truyền `--iscc` đúng vị trí.
Thông báo này không phải lỗi mã Python của updater.

### `Incomplete application bundle`

`--source` phải trỏ vào thư mục chứa **MagIDE.exe và `_internal`**, không trỏ vào
thư mục cha. Bundle cần `_internal/MagIDEUpdater.exe` và `_internal/magide-core.exe`.
Build lại bằng `scripts/build_portable.py` nếu đang dùng bản cũ thiếu updater.

### Không có thông báo cập nhật

Kiểm tra repo public, stable release đã publish và được đặt Latest; tag đúng
`vX.Y.Z`; version mới lớn hơn version cài; asset đúng tên/digest. Kiểm tra tùy chọn
**Trợ giúp → Tự kiểm tra phiên bản mới**, hoặc kiểm tra thủ công.
Bản chạy bằng `python run.py` chỉ kiểm tra/thông báo, không tự cài đè môi trường phát triển.

### Workflow thất bại

Mở **Actions → lượt chạy → bước đỏ**, đọc log đầu tiên thất bại. Kiểm tra:
phiên bản tag, pip packages ghim, tài nguyên offline đã commit, Cargo.lock, đường
dẫn Inno Setup, quyền token và draft cùng tag đã tồn tại hay chưa. Không publish
artifact của lượt build lỗi hoặc đổi tên bộ cài cũ thành phiên bản mới.

### Installer không hoàn tất hoặc app không mở lại

Xem `updater.log` và `setup.log` trong thư mục `update-*` thuộc Qt CacheLocation
của MagIDE. Có thể xem đường dẫn cache trên máy build bằng:

```powershell
.\.venv\Scripts\python.exe -c "from PySide6.QtCore import QCoreApplication,QStandardPaths; a=QCoreApplication([]); a.setOrganizationName('Mage'); a.setApplicationName('MagIDE-PySide6'); print(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))"
```

Kiểm tra app cũ/phiên MagIDE khác đã thoát, thư mục cài còn ghi được và bộ cài trả
mã thoát gì. Updater đợi PID cũ tối đa 120 giây. Hiện chưa có rollback toàn bộ app;
khi lỗi cần xem log, mở lại app hoặc chạy bộ cài đã kiểm tra.

## 10. Quy trình mỗi lần ra bản mới

1. Hoàn tất thay đổi, tăng `APP_VERSION`, chạy test.
2. Commit/push mã; tạo tag đúng phiên bản, không tái sử dụng tag cũ.
3. Chờ workflow xanh; tải và thử installer.
4. Kiểm tra draft release có đúng EXE/checksum, viết ghi chú rồi publish Latest.
5. Thử Update từ một máy đang dùng phiên bản trước và ghi lại kết quả.

Các bản **0.7.2 trở về trước cần cài bộ cài mới một lần**. Sau khi có updater,
người dùng nhận bản mới qua nút Update. Repo release hiện cần public; chứng thư ký
Windows chưa được cấu hình và không phải điều kiện để chạy bộ kiểm tra hash.

Tài liệu liên quan: [hướng dẫn kỹ thuật](docs/auto-update.md),
[báo cáo 0.8.0](docs/reports/0.8.0-auto-update.md),
[workflow](.github/workflows/windows-release.yml),
[Inno Setup](https://jrsoftware.org/inno-setup/downloads),
[cấu hình quyền Codex](https://developers.openai.com/codex/config-reference/).
