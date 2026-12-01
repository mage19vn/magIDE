# M3 — bỏ giới hạn giá trị 10^18 cho NoCode

Yêu cầu: bài BigNum phải sinh/chấm được số nguyên lớn; 10^18 là giới hạn triển khai cũ,
không phải giới hạn hợp lệ của đề bài.

- Cho scalar, phần tử dãy và ma trận nhập miền số nguyên thập phân lớn, có dấu.
- Truyền/lưu cận lớn bằng chuỗi JSON để không mất chính xác hoặc vướng parser số JSON.
  Cấu hình cũ với cận số JSON vẫn đọc được, giữ golden/seed cũ cho miền cũ.
- Tất cả nhóm biên, random, sắp xếp số học và unique đều xử lý số lớn chính xác.
- Phân biệt giá trị số với kích thước dữ liệu: độ dài/hàng/cột vẫn 0..100000,
  Input/Output vẫn giới hạn dung lượng đã công bố; BigNum không đồng nghĩa cấp phát dãy vô hạn.
- UI nêu ví dụ số lớn; không bắt giáo viên giả dạng chuỗi. Preview, reference, draft và hai
  dạng export đều giữ nguyên chữ số. File sinh và bộ chấm hiện nhận Input/Output văn bản nên
  không có giới hạn giá trị 10^18.
- Kiểm chứng Rust + Python oracle: miền âm/dương/qua 0, sát biên, unique miền hẹp/lớn,
  sort theo giá trị số, tái lập seed và tương thích golden cũ; Qt nhập/lưu/mở; BigNum reference
  thực chạy rồi xuất/chấm M2. Ưu tiên thư viện big integer chuẩn nếu môi trường tải được.
