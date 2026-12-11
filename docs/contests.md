# Bộ đề Contest · định dạng .mgc

Menu **Bộ đề → Tạo bộ đề (Contest)…** cho phép gom nhiều gói đề đã xuất vào một file.
Nhập tên, giới thiệu và thời lượng dự kiến; thêm các file `.mgj` hoặc `.json`, sắp xếp
thứ tự bằng **Lên / Xuống**, rồi **Lưu bộ đề .mgc…**. Mã bài phải khác nhau, tối đa 500 bài.
Bản soạn `.magide.json` cần xuất thành gói đề trước khi thêm.

**Mở bộ đề .mgc…** hoặc **Ctrl+Alt+C** mở tổng quan các bài. Cũng có thể dùng Ctrl+O.
Danh sách gọn hiển thị ký hiệu A/B/C, tên, mã, độ khó và trạng thái từng bài. Chọn một dòng để đọc; dùng ô chọn bài hoặc mũi tên trước/sau để chuyển bài. **Danh sách** đưa về tổng quan và giữ bộ lọc đang dùng. Mỗi bài vẫn có tab code riêng.
Trình đọc giữ Markdown, mục lục, cỡ chữ, ví dụ/copy Input và chấm offline như khi mở
một gói `.mgj`. Kết quả nộp và AC được lưu qua các phiên trong file
`magide-progress.mgp` cạnh gói đề; chép file này cùng đề để chuyển máy hoặc gửi
giáo viên. Mỗi bài chỉ mở một tab code, mở lại đề sẽ quay về tab sẵn có. Thời lượng
chỉ là thông tin dự kiến, không tự chạy đồng hồ hoặc tính bảng xếp hạng.

Chi tiết key dùng chung MGC/MGJ và định dạng lưu gọn: [Tiến độ bài nộp](submission-progress.md).

Menu **···** cạnh ô chuyển bài có **Xuất riêng bài đang đọc…**, **Sửa bộ đề…** và mở nguồn khác. Xuất riêng giữ nguyên gói bài; Sửa bộ đề mở lại danh sách để
thêm/bỏ/sắp xếp bài và lưu file. Muốn chỉnh nội dung một bài, xuất riêng `.mgj`,
mở bằng trình soạn đề hiện có rồi xuất lại, thay gói đó trong bộ đề. Những file
`.mgj` nguồn không bị thay đổi khi đóng gói. Bộ đề giữ đúng bản nguồn đã chọn,
kể cả lời giải nếu nguồn là gói giáo viên. Có thể chọn bản luyện tập đã xuất để
đóng bộ đề có chấm offline mà không kèm lời giải.

Bộ mẫu: **Bộ đề → Mở bộ đề mẫu**, gồm DZERO27 (135 test) và SUM2 (6 test).
File [practice.mgc](../examples/contests/practice.mgc) có kích thước 11.057 byte,
so với tổng 135.142 byte của hai `.mgj` trước khi nén, giảm khoảng 92%.

## Cấu trúc MGC1

- Header `MGC1\n`, SHA-256 dạng 64 ký tự hex và ký tự xuống dòng.
- Phần còn lại là ZIP/DEFLATE: `manifest.mgj` và `problems/0000.mgj`, `0001.mgj`…
- Manifest dùng MGJ2 của Rust, ghi tên, mô tả, thời lượng và thứ tự/mã/SHA-256/dung lượng từng bài.
- Các gói `.mgj` giữ nguyên từng byte. Nhập JSON sẽ chuyển sang MGJ2 trước khi nén.
- SHA-256 kiểm tra cả container và từng bài; các bài được kiểm tra bằng đúng schema
  Rust dùng cho bộ chấm. File lỗi không thay bộ đề đang mở.

MGJ là biểu diễn mã hóa có thể đảo ngược, không dùng mật khẩu hoặc khóa bí mật.
MGC dùng biểu diễn đó cùng nén DEFLATE; checksum phát hiện hỏng dữ liệu, không phải
chữ ký xác thực hoặc bảo mật nội dung.

Giới hạn: file `.mgc` 128 MiB, tổng nội dung giải nén 256 MiB, manifest MGJ 4 MiB,
JSON mỗi bài 16 MiB. Chỉ chấp nhận tên file cố định; không giải nén theo đường dẫn
của archive, không chấp nhận symlink, entry trùng hoặc file ngoài danh sách.
Đọc/nén/kiểm tra chạy nền; file lưu được ghi nguyên tử bằng QSaveFile.

## Tạo từ dòng lệnh

```powershell
.venv/Scripts/python.exe -B scripts/build_mgc.py --title "Luyện tập" --duration 90 --problem A.mgj --problem B.mgj --output LuyenTap.mgc
```

Build core mới trước khi dùng: `cargo build --locked` (máy GNU dùng
`cargo +stable-x86_64-pc-windows-gnu build --locked`). Kiểm thử:
`.venv/Scripts/python.exe -B scripts/test_mgc.py`.
## Độ khó theo sao và bộ MAG_BS

App dùng `difficulty_stars` là số nguyên từ **0 đến 6**. Bài chưa xếp hạng giữ giá trị
rỗng/không có trường này và hiện **Chưa xếp sao**; không tự đổi thành 0 sao.
0 sao dành cho nhập/xuất, phép tính trực tiếp như A+B. Trong trình soạn, chọn tại
**Giới hạn / Input-Output → Độ khó**. Mức sao được lưu trong bản soạn, gói MGJ,
bản học sinh, bản giáo viên và bộ MGC.

Trình đọc hiển thị độ khó cạnh mã bài; thông số bổ sung nằm trong **Thông tin**. Tổng quan Contest và Thư viện có bộ lọc theo
0–6 sao hoặc Chưa xếp sao. Chọn dòng tên bộ đề trong thư viện để mở cả MGC;
chọn dòng bài con để mở riêng MGJ.

**Bộ đề → Bò và Mây · 25 bài MAG_BS (1–3 sao)** mở bộ đã cài sẵn, không cần mạng:

| Mã bài | Độ khó | Số bài |
|---|---|---:|
| MAG_BS01–MAG_BS06 | 1 sao | 6 |
| MAG_BS07–MAG_BS18 | 2 sao | 12 |
| MAG_BS19–MAG_BS25 | 3 sao | 7 |

25 bài giữ nguyên các câu chuyện dài đã duyệt, mỗi bài có 3 ví dụ trong app,
cùng các test riêng để chấm offline. Tổng cộng **559 test**; lời giải tham chiếu
C++17 và Python đều đã được nộp qua bộ chấm Rust thực và đạt toàn bộ test.
Các bài số thực dùng checker `float`, sai số tuyệt đối 0.00001 và sai số tương đối 0;
không so đáp án số thực như chuỗi token. Checker không chấp nhận NaN/vô cực.

Bản luyện tập: `examples/contests/mag-bs/MAG_BS.mgc`, kèm 25 gói MGJ riêng.
Bản giáo viên: `examples/author/mag-bs/MAG_BSxx-teacher.mgj`, có lời giải C++
và chứng minh riêng cho 5 bài toán; các phần này không được đưa vào gói luyện tập.
Dữ liệu nguồn của bộ đề nằm ở `examples/author/mag-bs/statements.json`.
Bài SUM2 (A+B) ở **Thư viện → Khởi động · 0 sao** là mốc nhập/xuất cơ bản.

Tạo lại và đối chiếu toàn bộ bộ đề:

```powershell
.venv/Scripts/python.exe -B scripts/build_mag_bs.py
.venv/Scripts/python.exe -B scripts/verify_mag_bs.py
.venv/Scripts/python.exe -B scripts/test_difficulty.py
```

`build_mag_bs.py` tạo test biên/ngẫu nhiên/stress với seed cố định, đối chiếu C++
với đáp án tính độc lập trước khi ghi gói, rồi cập nhật manifest và MGC.
`verify_mag_bs.py` chấm lại cả hai ngôn ngữ bằng core. Các báo cáo lưu tại
`build/mag-bs-integration/`. Tính năng được đóng gói trong MagIDE 0.10.0, kèm bộ contest MAG_BS để mở và chấm offline.

## Luồng đọc và mở đề

- **Chọn bài / Đổi bài** mở thư viện; menu bên cạnh có **Mở bài / bộ đề từ máy…** cho `.mgc`, `.mgj`, `.json`.
- Thư viện bắt đầu ở cấp bộ đề. **Mở bộ đề** mở toàn bộ nếu có file `.mgc`; bộ chỉ có bài riêng dùng **Xem các bài**, sau đó **Mở bài này**.
- Tìm kiếm hoặc lọc độ khó tự mở danh sách kết quả. Mục bị ẩn bởi bộ lọc không thể mở bằng nút chính.
- Khi mở Contest, khung hiển thị tiến trình kiểm tra ngay tại chỗ. Nếu thất bại, nội dung/bộ đề đang làm được giữ và lỗi hiện trong khung.
- Khi đọc, chỉ có một hàng điều hướng; tiến độ chung nằm ở tổng quan. Mục lục dùng menu trong trang đọc, không có hai sidebar cạnh nhau.
- Đề bài / Ví dụ / Bài nộp giữ vai trò riêng. Nút **Thông tin** chứa bộ test, giới hạn và cách nhập/xuất; **Nộp bài** ở chân khung.

Ảnh giao diện: [Thư viện](screenshots/reading-library.png), [Tổng quan Contest](screenshots/reading-contest-list.png), [Đọc đề](screenshots/reading-problem.png), [Khung hẹp](screenshots/reading-problem-narrow.png).

Kiểm chứng UI mới: 73 test trong 8 bộ kiểm tra đều qua, cùng startup smoke và release smoke dùng Rust core thật. Log: `build/reading-redesign`. [Thư viện khung rộng](screenshots/reading-library-wide.png).
