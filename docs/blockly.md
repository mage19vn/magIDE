# Sinh test bằng Blockly

Từ MagIDE/core **0.6.0**, mở **Đề mới → Sinh test… → Blockly · Ghép khối**.
Canvas dùng Blockly 13.5.0 được đóng gói trong ứng dụng, hoạt động offline.

![Canvas rộng, khối lớn và thanh công cụ gọn](screenshots/m36-blockly-canvas.png)

Giao diện ưu tiên vùng ghép khối: **Cấu hình** và **Kết quả** là panel mở khi cần, có nút × để đóng.
**Chạy thử** luôn nằm trên thanh công cụ; kết quả tự mở sau khi chạy.
Nút phóng to góc phải hoặc **F11** mở rộng cửa sổ; **Esc** khôi phục kích thước trước đó.

## Bắt đầu trong một phút

1. Chọn **Hoán vị n → Dùng mẫu**. Đổi cận trên của n, ví dụ `10^5`.
2. Khối **Sinh hoán vị** tạo dãy a; độ dài là n, bắt đầu từ 0. Đổi thành 1 nếu đề dùng 1…n.
3. Hai khối **Ghi Input** lần lượt ghi n và a trên hai dòng. Các khối chạy từ trên xuống.
4. Mở **Cấu hình** để chọn tổng test, seed và chiến lược phủ. **Chạy thử** chạy tối đa ba Input thật.
5. Chọn **Lời giải mẫu…** để nhập C++/Python tạo đáp án. **Tạo và lưu test** kiểm tra rồi lưu cả lô.

Lần đầu không cần mở tab Python hoặc viết hàm. Mẫu **Đếm nghịch thế của hoán vị** đã có sẵn:
[bản soạn](../examples/author/BLOCKLY_PERMUTATION.magide.json),
[bản học sinh](../examples/author/BLOCKLY_PERMUTATION-student.json),
[bản giáo viên 15 test](../examples/author/BLOCKLY_PERMUTATION-teacher.json).
Cả lời giải C++ và Python của mẫu đã chấm AC 15/15; đáp án test sinh được đối chiếu thêm bằng đếm cặp trực tiếp.

## Biến, cận và bố trí Input

Ô **biến** là tên kết quả của khối. Một biến chỉ dùng được sau khi khai báo trong phạm vi đang chạy.
Đổi tên bằng menu của biến sẽ cập nhật các công thức tham chiếu trong khối.
Chọn khối để xem các tên có thể dùng ở chân canvas; ô công thức có gợi ý biến theo phạm vi.

| Muốn sinh | Ghép khối / điền trường |
| --- | --- |
| 1 ≤ n ≤ 1000 | Sinh số nguyên n, cận `1` và `10^3`, vai trò Kích thước |
| 0 ≤ aᵢ ≤ n | Sinh dãy a, độ dài `n`, cận `0` và `n` |
| Số vượt 64 bit | Sinh số nguyên x, cận `0` và `2^256-1`, vai trò Giá trị dữ liệu |
| Hoán vị 1…n | Sinh hoán vị p, độ dài `n`, bắt đầu `1` |
| l ≤ r ≤ n | Sinh các đoạn, cận `1` và `n`; hoặc sinh l rồi r với cận dưới `l` |
| n m cùng dòng | Ghi Input với giá trị `[n,m]`, cách ghi Một dòng |
| Mỗi cạnh một dòng | Ghi Input với giá trị `edges`, cách ghi Các dòng của bảng |
| Khuôn tự viết | Ghi theo khuôn, ví dụ hai dòng `{n}` và `{a}` |

Cận và số lượng nhận công thức nguyên chính xác: `+ - * / % ^`, ngoặc, `min`, `max`, `abs`, `gcd`.
`^` là lũy thừa; `/` là chia nguyên hướng về 0. Chỉ số list bắt đầu từ 0.
Không chuyển cận qua JavaScript Number; BigNum vẫn phải vừa quota tài nguyên/Input của ứng dụng.

**Ghi theo khuôn** mở hộp nhập nhiều dòng. Chỉ các chỗ `{tên_biến}` được thay bằng giá trị;
phần chữ/số và xuống dòng do giáo viên quyết định. Muốn biểu thức phức tạp, đặt vào biến trước.
Sinh biến và ghi Input là hai thao tác riêng: có thể dùng một biến nhiều lần hoặc không ghi biến trợ giúp.

## Chọn dữ liệu và nhóm phủ

**Nhóm phủ test** ở khối số/dãy cho phép nhóm biên điều khiển dữ liệu. **Random thuần** phù hợp
biến chọn nhánh, trọng số hoặc dữ liệu không nên bị nhóm biên ép cùng giá trị.
Vai trò Kích thước ảnh hưởng số lượng phần tử; Giá trị dữ liệu giữ vai trò nội dung.

Chiến lược tự phân bổ nhóm theo loại dữ liệu. **Cấu hình → Điều chỉnh nhóm phủ…** cho sửa nhóm và số lượng;
số test còn lại tự thuộc nhóm random. Không tự bỏ test khi nhóm mâu thuẫn với ràng buộc.
Ví dụ nhóm lặp giá trị không thể dùng cho dãy bắt buộc unique; chương trình sẽ báo lỗi.
Phân bố random trong **Cấu hình → Tùy chọn chạy nâng cao** có đều, ưu tiên cận, gần 0, tập trung thành cụm.
Với dãy random theo cụm, các phần tử dùng cùng một miền con; unique vẫn được bảo đảm.

Seed nhận công thức như `2^32-1`, trong khoảng 0…2^64−1. Seed quyết định ngẫu nhiên, không giới hạn
độ lớn của dữ liệu. Mỗi nhóm/index có seed con riêng. Cùng phiên bản chương trình/runtime, seed và cấu hình
cho cùng Input; di chuyển, thu gọn hay zoom khối không làm thay đổi Input.

## Bit và mặt nạ

Thư viện **Bit & mặt nạ** hiển thị ngay bên trái, gồm sáu khối giá trị. Kéo khối vào ô nối
của **Đặt giá trị biến** để lưu kết quả; các phép không tự thay đổi số ban đầu.
Chọn mẫu **Bitmask · bật / tắt bit** để thử chương trình hoàn chỉnh,
hoặc [mở bộ sinh mẫu](../examples/author/blockly/bitmask.blockly.json).

| Khối / thao tác | Công thức tương ứng |
| --- | --- |
| AND / OR / XOR | `a & b`, `a | b`, `bit_xor(a,b)` |
| Dịch trái / phải | `a << k`, `a >> k` hoặc `shl(a,k)`, `shr(a,k)` |
| NOT | `~a` hoặc `bit_not(a)` |
| Đọc bit i, trả 0/1 | `bit_get(a,i)` |
| Bật / tắt / đảo bit i | `bit_set(a,i)`, `bit_clear(a,i)`, `bit_flip(a,i)` |
| Đếm bit 1 / độ dài / giá trị bit 1 thấp nhất | `popcount(a)`, `bit_length(a)`, `lowbit(a)` |
| Tạo k bit 1 | `bit_mask(k)` = `2^k-1` |

Cũng có hàm `bit_and(a,b)` và `bit_or(a,b)`. Các công thức dùng được trong cận và biểu thức Blockly.
**`^` vẫn là lũy thừa**, nên dùng `bit_xor` cho XOR. Vị trí bit tính từ **0 ở bên phải**;
vị trí/số lần dịch/độ rộng mặt nạ phải không âm. Không ép về 32/64 bit: `bit_mask(256)` và `1 << 200` vẫn chính xác.

Số âm theo quy tắc bit có dấu của Python: `~5 = -6`, `-7 >> 1 = -4`, không tự tràn theo độ rộng cố định.
Muốn đảo riêng k bit, dùng `(~a) & bit_mask(k)`. `popcount`/`bit_length` tính trên trị tuyệt đối;
với a=0, cả hai và `lowbit` đều trả 0. `bit_mask(0)` cũng trả 0.
Dịch trái/mặt nạ vượt quota BigNum sẽ báo lỗi tại khối trước khi tạo số quá lớn.

## Thuật toán nâng cao

Bật **Khối nâng cao** ở chân canvas để thêm điều kiện, vòng lặp, list/set/map, ràng buộc, ngân sách và hàm.
Tìm khối nhận cả tiếng Việt không dấu và tìm trong các nhóm đang ẩn.

| Nhóm | Cách dùng |
| --- | --- |
| Điều kiện và vòng lặp | Nếu/thì/khác; lặp chỉ số gồm cả cận cuối; foreach; while; thoát hoặc tiếp lượt |
| List / set / map | Đặt `[]`, `set()`, `map()` vào biến; thêm, xóa, gán vị trí/key, sắp hoặc xáo trộn |
| Ràng buộc | Yêu cầu điều kiện để dừng với thông báo; Thử lại với trần lần thử |
| Ngân sách | Khai báo tổng, sinh số có dự trữ hoặc trừ ngân sách chủ động |
| Hàm | Định nghĩa đứng riêng ngoài entry, tham số `x:int, a:list`, chọn kiểu trả về, dùng Trả kết quả |
| Python bổ sung | Nhập thân hàm cho xử lý riêng, tham số/kiểu kết quả được khai báo như hàm khối |

Biểu thức nhận so sánh, `and/or/not`, `in`, list/tuple/set/map, truy cập `a[i]`, điều kiện dạng
`x if condition else y`, các hàm `len`, `sum`, `sorted`, `reversed`, `choice`, `rand`, `range`, `str`, `contains`.
Hàm khối có thể gọi nhau hoặc đệ quy; trần 64 mức lời gọi. Hàm Python bổ sung chạy trong tiến trình
generator qua core, cùng cơ chế quản lý thời gian và hủy như File sinh.

Mẫu [truy vấn có trạng thái](../examples/author/blockly/stateful.blockly.json) dùng set và nhánh:
nếu tập rỗng thì thêm; khi xóa, chọn một phần tử đang tồn tại. Không cần viết raw Python.
Mẫu [hàm](../examples/author/blockly/functions.blockly.json) minh họa tham số, kết quả và đệ quy.

**Thử lại** khôi phục biến, Input đang viết và ngân sách khi điều kiện sai, rồi tiếp tục dùng luồng random.
Khai báo biến kết quả trước khối này. Hết số lần thử sẽ báo lỗi tại khối, không xuất Input dở.

## Cây, đồ thị và nhiều case

Khối cây sinh đúng n−1 cạnh; chọn số đầu đỉnh và trọng số nếu cần.
Đồ thị có đúng m cạnh, không khuyên/trùng cạnh; DAG có hướng; connected với đồ thị có hướng là liên thông yếu.
Nhóm phủ hỗ trợ đường đi/sao/cân bằng, đồ thị thưa/dày, đoạn đơn/toàn miền.
Không mặc định mọi đồ thị liên thông có cùng xác suất.

Mẫu [cây + truy vấn nhiều case](../examples/author/blockly/tree_queries.blockly.json) có T,
tổng n ≤ 80 và tổng q ≤ 100. Trong case i, **Sinh số có dự trữ** nhận số case còn lại `T-i`
và mức tối thiểu `1`. Khối tự giao cận trên với ngân sách sau dự trữ; nếu không còn cách đáp ứng cận dưới thì báo lỗi.

**Tệp & tái sử dụng → Chuyển bản sao từ NoCode…** chuyển các khai báo được hỗ trợ, giữ thứ tự dòng
và ngân sách một mức lặp. Cấu hình NoCode gốc giữ riêng. Ngân sách nhiều tầng, ngân sách trong records
hoặc biến con che tên biến cha cần chỉnh trước; ứng dụng báo rõ và giữ chương trình hiện tại.

## Preview, lỗi và lưu chương trình

Mở **Kết quả** để xem **Input / Biến / Lỗi / Python**. Input là kết quả đã chạy; chọn từng test để đối chiếu.
Tab Biến hiện giá trị tóm tắt; chọn một bước trong Lộ trình để xem giá trị trước khối đó và chọn khối trên canvas.
Chọn lỗi compiler/runtime để đi tới khối tương ứng. Validator và lời giải được kiểm tra khi tạo lô.
Sửa công thức sẽ yêu cầu chạy lại preview; dịch chuyển canvas giữ kết quả đang xem.

![Giá trị biến và lộ trình](screenshots/m36-blockly-variables.png)

Đóng panel bằng **×** để dành toàn chiều rộng cho canvas. Nút **Khối lệnh** ẩn/hiện thư viện bên trái;
gõ tìm kiếm sẽ tự mở thư viện và hiện các khối phù hợp. Dùng **− / 100% / +** ở chân canvas để zoom;
bấm **100%** về cỡ dễ đọc, hoặc **Vừa khung** để xem toàn bộ chương trình.
Khối dùng chữ 15px và ô nhập lớn; hai khối Ghi Input đã thu thành mỗi khối một hàng.
Chọn một khối để xem mô tả và gợi ý ngay trên canvas. Trang trống có hướng dẫn thêm biến đầu tiên.
Ctrl+Z/Ctrl+Y hoàn tác/làm lại; Xếp gọn/Thu gọn giúp quản lý chương trình lớn.

![Panel cấu hình chỉ mở khi cần](screenshots/m36-blockly-settings.png)

Khối tự lưu vào bản soạn theo sự kiện, kể cả chương trình đang ghép dở. Đóng popup/đổi chế độ flush
snapshot mới nhất; tự lưu/khôi phục bản soạn dùng cơ chế chung của IDE. NoCode/File/Blockly giữ cấu hình riêng.
**Ctrl+S** lưu bản soạn đề. **Tệp & tái sử dụng** lưu/mở riêng `.blockly.json` hoặc xuất generator Python
kèm runtime, chạy độc lập bằng `python generator.py SEED INDEX`. Chưa hỗ trợ đảo Python tùy ý về khối.

Mở gói không tự chạy chương trình. Phiên bản/khối chưa hỗ trợ được báo và giữ dữ liệu;
nguồn Python cache được dựng lại từ workspace trước khi chạy.
Bản giáo viên giữ cấu hình/chương trình và tất cả test; bản học sinh chỉ đề và đúng ba test mẫu,
không có lời giải, workspace, seed hoặc provenance riêng.

## Tài nguyên và cài đặt

Tối đa 500 test/đề, 100000 phần tử/cấu trúc, Input 1 MiB/test, JSON đề 16 MiB.
Workspace cảnh báo từ 500 khối, tối đa 2000 khối và 64 mức lồng; helper có trần một triệu bước/phần tử.
Preview Input dài được thu gọn, biến và trace có trần riêng. Core áp dụng thời gian, output và hủy cây tiến trình;
giới hạn nhớ theo đề chưa được thực thi đầy đủ và runner cục bộ chưa cách ly filesystem/network.

Bản portable kèm Python chuẩn cho Blockly/lời giải Python; C++ vẫn cần compiler trong cấu hình công cụ.
Chạy nguồn: `dev.cmd setup`, `dev.cmd build`, `dev.cmd run`. Kiểm thư viện local bằng `dev.cmd blockly-setup`.
Node/npm chỉ dùng lúc cập nhật bundle Blockly, không cần lúc sử dụng. Thư viện local đã có manifest kiểm hash.
Chi tiết triển khai, kiểm thử và số đo: [báo cáo M3.6](reports/M3.6.md).
