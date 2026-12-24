# Input Builder · kế hoạch tích hợp

Đã đối chiếu phương án 02 (bảng trên, chi tiết dưới) và 04 (sơ đồ cạnh chi tiết), cùng cột Input bên phải. Prototype chỉ là tham chiếu tương tác.

1. **Kiến trúc và tương thích**. GenerationDialog giữ seed, nhóm, validator, file và Blockly. ProblemEditor tiếp tục chạy job và ProblemDraft lưu authoring.generator_settings. Dùng fields, variants, budgets và join_previous hiện có. Giữ cả hai engine cũ khi đọc. Không tái tạo cấu trúc đã lưu từ suy đoán preset.
2. **Model**. InputBuilderModel quản lý cây, ID, phạm vi theo thứ tự, tham chiếu, lịch sử và lỗi. Giữ biểu thức theo tên trong fields. Phân giải từng tham chiếu thành cạnh theo ID trong phạm vi của biến. Bảo toàn trường mở rộng. Dùng generation_model cho preset và khuôn.
3. **Bảng và chi tiết**. QAbstractTableModel làm phẳng khối và cột. Chỉnh tại ô, kéo thả trong cùng khối, menu và bàn phím. Một form theo kiểu dùng chung cho hai chế độ.
4. **Sơ đồ**. QGraphicsScene vẽ cạnh từ nguồn tới nơi dùng. Tọa độ độc lập thứ tự xuất. Chia sẻ lựa chọn qua ID. Lưu chế độ và splitter trong QSettings.
5. **Tích hợp**. Preview một mẫu qua tiến trình Rust bất đồng bộ, chặn ngay trong engine theo ngân sách công việc, dòng và byte. Giữ preview lô có validator và đường tạo Output hiện hành. Đồng bộ template, kế hoạch và chỉnh sửa.
6. **Xác minh**. Kiểm thử model, Rust, thao tác Qt, đóng mở, sinh thực và regression. Chụp GenerationDialog sáng/tối, rà kích thước và cập nhật hướng dẫn.

## Các quyết định triển khai

- `input_model.py` giữ cây fields, budgets và lịch sử 80 thao tác. Duyệt từng khối theo thứ tự khai báo. Mỗi nhánh truy vấn và khối lặp nhận bản sao phạm vi số nguyên trước đó. Đổi tên chỉ sửa các token liên kết tới đúng ID. Nếu thao tác khiến nguồn bị che khuất hoặc mất, model khôi phục trạng thái trước đó.
- `generation_ui.py` lưu ID theo thứ tự duyệt vào `nocode.ui.field_ids`. Bản soạn cũ được cấp ID khi nạp. Khi cấu hình chưa hợp lệ, `input_draft` lưu phần đang sửa tách khỏi cấu hình hợp lệ cuối cùng. Khi hợp lệ trở lại, dữ liệu nháp được bỏ khỏi bản lưu tiếp theo.
- `input_builder.py`, `input_details.py` và `input_graph.py` dùng chung model. Chọn node hoặc dòng chỉ đổi ID đang chọn. Tọa độ node thuộc phiên chỉnh sửa. QSettings lưu chế độ và splitter.
- `input_preview.py` chờ 320 ms sau thay đổi, gọi `input_sample` bằng QProcess riêng và bỏ kết quả cũ. `sample.rs` giới hạn 2048 phần tử mỗi tập hợp và 512 đỉnh hoặc cạnh cho mẫu đồ thị. Cả hai engine gắn ID vào dòng trong lúc sinh. Mẫu rút gọn có thể khác phần đầu của test thật, nhất là với hoán vị và dữ liệu sắp xếp.
- Cần build lại magide-core cùng phiên bản giao diện. Luồng author tiếp tục xử lý lô, validator, lời giải mẫu và hủy tác vụ. Chạy `cargo test` và `.venv/Scripts/python.exe -B scripts/test_input_builder.py` sau khi build. Đặt MAGIDE_CAPTURE_INPUT tới thư mục có sẵn nếu cần xuất ảnh kiểm thử.

[Hướng dẫn sử dụng](../test-generation.md)

## Ràng buộc và phủ biên

`input_rules.py` sửa danh sách `rules` của trường bằng một giao dịch. Mỗi luật có `op`, `rhs` và tùy chọn `lhs` cho số nguyên. Model quản lý tham chiếu như với các cận. Khi dùng luật hoặc nhóm `edge`, giao diện chọn structured-v1 và kiểm tra khả năng `input_rules` của core.

`structured/rules.rs` phân tích biểu thức bằng Expr, giao các miền, tính bội chung, loại giá trị cấm và sinh theo chỉ số. Với tổng, engine chọn tổng khả thi rồi dành chỗ cho các phần tử còn lại, kể cả khi yêu cầu khác nhau. Điều kiện biểu thức được kiểm tra sau khi chọn giá trị. Lỗi không xuất bản lô dở dang. Preview dùng cùng luồng có giới hạn. Với dãy có ràng buộc tổng vượt giới hạn mẫu, preview dừng trước dãy đó.

`structured.rs` quản lý thứ tự tình huống, seed thử lại và phát hiện trùng. Provenance ghi `scenario` của nhóm edge và `attempts` khi đã thử lại.
