# Tiến độ bài nộp qua các phiên

App tự ghi **`magide-progress.mgp`** vào cùng thư mục với gói `.mgc`, `.mgj`
hoặc JSON đang làm. Mỗi thư mục làm bài dùng chung một file cho các bài trong đó.
Khi chuyển máy hoặc gửi giáo viên, chép file tiến độ cùng gói đề vào một thư mục;
mở đề bằng MagIDE để đọc lại số lần nộp, AC đã đạt và lịch sử kết quả.

Mỗi lần nộp lưu thời gian, ngôn ngữ, verdict/trạng thái và số test đạt/tổng số test.
Không lưu code, hash code, input/output hay diagnostic. Nếu đã từng AC rồi nộp WA,
bài vẫn được đánh dấu đã AC, đồng thời hiển thị lần gần nhất là WA. Phiên bị ngắt
khi đang chấm được giữ là **Chưa hoàn tất**. Lần gửi bị từ chối trước khi core nhận
không được tính là bài nộp.

Tổng quan bộ đề đọc tiến độ khi mở MGC. Từng trang đề hiện số lần nộp, trạng thái
AC và kết quả gần nhất; tab **Bài nộp** đọc lại lịch sử sau khi mở đề. Lịch sử gọn
không khôi phục bảng chi tiết từng test của phiên chấm cũ.

**Xuất riêng bài** và **Lưu bản sao/Xuất đề công khai** sang thư mục khác mang theo
bản ghi tiến độ của bài đó. Nếu nơi nhận đã có tiến độ, app gộp lịch sử và giữ AC;
xuất lại cùng dữ liệu không nhân đôi số lần nộp. Các gói đề không bị sửa khi nộp bài.

## Key nhận diện bài

`progress_key` gồm 32 ký tự hex thường, độc lập tên file, đường dẫn, MGJ1/MGJ2 và
vị trí trong MGC. Bản soạn mới tạo key riêng, giữ nó qua chỉnh sửa và xuất các bản
giáo viên/học sinh/luyện tập. Manifest MGC cũng lưu key mỗi bài; khi đọc kiểm tra
key khớp gói MGJ bên trong. Manifest và gói cũ chưa có key vẫn được hỗ trợ.

Với gói cũ, app tính BLAKE2s-128 từ JSON canonical của `id`, `title`, `statement_md`,
`checker`, `io`. Cách này khớp bản giáo viên, bản công khai và view từ core; không
phụ thuộc test ẩn hay lời giải. Thay nội dung các trường này trong gói cũ tạo key
mới; bản có `progress_key` giữ nguyên định danh đã khai báo.

## Một tab code cho mỗi bài

App tìm tài liệu đang mở theo cùng key trước khi tạo editor. Mở lại đề, mở lại bộ
đề hoặc chuyển giữa MGC và MGJ của cùng bài đưa về tab code sẵn có, giữ nguyên code,
undo và con trỏ. Nếu đã đóng tab thì lần mở bài tiếp theo tạo một tab mới.
Key cũng đi cùng bản nháp trong cơ chế recovery hiện có, để tab code đã khôi phục
được nhận ra. File tiến độ không chứa các bản nháp này.
Nếu đã mở một file code chưa gắn với bài nào trước khi mở đề lần đầu, app dùng
file code đó làm bài giải, giữ nguyên đường dẫn và nội dung đang sửa.

## Định dạng file MGP1

Header `MGP1\n`, tiếp theo là zlib level 9 của JSON gọn:

```json
{"0123456789abcdef0123456789abcdef":[1,[[1800000000,2,0,10,1],[1800000010,1,10,10,1]]]}
```

Mỗi key ánh xạ tới `[flags, attempts]`. Bit 0 của `flags` là đã từng AC.
Mỗi bài nộp là `[Unix seconds, status code, passed, total, language]`.
Ngôn ngữ: Python `1`, C++ `2`. Mã trạng thái theo thứ tự:

| Mã | Trạng thái |
|---|---|
| 0 | Chưa hoàn tất |
| 1 | AC |
| 2 | WA |
| 3 | TLE |
| 4 | RE |
| 5 | CE |
| 6 | OLE |
| 7 | Đã hủy |
| 8 | Lỗi gói đề |
| 9 | Lỗi hệ thống/công cụ |

Ví dụ kiểm thử ba lần nộp có file dưới 180 byte. Lịch sử không bị cắt tự động;
giới hạn dữ liệu giải nén 32 MiB. Ghi nguyên tử bằng QSaveFile, khóa khi cập nhật
bằng QLockFile và đọc lại trước mỗi lần sửa để các cửa sổ không ghi đè nhau.
File hỏng/không ghi được được báo trên giao diện; app giữ file gốc.

Kiểm tra: `scripts/test_submission_progress.py`, `scripts/test_mgc.py`,
`scripts/test_m2.py`, `scripts/test_m3.py` và unit test Rust.
