# Vùng code, Settings gọn và tốc độ mở bộ đề

Ngày: 12/12/2026. Source chung cho Windows và macOS. Đã chạy kiểm tra trên Windows; chưa có xác nhận native macOS trong phiên này.

## Vùng hiển thị

- Ứng dụng mở tối đa cửa sổ theo vùng màn hình khả dụng. Không ép macOS sang Space full screen.
- Chế độ khung nổi thu sidebar khi vào/khôi phục bố cục; vùng code dùng toàn bộ chiều rộng vùng làm việc. Mở Input/Output vẫn giữ nguyên chiều rộng code. Có thể mở cây thư mục bằng thao tác hiện có khi cần.
- Khung phụ mở với kích thước theo màn hình: Input/Output tối thiểu mục tiêu 560 × 380, đề bài 680 × 480, có giới hạn theo màn hình. Người dùng vẫn kéo/thu/đổi cỡ được; màn nhỏ tự giới hạn cỡ để không mất cửa sổ.
- Khung chạy thử ghim phía dưới lấy khoảng 35% chiều cao cửa sổ trong khoảng 240–420, thay vì cỡ cố định 210.
- Settings giảm khoảng đệm, bỏ các lớp thẻ có nền/viền lồng nhau, bỏ dropdown trùng với các nút chọn. Bảng màu dành thêm chiều cao cho preview. Cấu hình mặc định được đọc/parse một lần theo mtime và sao chép độc lập cho các bộ kiểm tra preset.
- Mô phỏng khung nổi vẽ code phủ trọn nền, Input/Output đè lên code. Các nút chỉ dành cho bố cục ghim được ẩn ở chế độ nổi.

![Editor dùng toàn bộ chiều rộng](../screenshots/editor-full-width.png)

![Khung nổi đè trên editor](../screenshots/settings-floating.png)

## Xử lý bộ đề

Trước đây mỗi bài đi qua hai tiến trình Rust: giải mã MGJ rồi kiểm tra schema. Bộ 25 bài cần 51 tiến trình, tính cả manifest. Nay chỉ giải mã manifest riêng, sau đó dùng một worker Rust chung cho toàn bộ bài qua capability `problem_inspect`.

Worker chạy đúng kiểm tra schema hiện có và checksum MGJ; phản hồi chỉ chứa metadata và định danh công khai, không gửi test/lời giải trong catalog. Không tính thêm file fingerprint phục vụ màn đọc đề khi chỉ cần catalog. Byte MGJ gốc vẫn được giữ để xuất nguyên gói.

Metadata đã xác nhận được cache trong bộ nhớ, giới hạn 64 bài; khóa chứa SHA-256 của nội dung gói và đường dẫn/mtime/size core. Mở lại vẫn kiểm tra checksum của archive, manifest và từng member. Gói đổi nội dung hoặc core đổi phiên bản phải kiểm tra lại; không dùng cache theo đường dẫn đề. Metadata trả cho caller được sao chép, không làm hỏng bản trong cache khi UI sửa dict.

## Đo thực tế

Đo `load_contest` với `examples/contests/mag-bs/MAG_BS.mgc`, 25 bài, Windows, core **release** GNU. Baseline dùng hàm decode cũ từ HEAD và core release trước thay đổi; không sửa file source để tạo baseline. Đây là các lượt đo cục bộ, chưa bao gồm thời gian render UI hay chạy/chấm bài.

| Lần mở | Thời gian | Số tiến trình |
| --- | ---: | ---: |
| Cách cũ | 3,081 giây | 51 |
| Cách mới, chưa có metadata cache | 1,968 giây | 2 |
| Cách mới, mở lại trong cùng phiên | 0,442 giây | 1 |

Lượt mở mới giảm khoảng 36%; mở lại giảm khoảng 86% so với lượt baseline. Thời gian phụ thuộc máy, dữ liệu và profile build; không dùng số đo release để mô tả tốc độ core debug.

Chạy lại:

```sh
cargo build --release --locked
python scripts/benchmark_contest.py
```

Trên máy Windows thực hiện phiên này, build mặc định MSVC thiếu `link.exe`, nên đã dùng toolchain GNU có sẵn: `cargo +stable-x86_64-pc-windows-gnu build --release --locked`. Không cài thêm compiler hoặc dependency.

## Kiểm tra

- Rust: schema/checksum cũ và test summary không chứa input/answer riêng tư.
- `test_contest_performance.py`: metadata/byte giống cách cũ; một worker xử lý nhiều bài; mở lại cache không spawn worker; gói thay đổi dù hash archive hợp lệ vẫn bị từ chối nếu sai schema; đổi core vô hiệu cache; tiến trình và thư mục tạm được thu dọn.
- `test_mgc.py`, `test_submission_progress.py`: mở/chuyển/chấm/xuất, MGP, lỗi schema/checksum/zip, code và tiến độ được giữ.
- `test_settings.py`, `test_workbench.py`, `test_popup_controls.py`: editor toàn chiều rộng khi khung nổi mở, khung mở đủ rộng, undo/stdin giữ nguyên, layout/startup và thao tác popup.
- `test_ui_config.py`, `test_theme_presets.py`: cấu hình/mẫu có bản sao độc lập, preview/hủy và ghi file vẫn đúng.

CI hai nền tảng đã thêm bộ kiểm tra hiệu năng. Cần build UI và core cùng phiên bản; core cũ thiếu capability mới sẽ hiện thông báo cập nhật/build lại, không âm thầm bỏ kiểm tra schema. Chưa chạy workflow trên Mac hoặc phát hành bộ cài mới trong phiên này.
