# MagIDE — PySide6 + Rust

**Cài đặt trực quan:** bo góc nhẹ, nút chọn cỡ chữ/bảng màu, mẫu code và sơ đồ bố cục xem trước; Lưu/Hủy luôn ở chân cửa sổ. Dùng chung cho Windows và macOS. Xem [hướng dẫn và ảnh minh họa](docs/settings.md).

**Ưu tiên vùng code và mở bộ đề nhanh hơn:** mở tối đa cửa sổ, khung nổi không chia cột editor, Settings gọn hơn; xử lý nhiều bài bằng một worker và cache metadata có kiểm tra nội dung. Xem [ảnh bố cục và số đo trước/sau](docs/reports/workspace-and-contest-performance.md).

**macOS Apple Silicon:** đã có mã port và pipeline preview `.app`/DMG; chưa có bản Mac đã kiểm chứng để tải. Xem [thiết kế](docs/design/macos-preview.md) và [build, kiểm thử, kế hoạch release](docs/macos-release.md). Build native trên Mac bằng `python scripts/build_macos.py`, đóng gói bằng `python scripts/package_macos.py` sau khi cài dependencies trong hướng dẫn.

Giao diện có thể chỉnh bằng JSON, QSS và CSS cho Blockly. Mở **Hiển thị → Giao diện → Mở file cấu hình giao diện…**, sửa rồi chọn **Tải lại cấu hình giao diện**. Xem [hướng dẫn config](docs/ui-config.md) và [mẫu cấu hình](config/ui.example.json).

**[Tải bộ cài MagIDE 0.16.0 cho Windows x64](https://github.com/mage19vn/magIDE/releases/download/v0.16.0/MagIDE-Setup-0.16.0-windows-x64.exe)**
· [Trang phát hành và checksum](https://github.com/mage19vn/magIDE/releases/tag/v0.16.0)

**0.16.0 · Thi LAN** cho phép giáo viên tổ chức ca thi, nhận bài và chấm hàng loạt. Học sinh có thể lưu nháp, gửi lại bài khi có mạng và xem điểm từng bài. [Hướng dẫn giáo viên](docs/thi-lan-giao-vien.pdf) · [Hướng dẫn học sinh](docs/thi-lan-hoc-sinh.pdf) · [Ghi chú phát hành](docs/releases/0.16.0.md)

**0.15.0** bổ sung Bảng biến, Sơ đồ liên kết, ràng buộc và nhóm test biên trong [NoCode](docs/test-generation.md). Bản này cũng sửa lỗi tự tắt khi khôi phục bản nháp. Xem [ghi chú phát hành](docs/releases/0.15.0.md).

**0.14.1:** thêm 25 bài Nén tọa độ trong contest Mây và đoạn băng bị cắt, 625 test offline và bản giáo viên kèm lời giải. Làm mới mô tả contest. Xem [ghi chú phát hành](docs/releases/0.14.1.md).

**0.14.0:** Settings trực quan và gọn hơn, editor dùng trọn vùng làm việc khi mở khung nổi,
mở bộ đề nhanh hơn nhờ worker và cache metadata; sửa Ctrl+C trong terminal Windows.
Xem [ghi chú phát hành](docs/releases/0.14.0.md). Bản Mac sẽ phát hành sau.

**0.13.1:** bố cục Sublime/Tự do, kéo tab chia vùng, trang Code/Đề riêng;
theme có preview và prompt AI trong config; 14 nhóm màu cú pháp đậm; tiến độ nộp
gọn nhẹ đi kèm MGC/MGJ và mở lại đúng tab bài giải. **Ctrl+J** chèn code mẫu đã lưu
vào tab hiện tại; **Ctrl+B** ẩn/hiện thanh thư mục.

Tải EXE rồi mở để cài đặt theo tài khoản Windows. Không cần cài Python hoặc Rust để
mở ứng dụng. Các bản 0.7.2 trở về trước cần cài bản này một lần để nhận updater.
Các lần sau có thể kiểm tra tại **Trợ giúp → Kiểm tra cập nhật…**.

**Cập nhật tự động / 0.10.0:** phát hành bộ cài Windows theo tài khoản người dùng,
kiểm tra phiên bản từ `mage19vn/magIDE` trên GitHub Releases và nút **Update** để tải,
xác minh SHA-256, cài nâng cấp rồi mở lại. Menu **Trợ giúp → Kiểm tra cập nhật…**;
có thể tắt tự kiểm tra. Bản cũ cần cài bộ cài mới một lần.
Build bộ cài: `dev.cmd release`, sau đó `dev.cmd installer` (cần Inno Setup).
Xem [hướng dẫn cài đặt, phát hành và cập nhật](docs/auto-update.md).

**Giao diện mới / 0.11.0:** popup có viền và thanh điều khiển gọn, bỏ nút vuông phóng to; Input/Output có thao tác riêng. Trang đọc đề và mở Contest được sắp lại: thư viện theo bộ đề, danh sách bài gọn, một hàng chuyển bài, thông tin phụ thu gọn. Giữ code riêng từng bài và hiển thị tiến trình/lỗi mở bộ đề ngay trong khung. Xem [hướng dẫn](docs/contests.md), [điều khiển popup](docs/popup-controls.md) và [kế hoạch thiết kế macOS](mac.md) (chưa có bản macOS).

**Gam:** chat bong bóng, Markdown/code/copy, AI qua API và chuyển động pet với tùy chọn **Pet đứng yên**. Xem [hướng dẫn Gam](docs/gam.md). Gam thuộc MagIDE; Bầy Mo đã tách sang [repository riêng](https://github.com/mage19vn/BayMo).

**Kết nối Groq:** chuẩn hóa URL API, kiểm tra giao thức, thay model theo preset và lấy danh sách model bằng API key của người dùng. HTTP trực tiếp; xem [chi tiết](docs/reports/M4.8.1.md).

**Độ khó theo sao (0.10.0):** thang 0–6 sao, có lọc trong thư viện/Contest; bộ Bò và Mây MAG_BS01–25 đi kèm gồm 6 bài 1 sao, 12 bài 2 sao và 7 bài 3 sao, có chấm offline và kiểm tra sai số số thực. Mở trong menu **Bộ đề**.

**Bộ đề .mgc (0.10.0):** menu **Bộ đề** để tạo/mở nhiều bài trong một file có nén, tổng quan dạng thẻ, điều hướng A/B/C và code riêng mỗi bài. Xem [hướng dẫn Contest](docs/contests.md).

Ứng dụng desktop chạy trực tiếp bằng Python. M1 thêm editor nhiều tab, chạy C++17/Python,
Input/Output, Dừng, giới hạn thời gian/output và Debug Python/C++ qua core Rust.
Năm khung Input/Output/Đề bài/Terminal/Debug nổi và thu thành icon, giữ toàn vùng editor.
M2 bổ sung đề JSON tự chứa, hiển thị Markdown và nộp chấm offline C++17/Python.
M3 thêm tab soạn đề Markdown/preview, sinh test bằng file hoặc NoCode và xuất hai bản JSON.
Từ core **0.5.0**, popup sinh test dùng preset và chiến lược phủ gọn, preview cạnh form;
hỗ trợ cây/đồ thị/DAG, hoán vị, truy vấn, khối lặp và validator Input.
Xem [hướng dẫn sinh test mới](docs/test-generation.md).
Core **0.6.0** thêm **Blockly · Ghép khối**: canvas offline, 10 mẫu khởi đầu, số lớn chính xác,
hàm/vòng lặp/set/map, cây/đồ thị, ngân sách nhiều case, preview Input/biến và xuất Python độc lập.
Nhóm **Bit & mặt nạ** có AND/OR/XOR/NOT, dịch bit, đọc/sửa bit, popcount và mặt nạ BigNum.
Xem [hướng dẫn Blockly](docs/blockly.md) và [mẫu đề hoán vị đầy đủ](examples/author/BLOCKLY_PERMUTATION.magide.json).
Xem [hướng dẫn giáo viên](docs/authoring.md) và [báo cáo M3](docs/reports/M3.md).

**Nộp online UniEdu:** menu **Bài toán → Mở DZERO27 trên UniEdu…** hoặc icon quả địa cầu.
Cửa sổ web có chọn nguồn, copy code chưa lưu, phiên đăng nhập tùy chọn và mở trình duyệt ngoài.
Người dùng tự dán/chọn ngôn ngữ/nộp trên website. Xem [hướng dẫn online và giới hạn kiểm chứng](docs/online.md).

C++ hỗ trợ `#include "thuvien.h"` với header tự viết trong cùng thư mục file `.cpp`,
kể cả header trong thư mục con. Lưu file `.cpp` vào thư mục đó và lưu các header trước khi
**Chạy**, **Debug** hoặc **Nộp offline**. Nội dung `.cpp` đang sửa vẫn được dùng dù chưa lưu;
header được đọc từ đĩa. Thư viện cần thêm file `.cpp` để liên kết chưa được tự động biên dịch.

## Soạn đề và sinh test (M3)

1. `dev.cmd build`, `dev.cmd run`; **Tệp → Đề mới** (`Ctrl+Shift+N`) mở tab soạn đề.
2. Nhập tên/mã bài, Markdown bên trái; preview bên phải. **Test mẫu…** nhập tay ba ví dụ
   Input/Output; nhập lời giải C++17/Python qua popup.
3. **Sinh test…**: chọn dạng Input, điền ràng buộc, chọn tổng test và chiến lược.
   Preview ở cạnh form; **Tạo và lưu test** tự kiểm tra rồi sinh bằng một lần bấm.
   Có khối lặp T, ngân sách tổng, cận phụ thuộc, cây/đồ thị/DAG và truy vấn; phần dư tự random.
   Validator C++/Python kiểm tra luật riêng trước khi lưu/xuất. Test sinh nằm riêng với ví dụ.
4. **Bộ test…** sửa/nhập `.in/.out`, tạo lại Output thiếu/cũ và chọn đúng 3 ví dụ.
5. **Xuất JSON…**: học sinh chỉ có đề và 3 ví dụ; giáo viên có mọi test và lời giải để chấm M2.
   **Ctrl+S** lưu bản soạn riêng; hỗ trợ tự lưu và khôi phục như tab code.

Mẫu sẵn: [bản soạn tổng dãy](examples/author/SUM_ARRAY.magide.json),
[bản học sinh](examples/author/SUM_ARRAY-student.json),
[bản giáo viên 23 test](examples/author/SUM_ARRAY-teacher.json).
[Mẫu BigNum DOUBLE_BIG](examples/author/DOUBLE_BIG.magide.json), C++/Python AC 23/23.
[Mẫu nhiều case TREE_PATHS](examples/author/TREE_PATHS.magide.json): cây, truy vấn và validator.
[Hướng dẫn NoCode, file sinh và định dạng xuất](docs/authoring.md).

## Đọc đề và nộp offline (M2)

1. Build core mới bằng `dev.cmd build`, sau đó chạy `dev.cmd run`.
2. Chọn **Bài toán → Mở đề mẫu DZERO27**, hoặc **Mở đề JSON…** (`Ctrl+Alt+O`).
   Khung **Đề bài / Nộp offline** có đề Markdown, ví dụ và bảng kết quả bài nộp.
3. Viết code ở tab đang chọn. **Nộp offline** hoặc `Ctrl+Alt+Enter` chấm snapshot
   hiện tại, kể cả code chưa lưu. **Chạy** (`Ctrl+Enter`) vẫn chỉ chạy với Input tự nhập.
4. Xem tab **Bài nộp**: AC/WA/CE/RE/TLE/OLE, số test đạt, thời gian từng test và compile.
   Chọn test mẫu để so input/đáp án/output; test ẩn chỉ hiện kết quả, thời gian và exit code.
   Có thể sửa code khi chấm; kết quả báo nếu code đã thay đổi sau snapshot. **Dừng** (`Shift+F5`)
   hủy bài nộp, các test chưa chạy không được tính AC.
5. **Lời giải** mở giải thích và code C++/Python. **Mở lời giải trong tab mới** tạo
   tab mới; ứng dụng chỉ chạy lời giải khi bạn chủ động Chạy/Nộp.
6. **Bài toán → Lưu bản sao gói đầy đủ…** giữ cả solution/test; **Xuất đề công khai…**
   bỏ solution, test ẩn và seed sinh test. Bản công khai chỉ đọc đề, không dùng nộp chấm.
   **Lưu kết quả JSON…** xuất kết quả, hash source/gói đề, checker, limits và phiên bản công cụ.

Khung đọc đề có mục lục khi mở rộng, hoặc danh sách **Đi đến mục…** khi khung hẹp.
Dùng **− / +** để đổi cỡ chữ; icon góc phải mở rộng khung đọc, **Esc** thu về.
Nút **Nộp offline** luôn nằm dưới cùng. Tab **Ví dụ** có nút **Sao chép** Input/Output
và **Dùng Input** để đưa ví dụ vào khung chạy thử; nhấn **Ctrl+Enter** khi muốn chạy code.
Ví dụ đã thu gọn sẽ không cho sao chép/dùng dữ liệu thiếu.

Gói mẫu: [`examples/problems/DZERO27.json`](examples/problems/DZERO27.json), chuyển từ
ảnh đề gốc (giữ trong thư mục lưu trữ cục bộ): số 0 tận cùng của N!, N ≤ 10¹⁸, lấy dư 10⁹+7. JSON có đề Markdown,
hai lời giải, 115 test đã sinh sẵn và đáp án. Trong đó 3 test mẫu, còn lại là test biên/ngẫu nhiên
với seed 2027. Sinh lại đúng gói mẫu bằng:

```powershell
.\.venv\Scripts\python.exe scripts/generate_sample_problem.py
```

Mỗi đáp án được kiểm chứng bằng tổng thương khi chia cho 5 và công thức tổng chữ số cơ số 5;
đối chiếu giai thừa thật với N ≤ 200. Bộ test gồm các mốc sát lũy thừa 5, 10¹⁸ và trường hợp cần modulo.
Chế độ IO `auto` nhận stdin/stdout hoặc `DZERO27.INP/OUT`; nếu có tệp OUT, kể cả rỗng,
bộ chấm dùng tệp đó. C++ biên dịch một lần; mỗi test chạy trong thư mục tạm riêng.

JSON schema v1 và giới hạn được mô tả tại [định dạng đề](docs/problem-format.md).
Đây là luồng chấm cục bộ: giới hạn **wall time/output** được giám sát; **bộ nhớ 256 MiB**
là thông tin của đề, chưa chấm MLE. Giới hạn thời gian gồm khởi động runtime. Không có sandbox
cách ly filesystem/network. LaTeX không được render; đề mẫu dùng Unicode và công thức dạng text.
Markdown không tải HTML hoặc ảnh từ file/mạng.

Ảnh M2: [khung đọc đề mới](docs/screenshots/reader-new-wide.png),
[ví dụ có nút sao chép](docs/screenshots/reader-new-examples.png),
[kết quả chấm](docs/screenshots/m2-results.png).

## Bản cập nhật editor và giao diện

Giao diện M4.2 dùng nền trung tính, tab phẳng, control gọn và bộ màu tối/sáng thống nhất.
Khởi động hiện logo MagIDE khoảng 5 giây và phóng lớn dần. Mặc định là các khung nổi độc lập;
bố cục ghim là tùy chọn tại **Cài đặt → Bố cục**.
Cây thư mục có ô lọc tên tệp;
thanh trạng thái hiển thị dòng/cột, độ rộng tab, LF/CRLF, ngôn ngữ và cỡ chữ.

- **Tab** chèn ký tự tab thật (`\t`); **Shift+Tab** giảm thụt lề. Khi chọn nhiều dòng,
  Tab/Shift+Tab áp dụng cả vùng chọn. Giảm thụt lề cũng hỗ trợ code cũ dùng dấu cách.
- **Enter** giữ thụt lề, tăng một mức sau `:` trong Python hoặc `{` trong C++;
  khi con trỏ nằm giữa `{}`, Enter tạo dòng ở giữa và đưa ngoặc đóng xuống dòng riêng.
  Với code Python đã thụt bằng dấu cách, Enter giữ kiểu đó để tránh trộn tab và space.
- Tự đóng ngoặc/dấu nháy, bọc vùng chọn bằng ngoặc/dấu nháy, Backspace xóa cặp rỗng.
  **Home** chuyển giữa vị trí đầu code và đầu dòng.
- **Sửa → Cài đặt editor…** (`Ctrl+,`) đổi phông/cỡ chữ, độ rộng hiển thị tab (1–8 cột),
  tự thụt lề, tự đóng ngoặc, ngắt dòng và hiện khoảng trắng. Cài đặt lưu cục bộ, áp dụng
  cho mọi tab và các lần mở ứng dụng sau. Độ rộng tab không thay ký tự tab bằng dấu cách.
- Tệp mở từ đĩa giữ LF/CRLF; đổi tại **Sửa → Kiểu xuống dòng**. Cài đặt mặc định LF/CRLF
  chỉ áp dụng cho tệp mới. Lưu vẫn dùng UTF-8 và kiểm tra thay đổi ngoài ứng dụng.
- **Tự động lưu** mặc định bật: sau **1 giây ngừng gõ**, ứng dụng lưu mọi tab code/bản soạn đã sửa.
  Tệp có tên được lưu vào file gốc, giữ UTF-8 và LF/CRLF. Tab chưa đặt tên được lưu thành
  bản nháp trên máy và tự khôi phục khi mở lại, cả sau khi đóng app bình thường hoặc app bị thoát đột ngột.
  Khi đóng app, các thay đổi còn lại được lưu ngay; tab chưa đặt tên đã lưu nháp không cần chọn tên file.
  **Ctrl+S** vẫn dùng để đặt tên và lưu bản nháp thành tệp.
- Bật/tắt tại **Tệp → Tự động lưu** hoặc **Sửa → Cài đặt editor…** (`Ctrl+,`);
  lựa chọn được lưu cho lần mở sau. Thanh trạng thái báo **Đã tự lưu**, **Đã lưu nháp** hoặc lỗi.
  Bản nháp nằm trong thư mục dữ liệu người dùng của MagIDE, không nằm trong thư mục dự án.
  Khi file bị sửa/xóa bên ngoài hoặc không ghi được, tự lưu giữ code đang sửa trong bản nháp
  và báo lỗi; dùng **Lưu / Lưu thành** để xử lý. Tab khóa khi debug được lưu nháp, sau debug mới tự ghi file gốc.
  Mỗi cửa sổ giữ bản nháp riêng. Đóng riêng một tab vẫn hỏi lưu/bỏ thay đổi; chọn bỏ sẽ xóa bản nháp của tab đó.
- **Kho mẫu code…** (`Ctrl+Alt+N`) có 5 mẫu C++17/Python: khởi đầu, nhiều test và BFS C++.
- **Chèn code mẫu** (`Ctrl+J`) dùng mẫu cá nhân đã lưu từ các bản trước theo ngôn ngữ hiện tại. Nếu có nhiều mẫu, hỏi một lần rồi nhớ lựa chọn. Không có mẫu cá nhân thì dùng mẫu khởi đầu có sẵn. Chèn tại con trỏ/thay vùng chọn trong tab hiện tại, hoàn tác một bước bằng Ctrl+Z. Mở mẫu khác từ kho để đổi mẫu chèn mặc định.
  Tìm mẫu, xem trước, nhân bản mẫu có sẵn, tạo/sửa/đặt tên/chọn ngôn ngữ/xóa mẫu cá nhân.
  **Lưu thay đổi** lưu kho trên máy; **Mở thành tệp mới** tạo tab chưa lưu.
  **Tệp → Lưu code thành mẫu…** tạo mẫu từ buffer hiện tại. Đóng kho có thay đổi sẽ hỏi lưu.

| Thao tác | Phím tắt |
| --- | --- |
| Tìm lệnh / tra cứu phím tắt | `Ctrl+Shift+P` / `F1` |
| Tìm / thay thế; tìm tiếp / trước | `Ctrl+F` / `Ctrl+H`; `F3` / `Shift+F3` |
| Đi đến dòng | `Ctrl+G` |
| Bật / tắt chú thích dòng | `Ctrl+/` |
| Di chuyển dòng/vùng chọn lên / xuống | `Alt+↑` / `Alt+↓` |
| Nhân bản dòng/vùng chọn lên / xuống | `Shift+Alt+↑` / `Shift+Alt+↓` |
| Xóa dòng/vùng chọn | `Ctrl+Shift+K` |
| Chèn dòng phía dưới / phía trên | `Shift+Enter` / `Ctrl+Shift+Enter` |
| Thụt / giảm thụt lề | `Tab` / `Shift+Tab`, hoặc `Ctrl+]` / `Ctrl+[` |
| Bật / tắt ngắt dòng theo chiều rộng | `Alt+Z` |
| Lưu thành / đóng tab | `Ctrl+Shift+S` / `Ctrl+W` |
| Phóng to / thu nhỏ chữ | `Ctrl++` / `Ctrl+-`, hoặc `Ctrl+lăn chuột` |

`Ctrl+Enter` giữ chức năng **Chạy**. Tìm/thay thế có tùy chọn phân biệt hoa/thường và nguyên từ.
Gợi ý `Ctrl+Space` vẫn dựa trên keyword và từ trong tệp.

Ảnh giao diện: [editor](docs/screenshots/editor-update.png),
[kho mẫu](docs/screenshots/templates-update.png), [cài đặt](docs/screenshots/settings-update.png).

## Chạy mã và Debug

Cần build core Rust trước khi dùng Chạy/Debug. Cấu hình compiler, interpreter và GDB tại
**Chạy → Cấu hình công cụ…**; nút Kiểm tra chạy `--version` bất đồng bộ, timeout 3 giây.
Ưu tiên đường dẫn đã cấu hình, sau đó các biến `MAGIDE_CPP`, `MAGIDE_RUN_PYTHON`, `MAGIDE_GDB`/PATH.
Khi chạy bản portable, cần Python bên ngoài gói cho bài Python và cầu nối debug.

1. Mở hoặc viết mã, chọn **C++17** hoặc **Python**, nhập stdin trong icon Input.
2. **Ctrl+Enter** chạy snapshot, không bắt buộc lưu/ghi đè tệp gốc. Xem stdout trong Output,
   stderr/lỗi compiler trong Terminal. **Shift+F5** hoặc Dừng hủy phiên chạy.
3. **F9** hoặc bấm lề số dòng để đặt breakpoint. **F5** khởi động Debug hoặc Continue.
   **F10** Step Over, **F11** Step Into, **Shift+F11** Step Out. Khung Debug có biến và call stack;
   bấm frame để xem biến của frame đó. Editor nguồn khóa trong phiên debug để khớp snapshot.
4. **Ctrl+F** tìm/thay thế; **Ctrl+Space** gợi ý keyword/từ trong tệp; **Ctrl+lăn chuột** zoom.
   Tab mở nhiều document; menu chuột phải cây tệp tạo/đổi tên/xóa tệp (xóa có xác nhận).

Mỗi lần một chương trình đơn tệp, stdin batch/EOF. Mặc định run 3 giây (đổi 0,1–60 giây trên
toolbar), compile tối đa 30 giây, debug tối đa 30 phút. Tổng stdout/stderr tối đa 8 MiB mỗi pha;
preview và dữ liệu truyền lên UI giới hạn 256 KiB để giữ UI phản hồi. **Lưu stdout…** xuất byte
gốc tới quota 8 MiB; dữ liệu tạm xóa khi chạy phiên mới hoặc đóng app. Output không UTF-8 được
thay ký tự trong preview, không đổi byte khi lưu. Các trạng thái CE/RE/TLE/OLE/hủy/lỗi công cụ
hiển thị riêng, kèm exit code và thời gian. Kết quả có ID snapshot và báo khi mã đã thay đổi.
GDB dùng `-g -O0`; biến tổng hợp ở M1 có thể chỉ hiện kiểu/summary. Breakpoint áp dụng lúc bắt đầu
phiên; chưa có watch expression/conditional breakpoint/debug nhiều luồng hoặc include nhiều tệp.

## Chạy nhanh trên Windows

Đã có Python 3.12 thì chạy tại thư mục dự án:

```powershell
.\dev.cmd setup
.\dev.cmd run
```

`setup` tạo `.venv` và cài PySide6 từ `requirements.txt`, cần Internet lần đầu.
`run` dùng Python trong `.venv`; không cần activate, không build C++ và không cần Qt SDK.
Lần chạy sau chỉ cần `dev.cmd run`. Có thể double-click `dev.cmd` để mở UI.

Nếu muốn dùng Python hiện tại và chạy thẳng tệp:

```powershell
python -m pip install -r requirements.txt
python run.py
```

Không trộn hai interpreter: dependency phải được cài vào đúng Python chạy app.
Khi đã dùng `dev.cmd setup`, lệnh chạy thẳng tương ứng là:

```powershell
.\.venv\Scripts\python.exe run.py
```

Dùng **PySide6-Essentials**: vẫn import `PySide6`, có Qt Core/Gui/Widgets;
chưa tải bundle Addons vì M0 không dùng. Cài gói `PySide6` đầy đủ cùng phiên bản
cũng chạy được. [Chi tiết package chính thức](https://doc.qt.io/qtforpython-6/package_details.html).

## Core Rust

UI mở được khi chưa có Rust/core, thanh trạng thái sẽ ghi rõ. Khi Rust sẵn sàng:

```powershell
.\dev.cmd build
.\dev.cmd run
```

Core → Kiểm tra kết nối: Terminal hiện `Core → pong` khi handshake/ping thành công.
Core mặc định nằm tại `target/debug/magide-core.exe`, sau đó tìm bản Release nếu chưa có Debug.
Với `cargo build` thủ công, dùng thư mục target mặc định hoặc chỉ định đường dẫn:

```powershell
python run.py --core "D:\path\magide-core.exe"
```

UI kết nối bất đồng bộ bằng QProcess, timeout sau 5 giây và không dùng mock core.
Lần đầu Cargo cần tải dependency `serde_json`; `Cargo.lock` khóa dependency Rust.
Nếu Rust MSVC báo thiếu `link.exe`, cài Visual C++ Build Tools hoặc chọn toolchain
GNU có MinGW linker hoạt động. Tham khảo `dev.local.example.ps1` để cấu hình tùy chọn.

Máy đã có GCC/MinGW có thể cài Rust GNU thay vì cài MSVC (chạy ở PowerShell có mạng):

```powershell
& "$env:USERPROFILE\.cargo\bin\rustup.exe" toolchain install stable-x86_64-pc-windows-gnu --profile minimal
.\dev.cmd build
.\dev.cmd m1-test
```

Script chọn Rust GNU đã cài nếu không thấy linker MSVC và có GCC; không đổi default toolchain toàn máy.
Bản M3 đã được kiểm chứng trên Windows với Rust GNU, GCC/GDB và Python; xem
[báo cáo M3](docs/reports/M3.md) để biết các kiểm tra đã chạy.

## Kiểm tra

```powershell
.\dev.cmd doctor
.\dev.cmd ui-test      # Editor/save/open/panels, không yêu cầu Rust
.\dev.cmd editor-test  # Editor, phím tắt, cài đặt, template, tự lưu và khôi phục bản nháp; không yêu cầu Rust
.\dev.cmd core-test    # Rust unit tests, không yêu cầu PySide6
.\dev.cmd debug-test   # Debugger Python/C++ thật; cần GCC/GDB, không cần Rust core
.\dev.cmd m1-test      # Runner Rust + debugger thật; cần core đã build, GCC/GDB
.\dev.cmd m2-test      # JSON/Markdown/nộp offline và verdict thật; cần core M2, GCC/Python
.\dev.cmd m3-test      # Tab soạn đề, sinh NoCode/file, Output và hai loại JSON; cần core M3
.\dev.cmd m32-test     # Recipe phức hợp, validator và UI sinh test gọn; core 0.5.0
.\dev.cmd m33-test     # Khai báo biến, tham chiếu và bố trí các dòng Input
.\dev.cmd m34-test     # Giới hạn toán học, cận theo biến và khuôn Input tự viết
.\dev.cmd m35-test     # Chọn nhiều, xóa test qua bộ lọc và lưu bản soạn
.\dev.cmd test         # UI/editor, Rust, handshake và integration M1/M2/M3
```

Test UI chạy offscreen và không ghi bố cục người dùng. Có thể chạy tương đương:

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe run.py --ui-smoke
```

Kiểm tra thủ công: mở/lưu tệp tiếng Việt, chạy/debug, đọc đề/chấm và khôi phục bố cục.
Mặc định dùng khung nổi; Input và Output tách riêng. Chế độ ghim và các preset của nó chỉ nằm
trong **Cài đặt → Bố cục**; không gộp thành một bộ chọn trên toolbar.
Các khung có nút tách/ghim và thu; state cũ được sao lưu khi nâng cấp.
Xem [hướng dẫn giao diện mới](docs/workbench.md).

## Debug Python

Mở dự án trong VS Code, cài extension Python/Python Debugger, chọn interpreter
`.venv/Scripts/python.exe`, đặt breakpoint ở `apps/desktop/main_window.py`, nhấn F5
với cấu hình **MagIDE (PySide6)** trong `.vscode/launch.json`.
Qt Creator/CMake/GDB không cần cho việc sửa UI. Core Rust là tiến trình riêng.

## Đóng gói

```powershell
.\dev.cmd release
```

Lệnh này build core Release, cài dependency đóng gói vào `.venv` và dùng PyInstaller
tạo `dist/MagIDE/MagIDE.exe`. Phân phối **cả thư mục**, bao gồm runtime Python/Qt
và core; người dùng bản đóng gói không cần tự cài Python/Rust. Cần kiểm chứng bản
portable trên máy sạch trước phát hành.

Nếu đã dùng thử bản C++ cũ, thư mục build CMake cũ không còn được dùng; không cần dọn
để chạy Python. Không có auto-download compiler/runtime bài nộp ở M0.

Xem [báo cáo M3](docs/reports/M3.md), [báo cáo M2](docs/reports/M2.md), [báo cáo M1](docs/reports/M1.md),
[báo cáo M0](docs/reports/M0.md) và [kế hoạch](DEVELOPMENT_PLAN.md).

Giao diện M4.2 đã triển khai: [hướng dẫn](docs/workbench.md), [thiết kế](docs/features/M4.2-uiux-workbench.md)
và [kết quả kiểm chứng](docs/reports/M4.2.md). [Prototype](docs/design/workbench-preview.html) giữ làm tham chiếu thiết kế.
Điều chỉnh [M4.3](docs/reports/M4.3.md): logo phóng lớn trong khoảng 5 giây, bố cục nổi mặc định,
ghim chỉ chọn trong Cài đặt. Bản portable cập nhật: `dist/MagIDE-m43/MagIDE.exe`.
Icon [M4.4](docs/reports/M4.4.md) dùng mẫu **C** đã duyệt. Bản mới nhất: `dist/MagIDE-m44/MagIDE.exe`.
Online [M4.5](docs/reports/M4.5.md) thêm checkbox **Ghi nhớ đăng nhập**, lưu phiên qua các lần mở app.
Bản portable mới nhất: `dist/MagIDE-m45/MagIDE.exe`.
M4.6 gom các icon vào cụm **Công cụ**, bấm thu/hiện cả nhóm, có nhớ trạng thái. Bản mới nhất: `dist/MagIDE-m46/MagIDE.exe`.
Kế hoạch [AG1 — Agent](docs/features/AG1-agent.md) hỗ trợ cả viết code và tạo đề/sinh test; chưa triển khai Agent trong bản này.
UI Agent dự kiến là **Gam**, pet bò có animation, kéo thả trên desktop và chat kiểu bong bóng Facebook;
không cố định trong nhóm Công cụ. Chi tiết tương tác/vòng đời nằm trong kế hoạch AG1.
AG1 dự kiến cho người dùng tự thêm nhiều AI/model/endpoint, chọn một AI, hỏi nhiều AI rồi tổng hợp hoặc phân vai; Gam là đầu mối chat chung, kết quả chạy/test vẫn qua Core thật. Luồng cấu hình và lộ trình nằm ở mục 7–9 của kế hoạch, chưa triển khai trong app.

M4.7 đã thêm **Gam**: ba ngoại hình mới có animation/mây bay, pet kéo thả/chat nổi, nhiều AI và não native tool. Hỗ trợ Chat Completions/Responses/Claude Messages/Ollama; tự đọc ngữ cảnh, đề xuất sửa để duyệt, chạy Core, staging/kiểm chứng test NoCode/file/Blockly rồi duyệt lưu lô. **Ctrl+Alt+G** mở chat; cài đặt tại **Cài đặt → Gam & AI**. Bản portable mới nhất: `dist/MagIDE-m47/MagIDE.exe`. Xem [hướng dẫn](docs/gam.md), [báo cáo](docs/reports/M4.7.md), [preview animation offline](docs/design/gam/preview.html). Cần tự thêm AI/model/API key để dùng dịch vụ thật; các kiểm tra hiện dùng HTTP fixture và Core thật.

### C++17: program not found

C++17 requires an installed MinGW-w64 compiler (`g++.exe`). The app resolves tools from PATH, toolchains beside the portable app (`toolchains/mingw64/bin`, `mingw64/bin`, `mingw/bin`), and common Windows MinGW/MSYS2 locations. Explicit custom tool paths remain authoritative. If a tool cannot start, the result identifies its path and phase; select the installed compiler in Run > Configure tools (Chạy > Cấu hình công cụ). Compiler DLLs are resolved from the compiler directory for Run, Debug, Judge and author jobs. The portable build does not bundle MinGW by default.

### MGJ problem packages

Problem exports now default to `.mgj`, using the Rust two-line delta-position codec with decoding and integrity checks. Legacy JSON remains supported. See [MGJ format, authoring and DZERO27 verification](docs/mgj.md). Example: [student package](examples/problems/DZERO27-student.mgj), [teacher package](examples/problems/DZERO27-teacher.mgj).

### Thư viện đề/contest đi kèm ứng dụng

Người dùng mở **Bài toán → Thư viện đề / Contest…** để chọn đề có sẵn và luyện tập offline.
Các bộ trong `examples/contests` được đóng gói cùng ứng dụng; hiện có DZERO27 với 135 test.
Xem [cách thêm contest cho bản release](docs/bundled-contests.md).

### Mở thư mục làm việc

Ứng dụng khởi động với cây tệp trống, chưa chọn thư mục. Dùng **Tệp → Mở thư mục…**
hoặc nhấn **Ctrl+K**, rồi **Ctrl+O** để chọn. Hộp chọn lần đầu bắt đầu ở Documents;
ứng dụng không tự dùng thư mục chứa EXE làm thư mục làm việc. Hủy hộp chọn giữ nguyên trạng thái hiện tại.

### Terminal tương tác

Mở **Hiển thị → Terminal** hoặc **Ctrl+`** để dùng PowerShell/CMD, nhập stdin cho chương trình,
Ctrl+C, copy/paste và màu ANSI. Tab **Nhật ký** riêng giữ thông báo Run/chấm bài.
Xem [hướng dẫn terminal](docs/terminal.md).

## Cấu trúc dự án

MagIDE chỉ gồm `apps/desktop`, Rust core, công cụ build/test và tài liệu tương ứng.
Bầy Mo ở dự án độc lập `../BayMo`; xem [biên bản dọn dự án](docs/project-cleanup.md).
