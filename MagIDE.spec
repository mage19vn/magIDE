# Đặc tả sản phẩm MagIDE

Phiên bản: 0.3 (giao diện chuyển sang PySide6 theo yêu cầu chạy trực tiếp bằng Python)
Tác giả ý tưởng: Mage__
Loại sản phẩm: ứng dụng desktop mã nguồn mở, kết hợp IDE, trình chạy/chấm bài trên máy và hỗ trợ nộp bài lên hệ thống trực tuyến.

## 1. Mục tiêu và phạm vi

MagIDE giúp học sinh viết, chạy thử và nộp lời giải trong một ứng dụng; giúp giáo viên soạn đề, tạo bộ test và chấm bài trên máy. Các chức năng làm việc với tệp cục bộ phải dùng được khi không có Internet. Ứng dụng không tự tải trình biên dịch: nó phát hiện công cụ đã cài và hướng người dùng đến nguồn cài đặt phù hợp khi thiếu.

### 1.1. Vai trò

- **Người giải bài:** mở đề, quản lý tệp nguồn, viết mã, chạy với input tự nhập, xem output, nộp bài offline hoặc chuẩn bị nộp online.
- **Người tạo đề/giáo viên:** viết đề Markdown, nhập test, tạo test theo lựa chọn, cung cấp lời giải mẫu, kiểm tra test và dùng bài toán để chấm offline.

Ứng dụng desktop không cần hệ thống tài khoản cho các thao tác cục bộ. `spec.md` chưa định nghĩa máy chủ, giao thức, tài khoản hay trang Online Judge cụ thể; do đó phần nộp online chỉ là thao tác hỗ trợ người dùng, không tự gửi mã.

### 1.2. Phạm vi ngôn ngữ

Cần có kiến trúc adapter để hỗ trợ C++, Python, Java, Pascal và Scratch. C++, Python, Java, Pascal dùng bộ công cụ gốc của từng ngôn ngữ; riêng Scratch cần một runtime/adapter tương thích dự án `.sb3`, nên phải được đặc tả và kiểm chứng riêng trước khi cam kết chấm tự động. Không gộp Scratch vào luồng biên dịch mã nguồn dạng văn bản.

Ưu tiên triển khai theo giai đoạn: C++ và Python cho luồng chạy/chấm cơ bản; sau đó Java và Pascal; cuối cùng Scratch sau khi xác nhận runtime và cách cấp input/đọc output. Đây là thứ tự kỹ thuật đề xuất, không thay đổi mục tiêu hỗ trợ các ngôn ngữ đã nêu.

## 2. Các luồng sử dụng chính

### 2.1. Giải bài

1. Người dùng mở thư mục làm việc hoặc tệp nguồn, chọn bài toán và ngôn ngữ.
2. Đọc đề ở khung Đề bài; viết mã ở vùng biên tập chính.
3. Nhập dữ liệu trong khung Input, bấm **Chạy**; xem stdout, stderr, mã thoát và thời gian chạy ở Output/Terminal.
4. Bấm **Nộp offline** để chấm bằng bộ test của bài đang mở; xem kết quả tổng hợp và từng test được phép hiển thị.
5. Với chế độ online, bấm **Sao chép mã** và **Mở trang nộp**; người dùng tự dán mã và hoàn tất việc nộp trên trang đó.

### 2.2. Tạo bài toán

1. Giáo viên tạo bài, nhập mã/tên bài, giới hạn thời gian/bộ nhớ, ngôn ngữ được dùng và nội dung Markdown.
2. Xem trước đề trong lúc chỉnh sửa; nhập test từ tệp hoặc tạo test qua giao diện tùy chọn.
3. Thêm lời giải mẫu từ tệp hoặc dán mã; chạy lời giải mẫu trên từng input để tạo output kỳ vọng.
4. Kiểm tra cấu trúc, chạy thử test và lưu gói bài toán cục bộ; mở lại gói để sửa/chấm.

## 3. Giao diện và tương tác

### 3.1. Cửa sổ IDE

- Thanh menu/toolbar gồm tối thiểu: Tệp, Chỉnh sửa, Chạy, Bài toán, Nộp, Trợ giúp; hành động thường dùng có phím tắt và trạng thái đang xử lý.
- Cột hẹp bên trái hiển thị cây tệp/thư mục đang mở; hỗ trợ mở, tạo, đổi tên, xóa có xác nhận và tìm tệp. Mọi thao tác tệp phải có phản hồi lỗi rõ ràng.
- Vùng trung tâm là trình biên tập nhiều tab, hỗ trợ tô màu cú pháp, số dòng, thụt lề, tìm kiếm, hoàn tác/làm lại và gợi ý cơ bản theo ngôn ngữ. Gợi ý nâng cao kiểu VS Code chỉ thực hiện khi có nguồn hoàn thành mã phù hợp; không mặc định có AI hoặc dịch vụ mạng.
- Các khung Input, Output, Đề bài, Terminal là cửa sổ nổi có thể kéo, đổi kích thước, thu nhỏ thành ô/biểu tượng và mở lại. Vị trí và trạng thái khung được lưu cục bộ. Terminal hiển thị lệnh thực thi, stdout/stderr và lỗi công cụ; không cần là shell hệ thống đầy đủ trong phiên bản đầu.
- Khi đóng tệp có thay đổi chưa lưu hoặc chuyển bài, hỏi lưu/bỏ thay đổi/hủy thao tác.

### 3.2. Cửa sổ tạo đề

- Vùng soạn Markdown chiếm khoảng 2/5 bề ngang; vùng preview chiếm khoảng 3/5, có cập nhật sau chỉnh sửa và hỗ trợ công thức/ảnh cục bộ nếu thư viện preview cho phép.
- Khung nổi dành cho nhập test, sinh test và lời giải mẫu; có thể ẩn/hiện mà không làm mất dữ liệu đang nhập.
- Preview và trình nhập Markdown phải dùng cùng dữ liệu đang sửa; khi lưu, đường dẫn ảnh/tài nguyên được chuẩn hóa trong gói bài để mở lại trên máy khác.

### 3.3. Trạng thái và khả năng sử dụng

- Hiển thị rõ ngôn ngữ, trình biên dịch/runtime được chọn, bài toán đang mở và trạng thái lưu/chạy/chấm.
- Quá trình biên dịch, chạy lời giải mẫu, tạo test và chấm không khóa giao diện; có nút hủy với hành vi dừng tiến trình con.
- Các khung nổi luôn có cách khôi phục về bố cục mặc định, tránh trường hợp cửa sổ nằm ngoài màn hình sau khi đổi độ phân giải.

## 4. Quản lý tệp và dự án

- Mở tệp nguồn đơn lẻ hoặc thư mục; đọc/ghi UTF-8, thông báo khi tệp không thể giải mã/ghi. Theo dõi thay đổi chưa lưu theo từng tab.
- Tên tệp, ngôn ngữ và phần mở rộng được kiểm tra trước khi chạy. Khi chọn ngôn ngữ thủ công, lựa chọn đó có ưu tiên hơn suy đoán từ phần mở rộng.
- Các tệp tạm dùng để biên dịch/chạy nằm trong thư mục làm việc tạm riêng cho từng lần chạy; chỉ xóa tệp do ứng dụng tạo, không sửa tệp nguồn của người dùng.
- Lưu cấu hình giao diện và đường dẫn công cụ trong cấu hình người dùng cục bộ; gói bài toán lưu riêng với cấu hình này.

## 5. Chạy mã và chấm bài

### 5.1. Phát hiện công cụ

- Với mỗi adapter, tìm công cụ trên `PATH` hoặc đường dẫn người dùng cấu hình; đọc phiên bản và thực hiện kiểm tra chạy tối thiểu.
- Khi thiếu công cụ, nêu rõ tên công cụ, trạng thái thiếu và liên kết đến trang tải chính thức. Ứng dụng không tự cài đặt hoặc chạy mã tải từ Internet.
- C++, Java và Pascal có bước biên dịch; Python dùng runtime để thực thi. C++ trên Windows có thể dùng GCC, trên macOS có thể dùng Clang; cấu hình cụ thể phụ thuộc máy người dùng. Không giả định mọi hệ điều hành đều có cùng lệnh hoặc cờ biên dịch.

### 5.2. Giao diện adapter

Mỗi adapter phải cung cấp: nhận diện tệp/phiên bản công cụ, lệnh biên dịch (nếu có), lệnh chạy, quy tắc tạo tệp thực thi, cách truyền stdin và cách chuẩn hóa mã thoát. Lệnh phải truyền dưới dạng danh sách đối số cho tiến trình, không ghép chuỗi đưa qua shell. Lưu stdout, stderr, exit code, thời gian và lỗi khởi động riêng biệt.

### 5.3. Chạy thử

- Nút **Chạy** dùng nội dung tệp đã lưu hoặc bản sao tạm từ buffer hiện tại; giao diện cần nói rõ phương án được chọn. Đề xuất dùng bản sao tạm để người dùng chạy được thay đổi chưa lưu mà không ghi đè tệp gốc.
- Input từ khung Input được đưa vào stdin; Output hiển thị stdout và stderr tách biệt. Chạy nhiều lần phải không trộn dữ liệu giữa các lượt.
- Có giới hạn thời gian, bộ nhớ, kích thước stdout/stderr và khả năng dừng tiến trình. Cần xác định mức hỗ trợ giới hạn bộ nhớ trên từng hệ điều hành; nếu chưa thực thi được thì không công bố kết quả MLE như đã kiểm soát đầy đủ.

### 5.4. Chấm offline

- Khi bấm **Nộp offline**, ứng dụng đóng băng phiên bản mã được nộp, biên dịch một lần (nếu cần), chạy lần lượt từng input trong môi trường tạm độc lập và so với output kỳ vọng.
- Kết quả tối thiểu: Accepted, Wrong Answer, Time Limit Exceeded, Runtime Error, Compilation Error; Memory Limit Exceeded chỉ khi có đo/giới hạn bộ nhớ đáng tin cậy. Lỗi cấu hình/bộ test phải tách khỏi lỗi lời giải.
- So sánh output mặc định theo từng token, bỏ qua khác biệt khoảng trắng đầu/cuối và giữa token; nếu bài yêu cầu so sánh byte hoặc số thực có sai số, phải có cấu hình checker riêng. Không tự coi mọi bài đều phù hợp với cách so sánh mặc định.
- Bảng kết quả gồm số test đạt/tổng test, trạng thái từng test, thời gian; chỉ hiển thị input/output của test mà gói bài cho phép công khai. Việc giữ bí mật test trên cùng máy người dùng không thể bảo đảm tuyệt đối; cần nêu rõ giới hạn này nếu dùng để tổ chức thi.

## 6. Tạo đề, quản lý test và sinh test

### 6.1. Nội dung bài toán

- Trường bắt buộc: mã bài, tên bài, Markdown đề, giới hạn thời gian, danh sách ngôn ngữ. Bộ nhớ giới hạn là trường bắt buộc khi hệ thống chấm có khả năng áp dụng; nếu chưa có, phải ghi rõ là tham số thông tin.
- Markdown hỗ trợ tiêu đề, bảng, khối mã, ví dụ input/output; preview phải vô hiệu hóa script/nội dung HTML nguy hiểm khi hiển thị.
- Lưu bài dưới dạng thư mục hoặc gói có manifest phiên bản, đề Markdown, tài nguyên, test và cấu hình. Khi mở lại, kiểm tra phiên bản manifest và báo lỗi dữ liệu không hợp lệ.

### 6.2. Nhập test thủ công

- Nhập cặp input/output từ tệp hoặc tạo cặp trong giao diện. Tên test không trùng, thứ tự ổn định, giữ nguyên byte/nội dung đầu vào khi chạy.
- Cho phép nhập chỉ input nếu có lời giải mẫu để tạo output. Nếu không có output kỳ vọng và không có lời giải mẫu, test chưa sẵn sàng để chấm.
- Kiểm tra tệp tồn tại, kích thước, mã hóa/định dạng và quyền đọc; báo test nào lỗi trước khi lưu hoặc chấm.

### 6.3. Sinh test qua lựa chọn (NoCode)

- Giao diện cấu hình bằng các khối dữ liệu cơ bản như số nguyên trong khoảng, dãy, chuỗi, ma trận; cho đặt số lượng, biên, phân phối cơ bản và seed. Bộ sinh tạo input theo cấu hình rồi dùng lời giải mẫu để sinh output.
- Cấu hình được lưu cùng bài; cùng cấu hình và seed phải tạo cùng bộ input. Xem trước một số test trước khi xác nhận; không ghi đè test thủ công nếu chưa được chọn rõ.
- Chất lượng test được hỗ trợ bằng các nhóm biên (giá trị nhỏ/lớn, rỗng nếu hợp lệ, trùng lặp, ngẫu nhiên) và kiểm tra điều kiện đầu vào. Bộ sinh không thể tự bảo đảm bộ test “tốt nhất”; giáo viên phải xem và duyệt test trước khi sử dụng.
- Các cấu trúc/quan hệ phức tạp nằm ngoài các khối NoCode cơ bản cần đặc tả riêng hoặc nhập test thủ công. Tránh hứa tạo đúng mọi loại bài bằng vài tùy chọn chung.

### 6.4. Lời giải mẫu

- Cho chọn tệp hoặc dán mã và chọn ngôn ngữ tương ứng. Lưu lời giải mẫu tách khỏi đề công khai và không hiển thị trong chế độ giải bài.
- Trước khi sinh output, biên dịch/chạy thử lời giải mẫu; nếu lỗi, timeout hoặc output vượt giới hạn, dừng và chỉ rõ test liên quan. Không đưa test thiếu output vào gói chấm hợp lệ.
- Khi lời giải mẫu thay đổi, đánh dấu các output sinh từ nó là cần tạo lại/kiểm tra lại; giữ output nhập thủ công nếu giáo viên chưa yêu cầu thay.

## 7. Nộp bài

### 7.1. Offline

Nút **Nộp offline** chấm tại máy với bộ test đã nạp và trả kết quả ngay. Nếu chưa chọn bài, chưa có test hợp lệ hoặc thiếu công cụ chạy ngôn ngữ, nút phải báo nguyên nhân cụ thể. `spec.md` chưa yêu cầu máy chủ hay bảng xếp hạng cho chế độ này; việc tổng hợp bài nộp của nhiều máy là một yêu cầu cần chốt riêng.

### 7.2. Online

Người dùng xem đề trong ứng dụng nếu có nội dung/đường dẫn phù hợp, bấm **Sao chép mã** và mở trang nộp trong trình duyệt hoặc webview. Ứng dụng không tự đăng nhập, không tự gửi bài và không tự suy diễn kết quả từ Online Judge. Nếu mất mạng, phần biên tập/chạy offline vẫn hoạt động; thao tác mở trang nộp báo lỗi kết nối rõ ràng.

## 8. Kiến trúc triển khai đề xuất

- **UI:** Python 3.12 + PySide6 / Qt Widgets theo yêu cầu chạy/debug thuận tiện. Dùng PySide6-Essentials cho editor, cây tệp, cửa sổ nổi và preview cơ bản; chạy bằng `python run.py`, không cần Qt C++ SDK. Tác vụ nặng vẫn chuyển sang core Rust và giao diện không chờ đồng bộ. Xem `DEVELOPMENT_PLAN.md` và `README.md` để biết cách cài/chạy/debug.
- **Core:** Rust quản lý tiến trình, biên dịch/chạy, giới hạn tài nguyên, chấm bài, đọc/ghi gói bài và sinh test. UI gọi core qua giao diện có cấu trúc dữ liệu rõ ràng (ví dụ JSON qua tiến trình con hoặc binding); chọn một cách sau khi đo độ phức tạp đóng gói và truyền trạng thái hủy.
- **Ranh giới dữ liệu:** UI gửi yêu cầu có `request_id`, đường dẫn/tệp tạm, ngôn ngữ, input, giới hạn; core trả sự kiện tiến độ và kết quả có loại lỗi rõ ràng. Các tác vụ dài chạy bất đồng bộ, có hủy và timeout.
- **Lưu trữ:** gói bài có manifest phiên bản và các tệp test/đề; cài đặt cá nhân lưu riêng. Đường dẫn trong manifest là tương đối, kiểm tra chống thoát ra ngoài thư mục gói khi giải nén/mở.
- **Đóng gói:** ứng dụng đi kèm UI và core cho Windows/macOS theo khả năng phát hành; compiler/runtime ngoài được kiểm tra khi chạy lần đầu. Tránh phụ thuộc mạng trong các luồng cục bộ.

### 8.1. An toàn khi chạy mã người dùng

Mã nộp và lời giải mẫu là mã không đáng tin cậy. Core phải dùng tiến trình con, thư mục tạm riêng, giới hạn thời gian/output, dọn cây tiến trình khi hủy và tránh truyền quyền cao. Chạy tiến trình thông thường với timeout **chưa phải sandbox an toàn**: một bài nộp vẫn có thể đọc/ghi tệp hoặc dùng mạng theo quyền người dùng. Trước khi dùng MagIDE để chấm bài từ người khác trong kỳ thi, cần thiết kế cô lập phù hợp từng hệ điều hành và kiểm chứng độc lập.

## 9. Kế hoạch hiện thực theo mốc

1. **Nền tảng:** bản thử UI, cấu trúc gói bài, adapter C++/Python, phát hiện công cụ, quản lý tệp và chạy thử với input.
2. **Chấm offline:** nhập test, lời giải mẫu, giới hạn chạy, checker mặc định và màn hình kết quả; kiểm chứng hành vi trên Windows/macOS dự kiến hỗ trợ.
3. **Tạo đề:** editor/preview Markdown, test thủ công, sinh test NoCode với seed và kiểm tra chất lượng cơ bản.
4. **Hoàn thiện ngôn ngữ và nộp:** Java/Pascal, liên kết nộp online, khôi phục bố cục và đóng gói; Scratch thực hiện sau khi có đặc tả runtime riêng.

Mỗi chức năng trước khi lập trình cần có plan, báo cáo phạm vi và được xét duyệt như yêu cầu trong `spec.md`. Khi lập trình, áp dụng các skill PonnyTail và TastDesign theo chỉ dẫn gốc nếu chúng sẵn có và phù hợp với môi trường; giao diện và tính năng bám theo đặc tả đã được duyệt, không tự bổ sung chức năng ngoài phạm vi.

## 10. Tiêu chí nghiệm thu ở mức sản phẩm

- Người dùng mở/sửa/lưu tệp, chọn ngôn ngữ, chạy với stdin và đọc được stdout/stderr/lỗi; thiếu trình biên dịch được báo cụ thể kèm hướng dẫn.
- Người dùng tạo bài Markdown, xem preview, nhập test hoặc sinh test theo seed; lưu và mở lại không mất nội dung/test.
- Có lời giải mẫu hợp lệ, ứng dụng tạo output kỳ vọng; lời giải mẫu lỗi thì không tạo test chấm thiếu dữ liệu.
- Nộp offline cho kết quả ổn định trên cùng mã/test/cấu hình; timeout hoặc lỗi biên dịch không làm treo giao diện.
- Nộp online hỗ trợ sao chép mã và mở trang nộp, không tự gửi bài.
- Các khung nổi kéo/thu nhỏ/khôi phục được; bố cục vẫn dùng được sau khi khởi động lại hoặc đổi kích thước màn hình.

## 11. Điểm cần chốt trước khi phát triển tương ứng

1. Hệ điều hành/kiến trúc và phiên bản tối thiểu cần hỗ trợ; mục tiêu cụ thể cho “nhỏ, nhẹ” (dung lượng, RAM, thời gian khởi động).
2. Định dạng gói bài chính thức, chính sách chia sẻ test ẩn và cách tổ chức thi nhiều máy nếu giáo viên cần thu bài tập trung.
3. Giới hạn thời gian/bộ nhớ mặc định, cách so sánh output cho từng loại bài và mức cô lập mã không tin cậy trên từng hệ điều hành.
4. Ngữ nghĩa input/output của Scratch và runtime có thể phân phối/sử dụng hợp lệ.
5. Trang Online Judge nào cần mở trong ứng dụng và dữ liệu đề nào được phép lấy/hiển thị khi trực tuyến.

Những điểm trên là câu hỏi thiết kế chưa được `spec.md` quyết định; không xem chúng là chức năng đã được cam kết.
