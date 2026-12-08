# Đề và contest đi kèm bản tải về

Mở **Bài toán → Thư viện đề / Contest…** hoặc nút **Chọn bài / Đổi bài** trong khung đọc. Chọn bộ đề trước; **Mở bộ đề** mở toàn bộ, hoặc mở danh sách con và **Mở bài này** để luyện riêng một bài. Thư viện có tìm kiếm/lọc độ khó và nút **Mở từ máy…** cho tệp của bạn.

Nội dung có sẵn được cài cùng ứng dụng, không cần tải từng file từ Internet. Chạy/chấm code sử dụng công cụ C++/Python đã cấu hình trên máy.

Bộ mẫu đầu tiên: **Đề luyện tập mẫu 2027**, gồm DZERO27 với 135 test.
Đây là thư viện các bộ đề để luyện tập offline; thông tin contest được tổ chức theo từng bộ.

## Thêm contest cho bản release tiếp theo

Chuẩn bị các gói giáo viên `.mgj` hoặc JSON đã có đúng ba ví dụ và đầy đủ Output.
Từ thư mục dự án, chạy bằng môi trường Python của dự án và core đã build:

```powershell
.venv/Scripts/python.exe -B scripts/build_contest_bundle.py `
  --id contest-2027-01 `
  --title "Contest luyện tập tháng 1" `
  --description "Bộ đề dành cho học sinh luyện tập offline" `
  --problem duong-dan/A-teacher.mgj `
  --problem duong-dan/B-teacher.mgj
```

Mỗi `--problem` thêm một bài. Lệnh trên tạo thư mục mới dưới `examples/contests/`;
thư mục đã tồn tại sẽ không bị ghi đè. Dữ liệu nguồn của giáo viên được giữ nguyên.
Bộ mới chỉ xuất hiện sau khi toàn bộ các đề đã được kiểm tra và xuất thành công.

Lệnh dùng core để tạo **bản luyện tập**: giữ toàn bộ test để chấm offline, bỏ lời giải,
metadata tác giả, cấu hình sinh và provenance. Trong trình soạn đề cũng có lựa chọn
**Xuất MGJ… → Bản luyện tập · chấm offline, không lời giải** để xuất từng bài.
Khác với bản học sinh chỉ có ba ví dụ, bản luyện tập có thể chấm offline.

## Cấu trúc thư mục

```text
examples/contests/
  demo-2027/
    contest.json
    DZERO27.mgj
  contest-2027-01/
    contest.json
    A.mgj
    B.mgj
```

`contest.json` là mục lục nhỏ, không chứa test hoặc lời giải:

```json
{
  "format": "magide.contest",
  "schema_version": 1,
  "id": "contest-2027-01",
  "title": "Contest luyện tập tháng 1",
  "description": "Bộ đề dành cho học sinh",
  "problems": [
    {"id": "A", "title": "Tên bài A", "file": "A.mgj"},
    {"id": "B", "title": "Tên bài B", "file": "B.mgj"}
  ]
}
```

Có thể sửa tên/mô tả/thứ tự bài trong manifest. Đường dẫn `file` phải trỏ tới file đề
nằm trong cùng thư mục contest hoặc thư mục con. Thư viện chỉ đọc manifest khi mở;
core giải mã và kiểm tra file đề khi người dùng chọn bài. Contest có manifest lỗi
được báo riêng, các contest hợp lệ vẫn sử dụng được.

## Đóng gói

`scripts/build_portable.py` đã thêm toàn bộ `examples/contests` vào tài nguyên ứng dụng
và kiểm tra manifest/file bị thiếu trước khi đóng gói. Quy trình build release hiện có
sẽ mang theo các contest này. Người tải bản mới nhận luôn danh sách đề tương ứng;
không cần chép thủ công vào máy người dùng. Bản portable tìm tài nguyên qua `_MEIPASS`.

Thư mục `examples/contests` chỉ dùng để chứa các bộ luyện tập đã chuẩn bị. Giữ các
bản soạn và gói giáo viên gốc ở thư mục nguồn riêng của bạn.

Chức năng hiện đã kiểm tra ở local, chưa tạo hoặc đăng tải bản phát hành mới.

## Bộ đề một file .mgc

Có thể tạo/mở/sửa bộ đề trực tiếp trong app qua menu **Bộ đề**. Xem [hướng dẫn Contest .mgc](contests.md).
