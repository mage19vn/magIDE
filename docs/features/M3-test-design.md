# M3 — test mẫu nhập tay và thiết kế bộ test

Yêu cầu bổ sung: có luồng rõ ràng để nhập tay test mẫu, chọn tổng số test sinh,
chọn nhóm biên; phần số lượng còn lại tự sinh random. Bổ sung lựa chọn tình huống/phân bố.

- Popup Test mẫu riêng, 3 trang Input/Output, lưu từng ví dụ đã điền vào bản soạn;
  Output cần xác nhận, giữ byte khi không sửa. Vẫn chọn được test có sẵn làm mẫu từ bảng test.
- Test sinh mới mặc định private; không tự lấy biên/ngẫu nhiên làm ví dụ học sinh.
- Tổng test mới = tổng test các nhóm đã chọn + số test random tự tính. Không có random âm;
  nếu tổng nhóm vượt tổng yêu cầu, báo để giáo viên sửa. Giữ config cũ không có tổng mới.
- Thêm tình huống số dương, âm, khác 0, chẵn, lẻ; palindrome, gần tăng/gần giảm,
  đỉnh/đáy, nhiều số 0, một phần tử khác 0, các đoạn lặp. Giữ validator miền/unique/thứ tự.
- Random có phân bố đều, thiên về biên, thiên về gần 0 và cụm giá trị. Tính chất nhóm cố định
  giữ nguyên; lựa chọn phân bố chỉ chi phối các giá trị cần lấy ngẫu nhiên.
- Các lựa chọn mới hỗ trợ BigNum và đi qua cùng preview/transaction/reference/export.
- Kiểm chứng mẫu thủ công độc lập reference, random lấp đủ phần còn lại, lỗi tổng không hợp lệ,
  quy luật từng nhóm/phân bố, số lớn/unique, config cũ và lưu/mở lại.
