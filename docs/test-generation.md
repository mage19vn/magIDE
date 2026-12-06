# Sinh test theo cấu trúc — từ core 0.5.0

Mở **Sinh test…** trong tab soạn đề. Màn hình chính có form bên trái và Input bên phải;
không còn bảng 24 hàng hoặc phải chuyển ba trang mới tạo được test.

1. **Chọn dạng Input**: dãy, số/BigNum, chuỗi, ma trận, hoán vị, cây, đồ thị, DAG,
   danh sách đoạn, dãy kèm truy vấn hoặc cây kèm truy vấn đường đi.
2. **Điền ràng buộc chính**: miền n/q, dữ liệu, số cạnh, trọng số, unique/thứ tự tùy dạng.
   Sơ đồ Input cập nhật ngay để đối chiếu với đề. Miền dữ liệu nhận BigNum như `-10^100`.
3. **Chọn tổng test và cách phủ**: Cân bằng, Ngẫu nhiên hoặc Tải lớn.
   App chọn nhóm phù hợp kiểu dữ liệu, phần còn lại random. Tổng này không gồm 3 mẫu nhập tay.
4. **Tạo và lưu test**: một lần bấm tự kiểm tra preview, validator nếu có, sinh toàn bộ Input,
   chạy lời giải tạo Output và thêm nguyên lô. **Xem trước** là lựa chọn riêng khi muốn kiểm tra trước.

Input thực ở các tab bên phải dùng cùng engine/seed khi tạo thật. Tối đa 4096 byte hiển thị
mỗi preview; dữ liệu đầy đủ vẫn ở artifact/test. Thông số đổi sẽ báo preview cũ.
Test đã có không bị sửa nếu lô mới lỗi hoặc bị Dừng.

## Chọn đúng khuôn

| Dạng | Khuôn có sẵn |
| --- | --- |
| Dãy | `n`, sau đó n phần tử |
| Số / BigNum | Một số nguyên có dấu |
| Chuỗi | `n`, sau đó chuỗi n ký tự |
| Ma trận | `r c`, r hàng c số |
| Hoán vị | `n`, n số liên tiếp không trùng, bắt đầu từ 0 hoặc 1 |
| Cây | `n`, n−1 dòng `u v` hoặc `u v w` |
| Đồ thị / DAG | `n m`, m dòng cạnh, tùy chọn trọng số |
| Đoạn | `n q`, q dòng `l r`, luôn 1≤l≤r≤n |
| Dãy kèm truy vấn | `n q`, dãy, các dòng `1 p x` hoặc `2 l r` |
| Cây kèm truy vấn | `n q`, n−1 cạnh, q cặp đỉnh `u v` |

Đồ thị là đồ thị đơn, không khuyên/trùng cạnh. Cây liên thông và không chu trình; DAG luôn
không chu trình nhờ thứ tự topo. “Liên thông” với đồ thị có hướng là **liên thông yếu**.
Trần cạnh được ghép với sức chứa của n; bật liên thông cần trần ≥ n lớn nhất−1.

Nếu đề dùng thứ tự dòng khác hoặc mã truy vấn khác, chọn **Chỉnh cấu trúc…** để sửa khuôn;
không đổi code lời giải chỉ để khớp preset.

## Phủ test gọn

- **Cân bằng**: min/max, cấu trúc cần thử và random. Cây có đường đi/sao/nhị phân cân bằng;
  đồ thị có ít/nhiều cạnh; truy vấn đoạn có toàn miền và một phần tử.
- **Ngẫu nhiên**: toàn bộ số test được random trong miền.
- **Tải lớn**: phần random dùng kích thước lớn nhất, vẫn giữ luật dữ liệu.
- **Điều chỉnh nhóm…** chỉ hiện nhóm đã chọn. Thêm/bớt, đổi số lượng hoặc kích thước,
  phần dư tự random. Có thể giảm nhóm ngay cả khi tổng đã giảm xuống thấp hơn cấu hình cũ.

Unique/thứ tự cố định được tính đến khi chọn nhóm tự động. Các nhóm không phù hợp miền
vẫn bị validator core từ chối, không sinh dữ liệu sai để đủ số lượng. Nâng cao có bốn phân bố
giá trị: đều, thiên biên, gần 0, theo cụm. Chúng không có nghĩa mọi cây liên thông có xác suất như nhau.

## Nhiều case và ngân sách

Bật **Nhiều case trong một Input (T)** để bọc bất kỳ preset bằng T và khối lặp.
Đặt khoảng T, tổng n và tổng q nếu có. Ví dụ T=1..3, n=1..40, q=1..60,
sum(n)≤80 và sum(q)≤100. App giữ phần ngân sách tối thiểu cho các case chưa sinh.

**Biến & bố cục Input…** có danh sách biến bên trái và khuôn Input chỉnh trực tiếp bên phải.
Mỗi khai báo trả lời: biến tên gì, có ý nghĩa gì, sinh kiểu nào, theo quy tắc nào và nằm đâu.

Ví dụ muốn Input có `n m` ở dòng đầu, dãy `a` ở dòng thứ hai:

| Biến | Sinh dạng | Quy tắc | Vị trí |
| --- | --- | --- | --- |
| n | Số nguyên, vai trò kích thước | 1 ≤ n ≤ 100 | Dòng mới |
| m | Số nguyên | 1 ≤ m ≤ n | Cùng dòng trước |
| a | Dãy số | Độ dài n, mỗi phần tử −100…100 | Một dòng gồm n phần tử |

`n` là một giá trị được sinh trước; nhập `n` vào độ dài của `a` nghĩa là dùng đúng
giá trị n của test đó. Vai trò kích thước không tự tạo dãy: vẫn khai báo a riêng.
Trường **Ý nghĩa** chỉ giúp giáo viên đọc cấu hình, không được in vào Input.
Form có danh sách biến được phép dùng và gợi ý tên khi nhập độ dài / cận.

- Chọn một biến rồi **Thêm biến sau…** để chèn ngay sau nó. **Thêm cuối Input…**
  thêm ở cấp ngoài cùng, kể cả khi đang chọn một biến trong khối lặp.
- Chọn số nguyên và đổi **Bắt đầu dòng mới / Cùng dòng trước** ở bên phải;
  khuôn cập nhật ngay. Dùng ↑/↓ để đổi thứ tự sinh, nhấp đúp để sửa khai báo.
- Chọn khối lặp rồi **Thêm vào khối…**; chọn loại dòng rồi **Thêm cột…**.
  Cột trong bảng luôn cùng dòng. Mỗi lần lặp / mỗi dòng sinh lại các giá trị con.
- Khung chặn lưu nếu độ dài/cận dùng biến chưa có hoặc biến ngoài phạm vi.
  Core tiếp tục kiểm tra cú pháp biểu thức, miền giá trị và quota khi sinh thử.

### Giới hạn là biểu thức toán

Nhập `2^64`, `2^64-1`, `10^5`, `(2+3)*4`, `min(2^10,500)` vào các ô giới hạn.
Hỗ trợ `+ - * / %`, `^` (hoặc `**`), min/max và ngoặc. Phép chia là chia nguyên
cắt về 0; `%` là phần dư tương ứng. Không nhận số thực, số mũ âm hoặc phép chia 0.
Tính bằng số nguyên chính xác, không qua float. Công thức cận/kích thước ở form preset,
khai báo biến và seed được giữ khi lưu/mở lại.
Các ô kích thước, tổng ngân sách, số test và seed cũng nhận công thức; kết quả vẫn phải
nằm trong quota của từng loại (ví dụ seed 0…2^64−1, tối đa 100000 phần tử/trường).

Cận có thể dùng biến được sinh trước: dãy `a` có độ dài `n`, cận dưới `0`,
cận trên `n` biểu diễn **0 ≤ aᵢ ≤ n**, dùng giá trị n thực của từng test/case.
Muốn hoán vị 0…n−1: độ dài `n`, cận `0` và `n-1`, bật **Không trùng phần tử**.
`n^2` cũng dùng được trong cận và độ dài. Trong form cấu trúc, `math` giữ công thức
gốc khi giá trị hằng được chuẩn hóa sang thập phân trong config.

### Tự viết khuôn Input

Tab **Khuôn Input · tự viết** ở popup sinh test cho gõ trực tiếp:

```text
n m
a
```

Tên biến đã khai báo cách nhau bằng dấu cách để cùng dòng; xuống dòng để bắt đầu dòng mới.
`a` tự mở rộng thành toàn bộ phần tử của dãy. Cả số, dãy, chuỗi và hoán vị có thể cùng dòng.
Ma trận/cây/đồ thị/bảng truy vấn sinh nhiều dòng nên đặt riêng một dòng trong khuôn.
Mỗi biến của một phạm vi phải xuất hiện đúng một lần; thứ tự phải giữ các phụ thuộc.
Có thể viết `{n} {m}` thay cho `n m`; dòng trống và dòng bắt đầu `#` được bỏ qua.
Đây là khuôn bố trí biến, không phải source và không chèn literal/vòng lặp tùy ý.

Ví dụ nhiều case đã khai báo trong khối `cases`:

```text
t
cases:
    n q
    a
    queries
```

Main popup áp dụng trực tiếp khuôn khi xem trước/tạo và lưu vào cấu hình.
Trong **Biến & bố cục Input…**, bấm **Áp dụng khuôn vừa viết** hoặc **Lưu** để áp dụng.
Khuôn thiếu/trùng/tên chưa có hoặc sai thụt lề báo lỗi, giữ nguyên phần đang gõ để sửa.
**Khôi phục khuôn tự động** trở về bố cục từ khai báo. Sửa thông số giữ nguyên khuôn tự viết;
chọn preset khác hoặc xác nhận thay cấu trúc sẽ tạo khuôn tự động cho cấu trúc mới.

Các cấu trúc nâng cao:

- Chọn khối lặp để thêm trường con; mỗi lần lặp có phạm vi biến riêng.
- Chọn bảng truy vấn để thêm loại dòng; chọn loại dòng để thêm cột số nguyên.
- Cận có thể tham chiếu biến trước: `min=l`, `max=n` cho cột r; độ dài `n-1`;
  số cạnh `min(300,n*(n-1)/2)`. Hỗ trợ `+ - * /`, ngoặc, `min/max`; không chạy eval.
- Ngân sách theo tên biến: `sum(n)`, `sum(q)`… qua toàn Input, kể cả trong khối lặp.

Ảnh giao diện: [bố cục Input](screenshots/m33-input-layout.png),
[khai báo biến](screenshots/m33-variable.png).

Biểu thức có số học checked, lỗi chia 0/biến chưa có/tràn được báo kèm trường và nhóm test.
Ngân sách dùng min đã biết để dự trữ; đây không phải bộ giải mọi hệ ràng buộc. Các quan hệ
trạng thái thêm/xóa, điều kiện tổ hợp hoặc ngân sách phụ thuộc phức tạp có thể cần file sinh riêng.

## Kiểm tra ràng buộc của đề

Trong **Tùy chọn nâng cao → Validator…**, nạp/dán Python hoặc C++:

- Nhận nguyên Input từ stdin.
- Thoát 0 khi hợp lệ; khác 0 khi từ chối, in lý do ra stderr hoặc stdout.
- Compile một lần/lô, áp dụng cho preview, mọi Input sinh và khi xuất JSON/.in/.out.
- Khi một test bị từ chối, toàn bộ lô không commit. Sửa Input thủ công cũng được kiểm tra lại
  lúc xuất, không tin dấu kiểm cũ. Chẩn đoán nêu test bị lỗi, tối đa 4096 byte.

Đây là cách kiểm tra đúng các luật riêng ngoài khuôn NoCode; validator chỉ kiểm tra các luật
được giáo viên viết. Lời giải mẫu vẫn là nguồn đáp án, không được NoCode tự chứng minh đúng.

**Dùng file sinh** có cùng validator và reference. Seed/count của file được lưu riêng với NoCode.
File chỉ chạy source đã nạp, hỗ trợ stdout hoặc tạo cặp `.in/.out` như trước. Mẫu standalone:
[generate_tree_queries.py](../examples/author/generate_tree_queries.py).

## Mở ví dụ hoàn chỉnh

[TREE_PATHS.magide.json](../examples/author/TREE_PATHS.magide.json) có 3 mẫu nhập tay,
20 test sinh theo cây + truy vấn + nhiều case + ngân sách; lời giải C++/Python và validator.
[Bản học sinh](../examples/author/TREE_PATHS-student.json),
[bản giáo viên](../examples/author/TREE_PATHS-teacher.json).
Hai lời giải được đối chiếu bằng BFS độc lập và chấm AC 23/23; code luôn in 0 trả WA.

Giới hạn: 500 test/gói, Input/Output 1 MiB/test, JSON 16 MiB; mỗi kích thước 0..100000,
ma trận tối đa 100000 ô. Structured có 64 trường/khối, 256 trường tổng, sâu tối đa 6;
ngân sách công việc tối đa 1000000 phần tử/thao tác/Input. Không có trần giá trị 10^18.
Giữ các giới hạn runner/MLE/sandbox đã công bố ở M3.1; không đổi thành hệ thống thi cách ly.

Ảnh: [form đơn giản](screenshots/m32-generator-simple.png),
[cây và nhiều case](screenshots/m32-generator-tree.png),
[preview thật](screenshots/m32-generator-preview.png), [ghép cấu trúc](screenshots/m32-composer.png).

## Hiểu kết quả xem thử

Phần xem thử ghi rõ số Input đã kiểm tra và tổng số test dự kiến. Đây là các Input đại diện, không phải toàn bộ lô. Bấm **Tạo** để sinh đủ Input, chạy lời giải mẫu tạo Output và lưu cả lô.

Di chuột lên mỗi tab Input để xem tình huống sinh, kích thước byte và mã test. Core so sánh hash của Input đầy đủ để cảnh báo các Input xem thử trùng nhau, kể cả khi phần hiển thị bị thu gọn. Cảnh báo chỉ áp dụng cho các Input đã xem thử; không khẳng định toàn bộ lô không trùng. Việc bấm sinh/xem thử lần nữa trong lúc đang chạy được bỏ qua.
