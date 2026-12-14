# Cài đặt MagIDE dễ dùng hơn

Mở **Sửa → Cài đặt editor…** hoặc **Ctrl+,** trên Windows; trên macOS dùng mục Settings trong menu ứng dụng hoặc **Cmd+,**. Giao diện dùng chung cho hai nền tảng, giữ thanh cửa sổ native của mỗi hệ điều hành. Bản chỉnh tiếp theo đã giảm viền/khoảng đệm và bỏ các ô chọn trùng; xem [vùng code và hiệu năng bộ đề](reports/workspace-and-contest-performance.md).

## Viết code

Chọn font, bấm **A− / A+** hoặc các nút **Nhỏ / Vừa / Lớn**. Mẫu C++/Python đổi ngay để bạn so sánh cỡ chữ và độ rộng tab; không chạy code và không thay tài liệu đang mở. Màn rộng hiển thị điều khiển và mẫu cạnh nhau, màn hẹp xếp dọc để cuộn.

Phần **Giúp bạn viết nhanh hơn** có các lựa chọn tự lưu, thụt lề, đóng ngoặc, ngắt dòng và hiện khoảng trắng. LF/CRLF chỉ đặt kiểu xuống dòng của tệp mới; tệp đang mở giữ nguyên định dạng.

![Cài đặt chữ và mẫu code](screenshots/settings-editor-dark.png)

Nếu font đã được đặt trong file cấu hình, việc chọn font/cỡ mới ở Settings sẽ được ưu tiên khi lưu. Xem trước và Hủy không thay file cấu hình hoặc lịch sử undo của code.

## Bố cục

Chọn **Trong một cửa sổ** hoặc **Khung nổi**, sau đó chọn nút phù hợp: Viết code, Giải bài, Soạn đề, Code + kết quả hoặc Tự sắp xếp. Sơ đồ thay đổi theo lựa chọn. Đây là minh họa vị trí chính; ứng dụng vẫn giữ các vị trí bạn đã kéo và lưu cho từng bố cục.

Khung nổi không chia cột editor: code phủ toàn bộ vùng làm việc; các khung phụ nổi đè lên khi mở. Ở chế độ này, các lựa chọn chỉ dùng cho khung ghim được ẩn để giảm rối.

![Sơ đồ khung nổi](screenshots/settings-floating.png)

## Màu sắc

Bấm trực tiếp vào nút bảng màu để xem mẫu code, Input/Output và trạng thái. Màu đang chọn có viền và trạng thái chọn rõ ràng. Có thể thêm bảng màu từ file; thao tác này thêm mẫu vào thư viện, còn việc áp dụng màu vẫn cần **Lưu thay đổi**.

Các thao tác sửa file cấu hình, tải lại file và sao chép hướng dẫn AI được thu gọn trong **Tùy chỉnh nâng cao**. Các thao tác file/thư viện này độc lập với lựa chọn đang xem trước; Hủy không hoàn tác việc sửa file bên ngoài hoặc mẫu đã nhập.

![Chọn bảng màu](screenshots/settings-colors-light.png)

## Lưu, hủy và cửa sổ nhỏ

**Lưu thay đổi**, **Hủy** và **Khôi phục mặc định** luôn ở chân cửa sổ, ngoài vùng cuộn. Khôi phục mặc định chỉ chọn lại giá trị trong cửa sổ; cần bấm Lưu để áp dụng. Escape hủy các lựa chọn chưa lưu.

Các nút/ô nhập có bo góc nhẹ 6 px; các nhóm cài đặt dùng đường phân cách mảnh để dành chỗ cho nội dung. Menu và thanh cuộn dùng cùng bảng màu sáng/tối. Lớp giao diện chung được đóng trong thư mục assets cho cả Windows và Mac, không ghi đè file QSS cá nhân.

![Cửa sổ hẹp](screenshots/settings-narrow.png)

Ảnh được chụp bằng Qt offscreen trên Windows. Kiểm tra hành vi native/Retina/VoiceOver trên Mac vẫn cần runner và máy Mac theo [kế hoạch release](macos-release.md).

## Kiểm tra và chụp lại

```sh
python scripts/test_settings.py
python scripts/capture_settings.py
```

Các ca chính: preview độc lập với code và undo, giữ nguyên file khi Hủy/Escape, áp dụng font đã chọn dù có cấu hình ghim font, nút chọn và sơ đồ đồng bộ, vùng nâng cao thu gọn, cửa sổ 540 × 620 không cuộn ngang và nút Lưu luôn truy cập được. CI Windows và preview macOS đều chạy bộ kiểm tra Settings.
