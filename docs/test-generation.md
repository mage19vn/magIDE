# Sinh test NoCode trong MagIDE

Trong tab soạn đề, mở **Sinh test…** rồi chọn **NoCode**. Bảng biến và Sơ đồ liên kết dùng chung cấu trúc, lựa chọn và lịch sử. Chuyển chế độ giữ nguyên seed và nhóm test. MagIDE ghi nhớ chế độ gần nhất và kích thước từng vùng.

## Tạo Input từ đầu

Mở menu **•••** và chọn **Tạo từ đầu**. Bấm **+ Thêm** bốn lần, chọn kiểu tương ứng và điền các dòng sau.

| Tên | Kiểu | Kích thước | Cận hoặc cột |
| --- | --- | --- | --- |
| n | Số nguyên | 1 | 1 đến 10^5 |
| A | Dãy số | n | -10^9 đến 10^9 |
| q | Số nguyên | 1 | 1 đến 10^5 |
| queries | Truy vấn | q | l từ 1 đến n, r từ l đến n |

Chọn từng cột dưới queries để sửa cận. Muốn sinh nhiều dạng, đặt tiền tố cho dạng đầu và bấm **+ Dạng truy vấn**. Dùng **+ Cột** để khai báo thêm số nguyên. Chẳng hạn, đặt các tiền tố 1, 2, 3 và các cột tương ứng là `i x`, `l r`, `l r k`. Mỗi dạng có phạm vi riêng. Để thử nhanh, giảm n và q xuống 10 trước khi tạo lô. Input thật vẫn chịu giới hạn 1 MiB mỗi test.

## Ràng buộc Input

Trong Bảng biến hoặc Sơ đồ liên kết, chọn **Ràng buộc**. Mỗi dòng là một điều kiện bắt buộc. Thêm nhiều dòng để kết hợp các điều kiện. Nhấn **×** để bỏ một dòng, sau đó lưu. Ctrl+Z hoàn tác toàn bộ lần sửa.

| Biến | Vế trái | Điều kiện | Vế phải | Kết quả |
| --- | --- | --- | --- | --- |
| m | n * m | ≤ | 100000 | Giới hạn số ô, với n ≥ 1 |
| A | A | Chẵn | | Mỗi phần tử chẵn |
| A | A | Tổng = | 2 * n | Tổng dãy bằng 2n |
| r | r | > | l | Loại đoạn có hai đầu bằng nhau |
| edges | edges | Chia hết cho | 5 | Mỗi trọng số chia hết cho 5 |

Với ma trận, Tổng áp dụng cho tất cả ô. Với cây và đồ thị, bật trọng số trước. Biến trong biểu thức phải có trong phạm vi hiện tại. Đặt điều kiện giữa hai số nguyên ở số khai báo sau. Ví dụ, với n rồi m, chọn m để đặt n * m ≤ 100000. Tên trong biểu thức được cập nhật khi đổi tên biến.

[Ảnh trình ràng buộc](screenshots/input-builder-rules.png)

## Phủ biên mở rộng

Chọn **Phủ test** rồi **Phủ biên mở rộng**. Khi tất cả biến là số nguyên độc lập có cận hằng, không có bộ lọc hoặc ngân sách, engine liệt kê toàn bộ tích các miền nếu đủ số test. Ví dụ x từ −2 đến 2, y từ 1 đến 3 cần 15 test.

Với cấu trúc khác, engine ưu tiên cực trị, sát biên, −1, 0, 1 và kết hợp cận giữa biến. Tùy kiểu, engine thử dãy tăng giảm, lặp, đối xứng, cây đường đi, sao, cây cân bằng, đồ thị thưa/dày và các dạng truy vấn. Tăng số test để thử thêm tình huống. Mỗi test có tối đa 8 lần thử lại để giảm trùng. Miền nhỏ vẫn có thể sinh trùng.

Ràng buộc miền nâng cao dùng giá trị 64 bit có dấu. Biểu thức được tính bằng số nguyên 128 bit có kiểm tra tràn. BigNum vẫn dùng cận thông thường. Một số tổ hợp cần thử lại, ví dụ tổng cố định kèm nhiều giá trị bị loại. Engine dừng theo ngân sách hoặc sau 64 lần thử mỗi Input. Khi đó, hãy thu hẹp miền hoặc biểu diễn điều kiện bằng cận trực tiếp. Thử hết ngân sách không chứng minh bài toán vô nghiệm. Dùng validator để kiểm tra các luật riêng như quan hệ giữa nhiều dòng hoặc trạng thái sau truy vấn.

## Xem và sinh test

**Mẫu trực tiếp** dùng Rust để sinh mẫu đầu tiên của nhóm đầu, tối đa 80 dòng và 4096 byte. Mẫu lớn có thể giảm kích thước trước khi sinh. Dòng thông tin cho biết khi mẫu đã rút gọn hoặc đã cũ. Bấm một dòng để chọn biến. Bấm tiếp để chuyển qua các biến cùng dòng. **Đổi mẫu** dùng seed tạm và nhóm ngẫu nhiên, giữ seed tạo lô. **Sao chép Input** chỉ chép phần hiển thị.

**Xem trước lô** chạy bước kiểm tra của trình sinh, gồm validator nếu bật. Chọn lời giải mẫu rồi bấm **Tạo và lưu test** để sinh đủ Input và Output. Nếu lô lỗi hoặc bị dừng, các test cũ được giữ nguyên.

## Chọn đúng khuôn

**Khởi tạo từ mẫu** nạp cấu trúc có sẵn. Mở **Thông số mẫu** để sửa nhanh các giới hạn chung. Khi sửa trực tiếp từng biến, MagIDE chuyển sang cấu trúc tùy chỉnh.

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

Trong **Thông số mẫu**, bật **Nhiều case trong một Input (T)** để bọc bất kỳ preset bằng T và khối lặp.
Đặt khoảng T, tổng n và tổng q nếu có. Ví dụ T=1..3, n=1..40, q=1..60,
sum(n)≤80 và sum(q)≤100. App giữ phần ngân sách tối thiểu cho các case chưa sinh.

Để tạo thủ công, thêm số nguyên T, sau đó thêm **Khối lặp** với số lần lặp T. Chọn **+ Biến con** để thêm trường hoặc khối lặp lồng nhau. Đặt **Tổng tối đa** cho biến cần giới hạn trong cả Input.

Ví dụ muốn Input có `n m` ở dòng đầu, dãy `a` ở dòng thứ hai:

| Biến | Sinh dạng | Quy tắc | Vị trí |
| --- | --- | --- | --- |
| n | Số nguyên, vai trò kích thước | 1 ≤ n ≤ 100 | Dòng mới |
| m | Số nguyên | 1 ≤ m ≤ n | Cùng dòng trước |
| a | Dãy số | Độ dài n, mỗi phần tử −100…100 | Một dòng gồm n phần tử |

`n` là một giá trị được sinh trước; nhập `n` vào độ dài của `a` nghĩa là dùng đúng
giá trị n của test đó. Vai trò kích thước không tự tạo dãy: vẫn khai báo a riêng.
**Mô tả** chỉ dùng khi chỉnh sửa. Bấm biểu tượng bên phải ô cận hoặc kích thước để chọn biến nguồn.

- **Bảng biến** cho phép nhấp đúp ô để sửa. Dùng chuột phải để chèn, nhân bản hay xóa. Kéo thả trong cùng khối hoặc dùng Alt+↑ và Alt+↓. Insert chèn số nguyên sau dòng chọn, Delete xóa biến.
- **Sơ đồ liên kết** hiển thị mũi tên từ nguồn tới nơi sử dụng. Chọn số nguyên, bấm **Nối biến**, chọn đích rồi chọn thuộc tính cần thay. Kéo node chỉ đổi vị trí hiển thị. Dùng ↑ và ↓ trên thanh công cụ để đổi thứ tự xuất. Kéo nền để di chuyển và Ctrl + cuộn để thu phóng.
- Ctrl+Z hoàn tác, Ctrl+Y làm lại. Nếu biến còn được dùng, đổi nguồn trước khi xóa. Bấm **Tới lỗi** để chọn dòng sai.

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

Trong tab **Khuôn Input**, bạn có thể nhập trực tiếp như sau.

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

Tab **Khuôn Input** áp dụng bố cục hợp lệ vào bảng và sơ đồ. **Khôi phục khuôn tự động** trả lại thứ tự và cách xuống dòng ban đầu. Khi sửa từng biến, bố cục hợp lệ hiện hành trở thành khuôn tự động.

Các cấu trúc nâng cao:

- Chọn khối lặp để thêm trường con; mỗi lần lặp có phạm vi biến riêng.
- Chọn bảng truy vấn để thêm loại dòng; chọn loại dòng để thêm cột số nguyên.
- Cận có thể tham chiếu biến trước. Ví dụ, `min=l`, `max=n` cho cột r; độ dài `n-1`;
  số cạnh `min(300,n*(n-1)/2)`. Hỗ trợ `+ - * /`, ngoặc, `min/max`; không chạy eval.
- Ngân sách áp dụng cho từng tên biến như `sum(n)`, `sum(q)`… qua toàn Input, kể cả trong khối lặp.

Xem [Bảng biến](screenshots/input-builder-table.png) và [Sơ đồ liên kết](screenshots/input-builder-graph.png).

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

## Hiểu kết quả xem thử

Phần xem thử ghi rõ số Input đã kiểm tra và tổng số test dự kiến. Đây là các Input đại diện, không phải toàn bộ lô. Bấm **Tạo** để sinh đủ Input, chạy lời giải mẫu tạo Output và lưu cả lô.

Di chuột lên mỗi tab Input để xem tình huống sinh, kích thước byte và mã test. Core so sánh hash của Input đầy đủ để cảnh báo các Input xem thử trùng nhau, kể cả khi phần hiển thị bị thu gọn. Cảnh báo chỉ áp dụng cho các Input đã xem thử; không khẳng định toàn bộ lô không trùng. Việc bấm sinh/xem thử lần nữa trong lúc đang chạy được bỏ qua.
