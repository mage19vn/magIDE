# Soạn đề và sinh test (M3)

Giao diện sinh test đã thay từ core 0.5.0: [hướng dẫn preset/khối lặp/validator](test-generation.md).
Các mục dưới giải thích dữ liệu, nhóm tình huống và định dạng xuất dùng chung.

Build core bằng `dev.cmd build`, mở ứng dụng với `dev.cmd run`. Chọn **Tệp → Đề mới**
(`Ctrl+Shift+N`), hoặc **Bài toán → Đề mới…**. Bản soạn là một tab riêng bên cạnh các tab code.

## Tạo một bài hoàn chỉnh

1. Điền **Mã bài**, **Tên bài**; nhập Markdown bên trái hoặc **Nạp Markdown…**.
   Preview bên phải cập nhật sau 250 ms; tỷ lệ ban đầu 40:60, kéo vách để đổi.
   **Giới hạn / Input-Output…** đặt thời gian, bộ nhớ theo đề, checker, IO và ngôn ngữ.
2. **Lời giải mẫu…** chọn C++17/Python, nạp file hoặc dán code. Lưu lời giải đúng dùng để
   tạo Output; có thể lưu cả hai ngôn ngữ và chọn ngôn ngữ sẽ chạy. Có cùng nút này trong popup sinh test.
3. **Test mẫu (0/3)…** mở popup với ba trang **Mẫu 1/2/3**. Nhập tay Input và Output,
   tích xác nhận đáp án rồi Lưu. Có thể lưu trước một hoặc hai ví dụ, hoàn thành sau;
   Output rỗng chỉ được coi hợp lệ khi xác nhận. Bỏ chọn “Dùng ví dụ này” để đưa mẫu cũ về test chấm.
4. **Sinh test…** chọn **NoCode** hoặc **Dùng file sinh** như bên dưới. Một lần tạo thêm
   nguyên lô mới; không thay thế test cũ. Source được biên dịch/kiểm tra cú pháp một lần mỗi lô.
   Test sinh mặc định là test chấm (private), không tự trở thành ví dụ học sinh.
5. **Bộ test…** xem, sửa, nhập file, thêm/xóa test, tạo lại Output. Bấm đúp dòng để xem
   Input/Output đầy đủ; chuột phải để đưa test lên/xuống. Dùng bộ lọc để tìm test thiếu/cũ.
6. Cần **đúng 3 ví dụ** trước khi xuất. Ngoài popup nhập mẫu, vẫn chọn được test có sẵn
   bằng checkbox trong bảng; bỏ chọn một ví dụ trước khi chọn ví dụ thay thế.
   Nhập cặp file có thể tự chọn cho đủ 3; giáo viên nên kiểm tra và chọn ví dụ ngắn, dễ hiểu.
7. **Xuất MGJ… → Bản học sinh** hoặc **Bản giáo viên**. Gói giáo viên mở bằng
   **Bài toán → Mở đề MGJ / JSON…** để dùng luồng nộp/chấm offline M2.

**Ctrl+S / Lưu bản soạn** lưu `*.magide.json`, kể cả khi còn thiếu test/Output.
Tự lưu mặc định sau 1 giây; tab chưa đặt tên được giữ trong recovery. Bản soạn giữ Markdown,
lời giải, test, cấu hình sinh và giới hạn chạy generator; mở lại để chỉnh sửa tiếp.
Mở JSON giáo viên/học sinh qua menu mở tệp tạo bản soạn riêng, không tự ghi đè gói ban đầu.

## NoCode: cấu trúc, chiến lược và preview cạnh form

**Cấu trúc Input.** Chọn preset rồi sửa ràng buộc. Ngoài số/BigNum/dãy/chuỗi/ma trận,
có hoán vị, cây, đồ thị, DAG, đoạn và truy vấn; dùng **Biến & bố cục Input…** để
mô tả từng biến, ghép dòng và khối lặp.
Thêm/sửa các trường bằng form, theo thứ tự sẽ xuất ra Input:

| Trường | Các lựa chọn |
| --- | --- |
| Số nguyên | Tên, min/max, có viết cùng dòng trường trước hay không |
| Dãy số nguyên | Độ dài, min/max, không trùng, thứ tự bất kỳ/tăng/giảm |
| Chuỗi | Độ dài, tập ký tự được phép |
| Ma trận số nguyên | Số hàng/cột, min/max; mỗi hàng một dòng |

Min/max không còn giới hạn ±10^18: số đơn, phần tử dãy và ma trận đều hỗ trợ BigNum có dấu.
Nhập số thập phân đầy đủ hoặc dạng **`10^100` / `-10^100` / `10^1000`** trong form.
Giá trị được chuẩn hóa/lưu chính xác, không qua số thực. Cận lớn lưu dưới dạng chuỗi JSON;
config cũ dùng cận số vẫn đọc được. Preset chỉ là miền mặc định để sửa, không phải trần giá trị.
Giới hạn dung lượng Input 1 MiB và kích thước dãy/ma trận vẫn áp dụng.

Độ dài/hàng/cột dùng số cố định hoặc một biến số nguyên đã khai báo trước. Ví dụ preset ma trận:
`r c` trên dòng đầu, sau đó `r` dòng, mỗi dòng `c` số. Miền của biến kích thước cần nằm trong
0..100000; không dùng biểu thức như `n-1`. Đồ thị, cây, nhiều test case có cấu trúc lồng nhau
hoặc ràng buộc đặc thù dùng file sinh.

**Phủ test.** Chọn Cân bằng/Ngẫu nhiên/Tải lớn và tổng test mới; app lập nhóm phù hợp.
Điều chỉnh nhóm mở riêng khi cần sửa số lượng cho từng tình huống.
Phần còn lại **tự sinh random**, không cần tự tính/nhập riêng: 100 test mới − 12 test tình huống
= 88 test random. Tổng này không gồm ba ví dụ đã nhập hoặc test đang có. Nếu số lượng nhóm
vượt tổng, app báo để tăng tổng/giảm nhóm; không âm thầm bỏ test.

Có **24 tình huống**, bộ lọc theo loại và tìm không dấu. Mỗi nhóm có số test và cách chọn kích thước:

| Tình huống | Dữ liệu sinh |
| --- | --- |
| Ngẫu nhiên | Trong miền đã khai báo |
| Biên nhỏ nhất / lớn nhất | Giá trị cận dưới / cận trên |
| Sát biên nhỏ / lớn | Cận dưới + 1 / cận trên − 1 nếu có thể |
| Toàn số 0 | Chỉ hợp lệ nếu miền cho phép 0; chuỗi cần có ký tự `0` |
| Tất cả bằng nhau | Lặp một giá trị/ký tự |
| Tăng dần / giảm dần | Dữ liệu sắp thứ tự |
| Xen kẽ hai biên | Min, max, min, max… |
| Nhiều giá trị trùng | Chọn trong một vài giá trị của miền |
| Toàn số dương / toàn số âm | Chỉ lấy giá trị >0 / <0; cần miền phù hợp |
| Không có số 0 | Loại 0 khỏi các giá trị được lấy |
| Toàn số chẵn / toàn số lẻ | Tính chẵn/lẻ chính xác cả số âm và BigNum |
| Đối xứng | Dãy/chuỗi palindrome |
| Gần tăng / gần giảm | Sắp thứ tự rồi đổi một cặp kề nhau khác giá trị nếu có |
| Đỉnh núi / thung lũng | Tăng rồi giảm / giảm rồi tăng |
| Nhiều số 0 | Khoảng 90% phần tử là 0, phần còn lại khác 0 nếu miền cho phép |
| Chỉ một phần tử khác 0 | Đúng một vị trí khác 0 khi dãy/chuỗi/ma trận không rỗng |
| Các đoạn lặp | Mỗi đoạn ba phần tử cùng giá trị |

Các nhóm dương/âm/khác 0/chẵn/lẻ áp dụng cho số; nhóm cấu trúc áp dụng dãy/chuỗi hoặc
dữ liệu ma trận theo thứ tự hàng. Biến kích thước không bị ép chẵn/lẻ/âm theo phần tử.
Nhóm chỉ một phần tử khác 0 cần miền có cả 0 và giá trị khác 0. Nhóm đối xứng/lặp không
dùng với dãy unique dài hơn 1; không chọn cấu trúc mâu thuẫn với thứ tự bắt buộc của dãy.

**Phân bố random** có bốn lựa chọn:

| Phân bố | Cách lấy giá trị |
| --- | --- |
| Đều trong toàn miền | Mọi giá trị hợp lệ có cùng xác suất; unique lấy không hoàn lại |
| Thiên về hai biên | Khoảng một nửa lượt lấy chọn hai đầu miền, còn lại đều |
| Gần 0 / cận gần 0 | Lấy quanh giá trị hợp lệ gần 0, khoảng ±16 bước giá trị |
| Tập trung quanh một cụm | Mỗi trường chọn tâm ngẫu nhiên, phần tử nằm quanh tâm khoảng ±16 bước |

Chuỗi dùng phân bố trên tập ký tự: đều, thiên về ký tự đầu/cuối, ba ký tự đầu hoặc cụm
quanh một ký tự. Với unique, cửa sổ gần 0/theo cụm được nới tối thiểu đủ số phần tử cần lấy
(bán kính khoảng max(16, số phần tử)), để vẫn gần tâm mà giữ mọi giá trị khác nhau.
Phân bố áp dụng các lượt lấy ngẫu nhiên; nhóm min/max/zero vẫn giữ quy luật cố định.

**Kích thước** áp dụng cho các biến được trường sau dùng làm độ dài/hàng/cột, độc lập với
giá trị phần tử. Chọn **Lớn nhất** cho nhóm bằng nhau/tăng/giảm để thử dãy lớn; chọn biên nhỏ
để thử `n=1` hoặc dãy rỗng nếu miền đề cho phép `n=0`. Không tự sửa miền đề để ép một tình huống:
ví dụ toàn 0 với miền 1..100 hoặc nhiều giá trị trùng với dãy unique sẽ bị từ chối.
Các nhóm có thể sinh trùng Input; giữ số lượng theo cấu hình, không tự loại test trùng.

**Xem trước.** Bấm **Xem trước** để kiểm tra khuôn dữ liệu bằng đúng engine sẽ dùng
khi sinh thật. Preview chỉ hiện 3 Input đầu, tối đa 4096 byte/Input. Sửa cấu hình sẽ cần preview lại
trước khi tạo; nút Tạo tự thực hiện bước này nên không cần bấm hai lần.
**Tạo và lưu test** sinh Input, chạy lời giải tạo Output
và thêm toàn bộ lô vào bản soạn. Kiểm tra lại các trường hợp quan trọng trong **Bộ test**.

Seed 64 bit, engine `splitmix64-v1`, cho cùng Input theo byte khi config/seed/version không đổi.
Seed riêng mỗi test lấy từ SHA-256 của `seed:g-ID_nhóm-index_4_chữ_số` (16 ký tự hex đầu).
ID nhóm ổn định nên thêm nhóm không đổi Input của nhóm cũ. ID test được thêm tiền tố số lô
để hai lần sinh không trùng ID. Engine này không phụ thuộc thư viện random Python/C++.
Golden Input của cấu hình cũ vẫn giữ nguyên sau bổ sung BigNum và các lựa chọn mới.

## Dùng file sinh: bấm Tạo để chạy và lưu

Chọn file **`.py` hoặc `.cpp/.cc/.cxx`**, kiểm tra source hiển thị, chọn cách nhận test:

- **Mỗi lần chạy: stdout là một Input**: chạy theo số test đã chọn, truyền `argv[1]=seed`
  và `argv[2]=index` (1-based). Chỉ in Input ra stdout; thông báo debug dùng stderr.
  Lời giải mẫu tạo Output cho từng Input. Mẫu: [Python](../examples/author/generate_array.py),
  [C++](../examples/author/generate_array.cpp).
- **Chạy một lần: tạo các file .in/.inp và .out/.ans**: generator chạy với index=0 trong
  thư mục mới. Ghi test ngay tại thư mục làm việc này, tên cùng stem để ghép Input/Output,
  ví dụ `001.in` và `001.out`. Số test trong form là **trần số Input**, không ép generator
  tạo đúng bằng trần. Thiếu Output thì chạy lời giải mẫu; đủ mọi cặp thì không cần lời giải.
  Mẫu: [generate_folder.py](../examples/author/generate_folder.py), tạo 10 cặp.

Cả hai nhận thêm biến môi trường `MAGIDE_SEED`, `MAGIDE_INDEX`, `MAGIDE_OUTPUT_DIR`.
Seed truyền nguyên vẹn; dùng cả seed và index nếu muốn mỗi lần chạy tạo Input khác nhau.
Chỉ source đang hiển thị được chạy, không đọc lại file gốc khi bắt đầu job. M3 hỗ trợ source
đơn tệp, dùng runtime/thư viện đã có trên máy; chưa có cấu hình tham số tùy ý, executable
hoặc thư mục phụ thuộc. Cấu hình compiler/interpreter tại **Chạy → Cấu hình công cụ…**.

## Output, sửa test và xử lý lỗi

- Trong **Bộ test…**, tích ô ở cột **Chọn / Test** để chọn nhiều test; vẫn dùng được
  Ctrl/Shift khi chọn hàng. Ô ở cột **Ví dụ** chỉ đánh dấu mẫu cho học sinh.
- **Chọn tất cả** chọn các test đang hiển thị theo bộ lọc; **Bỏ chọn** xóa lựa chọn.
  Khi chuyển bộ lọc, lựa chọn cũ được bỏ để không xóa nhầm test ẩn.
- Bấm **Xóa N test đã chọn** hoặc nhấn **Delete** khi bảng có focus. Chỉ xóa những
  ID được chọn; số test/mẫu và bản soạn cập nhật ngay, được lưu cùng bản soạn/tự lưu.
  Trong lúc sinh test/Output hoặc xuất dữ liệu, thao tác chọn/xóa bị khóa.
- Nhập nhiều `.in/.inp/.txt`; Output `.out/.ans` cùng stem được ghép tự động. Input/Output
  là UTF-8, giữ LF/CRLF khi nhập/xuất. Thiếu Output được giữ ở bản soạn để tạo sau.
- **Tạo / cập nhật Output** trong Bộ test chạy các dòng đã chọn. Nếu không chọn dòng,
  chỉ chạy test thiếu Output hoặc Output cũ; không âm thầm thay đáp án thủ công đã sẵn sàng.
- Sửa Input hoặc source lời giải làm Output liên quan **cần cập nhật/duyệt** theo SHA-256.
  Tạo lại bằng lời giải, hoặc xác nhận thủ công sau khi kiểm tra. Output rỗng hợp lệ nhưng
  cần được tạo thành công hoặc có ô xác nhận thủ công; để ô trống không tự coi là đã có đáp án.
- Lô được giữ ở staging đến khi thành công toàn bộ. Compile lỗi, RE, timeout, quá quota hoặc
  Dừng không thêm một phần lô. Nếu bản soạn đổi trong lúc chạy, kết quả không ghi đè phiên mới.
- Lỗi compiler/runtime có chẩn đoán giới hạn 4096 byte. Giới hạn chạy generator/reference
  mặc định 3 giây/lần, đổi 1–60 giây trong popup; giới hạn chấm là thiết lập riêng của đề.
- **Lưu bộ .in/.out…** tạo thư mục mới chứa toàn bộ cặp cùng `problem.mgj`, không ghi đè thư mục cũ.

## Hai loại gói MGJ xuất

| Nội dung | Học sinh | Giáo viên |
| --- | --- | --- |
| Metadata, Markdown, limits/checker/IO | Có | Có |
| Input và Output mẫu | Đúng 3 | Toàn bộ test, gồm 3 mẫu |
| Lời giải, cấu hình/file sinh, seed, provenance | Không | Có |
| M2 | Đọc đề, sao chép/thử ví dụ qua Chạy | Nộp/chấm đầy đủ offline |

Cả hai phải có đúng 3 mẫu và mọi test đủ Output hiện hành trước khi xuất. Rust validate lại;
đích MGJ ghi bằng `QSaveFile`. Bản học sinh `kind=statement`, `solutions=[]`, bỏ metadata tác giả
và test ẩn theo allowlist. Bản giáo viên `kind=judge` tự chứa, không cần chạy generator để chấm.
Muốn chỉnh sửa hoặc gửi code generator cho người khác, dùng bản soạn/giáo viên.

Ví dụ mở thử: [bản soạn](../examples/author/SUM_ARRAY.magide.json),
[học sinh (3 test)](../examples/author/SUM_ARRAY-student.json),
[giáo viên (23 test)](../examples/author/SUM_ARRAY-teacher.json).
Lời giải mẫu [Python](../examples/author/sum_array.py) và [C++](../examples/author/sum_array.cpp).

Ví dụ BigNum: [bản soạn DOUBLE_BIG](../examples/author/DOUBLE_BIG.magide.json),
[học sinh](../examples/author/DOUBLE_BIG-student.json), [giáo viên 23 test](../examples/author/DOUBLE_BIG-teacher.json).
Hai lời giải [Python](../examples/author/double_bigint.py) và [C++](../examples/author/double_bigint.cpp)
đã chấm AC 23/23. Với số quá 4300 chữ số, Python 3.11+ có digit guard riêng; reference mẫu
đã chủ động tắt guard đó trong tiến trình bài giải, không thay cài đặt của IDE.

## Giới hạn của M3

M3.6 có thêm **Blockly · Ghép khối** bên cạnh NoCode/File sinh.
Xem [hướng dẫn Blockly, biến và bố trí Input](blockly.md),
[mẫu bản soạn hoán vị](../examples/author/BLOCKLY_PERMUTATION.magide.json).

Tối đa 32 trường; mỗi dãy/ma trận 100000 phần tử; Input/Output từng test ≤1 MiB, tổng 500 test;
Markdown ≤2 MiB, mỗi source ≤5 MiB, JSON ≤16 MiB. Lô sinh giới hạn khoảng 12 MiB dữ liệu
để chừa chỗ metadata; folder generator được giám sát 16 MiB/2000 entry trong thư mục làm việc.
Quota có thể vượt tạm trong một chu kỳ polling rồi dừng. JSON chứa inline test, chưa có archive/assets.

NoCode là form tạo Input cho bài lập trình, không phải loại đề thi trắc nghiệm.
Lời giải giáo viên là nguồn tạo đáp án; sinh nhiều tình huống không chứng minh lời giải đúng.
Markdown chưa render LaTeX/ảnh; tiếp tục chặn HTML và resource file/mạng như M2.
Bộ nhớ theo đề là thông tin, chưa chấm MLE; runner cục bộ chưa cách ly filesystem/network.

Ảnh: [tab soạn đề](screenshots/m3-author-draft.png), [NoCode](screenshots/m3-nocode-groups.png),
[preview](screenshots/m3-nocode-preview.png), [file sinh](screenshots/m3-file-generator.png),
[bộ test](screenshots/m3-tests.png), [nhập mẫu thủ công](screenshots/m3-manual-samples.png),
[tính chất số](screenshots/m3-nocode-numeric.png), [cấu trúc nâng cao](screenshots/m3-nocode-advanced.png),
[nhập cận BigNum](screenshots/m3-bignum-field.png).

MGJ is the default export format. Legacy JSON remains readable/exportable. See [MGJ format and DZERO27 checks](mgj.md).

## Xem trước học sinh và soạn Markdown

- **Xem bản học sinh** mở cửa sổ dùng cùng trình đọc với học sinh: nội dung đề, mục lục, cỡ chữ và ví dụ công khai. Lời giải, cấu hình sinh và test riêng được loại khỏi dữ liệu xem trước.
- Ví dụ lớn chỉ hiện tối đa 4096 byte; bản xem bị thu gọn không cho sao chép Input/Output thiếu. Ví dụ thiếu hoặc có Output cũ được cảnh báo trước khi xuất.
- Nguồn Markdown có tô màu tiêu đề, link, mã nội tuyến và khối mã. Xem trước cập nhật sau 250 ms, giữ vị trí đọc, không sửa nội dung nguồn khi đổi theme/cỡ chữ.
- Khung xem trước giáo viên dùng cùng mục lục và điều chỉnh cỡ chữ với học sinh. Tên tệp Input/Output được hiện rõ trong thông tin đề khi dùng chế độ tệp.
- Tài liệu Markdown đã phân tích được tái dùng khi nội dung không đổi; đổi cỡ chữ/theme chỉ cập nhật định dạng. Các lượt gõ liên tiếp được gộp trước khi tính lại trạng thái xuất.
