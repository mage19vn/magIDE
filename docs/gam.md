# Gam trong MagIDE

Gam là pet bò desktop và giao diện chat AI của bản M4.8 (MagIDE 0.7.1). Mở bằng **Hiển thị → Gam → Trò chuyện với Gam**, hoặc **Ctrl+Alt+G**. Bấm pet để mở/thu chat, kéo thân bò để di chuyển, kéo thanh đầu chat để đổi vị trí. Thu chat không dừng AI; nút Dừng hủy lượt AI và job Core do Gam khởi tạo, không hủy phiên chạy độc lập của người dùng.

Chat dùng bong bóng trái/phải như Bầy Mo, có animation xuất hiện, Markdown/code, sao chép từng tin và cập nhật stream tại đúng bong bóng. Đọc tin cũ không bị ép cuộn xuống; ô nhập tự cao theo dòng, Enter gửi và Shift+Enter xuống dòng. **＋ Ngữ cảnh** thu/mở đính kèm, lịch sử và công cụ; **···** chứa hội thoại mới/lịch sử, tác vụ nhanh, từng AI, chạy code và cài đặt. Nút duyệt chỉ hiện khi có đề xuất cần xem. Giao diện theo theme tối/sáng của IDE.

## Ngoại hình và chuyển động

Trong **Cài đặt → Gam & AI → Mở cài đặt → Gam**, chọn một trong ba ngoại hình đã được người dùng chọn: **A · Pixel**, **B · Pet game tròn**, **C · Nét vẽ tay**. Mỗi kiểu có atlas 12 khung mới hoàn toàn, tổng cộng 36 khung; không sử dụng lại logo/icon app làm pet. Mây vẽ riêng và bay vòng trước/sau bò, không nằm cố định trong sprite.

Gam giữ ba skin và mây bay, thêm chuyển động như Bầy Mo: đi dưới đáy → cụng cạnh bên → leo 1/2–2/3 chiều cao → trượt → rơi có gia tốc → nén/nảy tiếp đất → quay đầu. Có bụi/vệt chuyển động, nhịp thở/chớp mắt, pose làm việc/hoàn tất/lỗi/khi kéo và các trò trong menu chuột phải. Hồ sơ mới bật đi lại; lựa chọn `wander` cũ được giữ. **Pet đứng yên** có ở menu chuột phải, menu Gam và Cài đặt, đồng bộ/lưu ngay; vẫn có animation/chat. Nếu đang trên cao thì xuống đất an toàn trước. Mở chat/rê chuột tạm giữ đi, không treo bò giữa lúc rơi. Chỉnh tốc độ 20–180 px/giây. **Giảm chuyển động** giữ mây và bò ở đáy, không lặp leo/rơi; ẩn pet dừng timer vẽ.

## Groq mặc định

Khi chưa có AI nào, Gam tự chuẩn bị **Groq · Gam**, endpoint `https://api.groq.com/openai/v1`, model `openai/gpt-oss-120b`, stream và native tools. Không ghi đè AI/nhóm của bạn và không gửi request khi mở app. Bấm **Kết nối Groq · thêm API key**, nhập khóa của bạn rồi Lưu AI; hoặc đặt biến môi trường `GROQ_API_KEY` trước khi mở app. Không kèm key dùng chung. Có thể đổi sang `openai/gpt-oss-20b` để ưu tiên tốc độ hoặc model khác bạn được cấp quyền.

Preset đi theo [tài liệu tương thích OpenAI của Groq](https://console.groq.com/docs/openai), [model](https://console.groq.com/docs/models) và [local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling). Khóa môi trường chỉ được dùng cho endpoint Groq chính thức; không đưa vào export/history/QSettings. Thiếu key thì báo trước khi gửi dữ liệu. Vẫn có thể dùng model/AI khác theo hướng dẫn dưới.

**Nếu gặp 404 (bản sửa M4.8.1 / 0.7.2):** chọn preset Groq, endpoint `https://api.groq.com/openai/v1`. Đây là API gốc; không dán URL `console.groq.com/docs/...`. App hiện URL POST thật trong cấu hình, chuẩn hóa API root/full chat URL, chặn ghép sai đường dẫn và không giữ model của nhà cung cấp cũ khi chuyển sang Groq. Bấm **Lấy danh sách model** sau khi nhập key để gọi `GET /models`, chọn ID từ danh sách trả về rồi Kiểm tra kết nối. Bước lấy danh sách không gửi chat/code/đề. Lỗi `model_not_found` có thông báo riêng; không tự đổi model hay lặp lại request chat.

Groq được gọi qua HTTP bằng QtNetwork đã nằm trong exe, không cần cài SDK `groq` riêng. Việc có/không có SDK không quyết định HTTP 404. Chưa thể xác nhận nguyên nhân riêng trên máy người dùng nếu chưa biết endpoint/model và chưa có phản hồi từ dịch vụ thật; app không ghi nội dung lỗi thô có thể chứa khóa/câu hỏi vào hội thoại.

[Xem thử ba kiểu và animation offline](design/gam/preview.html). Ảnh chụp giao diện thật: [chat](screenshots/gam-chat.png), [cài đặt](screenshots/gam-settings.png).

## Tự thêm AI

1. Mở cài đặt Gam, vào **AI của tôi → Thêm AI**.
2. Đặt tên, chọn OpenAI/API tương thích, Gemini qua endpoint tương thích, Ollama local hoặc endpoint tùy chỉnh. Nhập **ID model** và **khóa API** của bạn; local không cần khóa có thể để trống.
3. Endpoint là URL gốc. Cloud dùng HTTPS; local cho phép HTTP loopback. Model mới thuộc giao thức đã hỗ trợ không cần build lại app.
4. Chọn stream, timeout, giới hạn token. API OpenAI có lựa chọn `max_completion_tokens`; endpoint dùng giao thức cũ có thể chọn `max_tokens`. Ollama dùng `options.num_predict`.
5. Bấm **Kiểm tra kết nối** nếu muốn gửi một câu kiểm tra ngắn; có thể phát sinh usage. Không gửi code/đề/lịch sử trong bước này. Lưu cấu hình không tự gọi API.

Có Sửa/Nhân bản/Bật–tắt/Xóa và import/export JSON metadata không kèm khóa. Cấu hình import ở trạng thái tắt. Đổi endpoint không tự mang khóa cũ sang máy chủ khác. Khóa ưu tiên Windows Credential Manager, có nhánh mã hóa DPAPI theo tài khoản Windows. Nếu môi trường không cung cấp cả hai kho, chỉ giữ khóa trong RAM của phiên và hiện thông báo cần nhập lại sau khi mở app; không lưu chữ thường. QSettings/history/file đề không chứa trường khóa.

Kết nối hỗ trợ **Chat Completions tương thích OpenAI**, **OpenAI Responses**, **Claude Messages** và **Ollama `/api/chat`**, cả stream/non-stream. Bật **Cho phép model gọi công cụ native** khi model có khả năng này; mặc định bật cho cấu hình mới. Bước kiểm tra sẽ yêu cầu `magide_probe` vô hại, báo riêng chat/stream và việc model có thực sự gọi tool. Nếu model không hỗ trợ, tắt native tool để dùng hỏi đáp/đề xuất qua chat. Chưa có đăng nhập tài khoản web, model discovery tự động hoặc header tùy biến.

## Nhóm nhiều AI

Trong tab **Nhóm AI**, đặt tên, chọn thành viên/vai trò rồi **Lưu nhóm**. Có mẫu Code và Giáo viên. Chọn AI/nhóm ở đầu chat:

- **Một AI:** trả lời từ đúng kết nối được chọn.
- **Nhiều AI:** các AI phân tích độc lập trên cùng snapshot. Chọn AI tổng hợp để nhận kết quả cuối, hoặc Chỉ so sánh để không phát sinh lượt tổng hợp.
- **Phân vai:** các AI chạy tuần tự theo thứ tự hiển thị, bước sau nhận kết quả bước trước. Vai trò gồm lập hướng, viết, phản biện hoặc trả lời độc lập; một AI có thể làm tổng hợp.

Nhóm có trần request, số request đồng thời (mặc định 2), timeout mỗi kết nối/toàn lượt. Trần request tính cả tổng hợp và thử lại. **Từng AI** hiển thị câu trả lời, model, vai trò, lỗi và usage thật nếu dịch vụ cung cấp; hỗ trợ dừng riêng và thử lại. Thử lại một nhánh của chế độ nhiều AI không gọi lại các nhánh độc lập đã xong, nhưng cần tổng hợp mới; phân vai chạy lại các bước phụ thuộc. AI lỗi không được gán câu trả lời của AI khác. Không chuyển sang provider dự phòng ngầm.

**Giới hạn vòng Agent…** trong AI của tôi cấu hình số công cụ, trần request và timeout cho tác vụ một AI. Nhóm có giới hạn riêng, mặc định tối đa 8 công cụ/AI, 12 request/tác vụ và 2 request đồng thời. Lượt native đã có tool result được thử lại từ hội thoại công cụ hiện tại để tránh áp dụng hoặc commit lần hai.

Lượt tổng hợp nhận phản hồi các thành viên cùng ngữ cảnh được chọn. Chọn nhóm là chọn các bên nhận dữ liệu; app không tự gửi cho AI ngoài nhóm. Usage không có thì ghi Không được cung cấp; chưa tính giá tiền tự động.

## Ngữ cảnh, bản sửa và sinh test

Checkbox **Tài liệu/Đề/Input/Kết quả** quyết định dữ liệu đính kèm; có **Xem dữ liệu gửi**. Tài liệu mặc định là vùng chọn, hoặc toàn bộ code/Markdown nếu không chọn. Ngữ cảnh học sinh chỉ dùng đề/ví dụ công khai; không tự gửi private test, lời giải mẫu hoặc cache online. Giáo viên mặc định gửi Markdown, đề công khai và cấu hình NoCode, không gửi nguồn reference/private answer. Chưa có thao tác đính kèm reference riêng trong bản này.

Lịch sử lưu cục bộ trên máy, có tắt lưu/xóa/chọn phiên. **Gửi lịch sử** mặc định bật cho hội thoại liên tục, gửi tối đa bốn lượt user/assistant (tám tin), bỏ log công cụ trước khi đếm. Tắt được trong **＋ Ngữ cảnh** và nhớ lựa chọn. Đổi AI không tự gửi lại; bấm Gửi mới gửi ngữ cảnh/lịch sử tới AI đang chọn. Lịch sử quản lý chung theo hồ sơ MagIDE, chưa tự chia workspace. File history không lưu nguyên snapshot đính kèm, nhưng câu hỏi/câu trả lời có thể chứa nội dung đã trao đổi.

Gam có lối tắt giải thích/sửa code, rà đề, viết file sinh và cấu hình NoCode. AI đề xuất qua khối có cấu trúc:

| Khối phản hồi | Hành vi |
|---|---|
| `magide-edit` với `source` | Review diff code/Markdown, kiểm tra đúng tài liệu/revision/hash/read-only, một lần Undo; không áp dụng lên tab khác |
| `magide-file` với `language`/`source` | Review rồi tạo tab code mới, chưa thực thi; lưu tệp và chọn trong Sinh test → Dùng file sinh |
| `magide-generator` với `recipe`/`parameters`/`seed`/`count`/`strategy` | Chuẩn hóa bằng model sinh hiện có, review cấu hình rồi mở UI NoCode để xem preview/sửa nhóm/chạy validator và reference |

NoCode hỗ trợ các recipe sẵn có cho số/BigNum, dãy, chuỗi, ma trận, hoán vị, cây, đồ thị, DAG, đoạn và truy vấn. Cận toán như `2^128` đi qua bộ xử lý hiện có, không chuyển float. Cấu trúc riêng phức tạp dùng file sinh hoặc chỉnh tiếp trong UI hiện có. Chưa nhận workspace Blockly tùy ý do AI tạo; có thể tiếp tục thao tác chuyển NoCode trong phần Blockly hiện có.

Nút **Chạy code** gọi Core thật bằng code/Input hiện tại, ghi rõ kết quả và snapshot. Với tab soạn đề, nút này mở UI sinh test. Kết quả của nút chạy thủ công không tự gửi ngược tới AI cho tới khi chọn đính kèm. Không có shell tùy ý hay tự nộp online.

## Não Gam: vòng công cụ thật

Chọn model hỗ trợ native tool và bật checkbox **Cho Gam dùng công cụ trong tác vụ này** ở chat. Gam có thể tiếp tục nhiều bước trong hạn mức:

- **Code:** `read_context` → `propose_patch` → chờ người dùng bấm **Duyệt yêu cầu** → `run_code` → nhận stdout/stderr/trạng thái từ Rust Core → trả lời theo kết quả thật. Sau khi áp dụng, hash/revision được cập nhật; sửa bên ngoài Gam thì yêu cầu cũ bị từ chối.
- **Giáo viên:** đọc đề công khai/cấu hình → `read_generator_schema` nếu cần → `propose_generator` → `preview_tests` để staging toàn lô qua Core và lời giải mẫu cục bộ → `commit_tests` để chờ review và ghi nguyên lô. Giữ nguyên test mẫu nhập tay. Validator chỉ được báo đã qua khi có cấu hình và thực sự chạy; không có thì ghi Chưa cấu hình.
- **Lời giải mẫu:** thiếu reference thì Gam có thể `propose_reference`, mở diff cho giáo viên duyệt trước khi lưu/chạy. Nguồn reference không tự gửi tới AI; tools chỉ trả trạng thái/hash. Giáo viên vẫn có thể thêm bằng UI thường.

Native generator có ba loại: NoCode recipe với cận toán/seed/nhóm phủ; file Python/C++ tạo Input; workspace Blockly qua compiler hiện có. Có schema và ví dụ Blockly đọc được bằng tool, hoặc cho `kind=blockly` dùng recipe/parameters để chuyển từ NoCode. File sinh hoặc Blockly có Python bổ sung phải được người dùng xem mã và cho phép trước khi thực thi. Core quản lý timeout/output như các chức năng có sẵn; đây không phải sandbox cách ly filesystem.

Staging không ghi vào draft. Lô chỉ được commit khi đủ Output đã kiểm chứng, đúng revision/reference và qua một lần review cả lô. Lỗi/hủy/thiếu test hoặc dữ liệu đã đổi sẽ giữ nguyên bộ test cũ. Tool result trả về AI là số lượng/trạng thái/hash; Input/answer private của lô giữ ở máy để giáo viên xem. Cache có định danh lượt/nhánh/profile/call; ID tái dùng cho thao tác khác bị từ chối. Không chạy lại thao tác đã hoàn tất khi retry.

Chế độ nhiều AI phân tích/tổng hợp chỉ cấp tools đọc. Trong phân vai, vai viết/trả lời mới có đường sửa/chạy trong phạm vi được chọn; vai phản biện không được tự nâng quyền. Các nhánh dùng một dispatcher và một Core job; Gam đợi job hiện tại, không giành job người dùng. Hủy tác vụ chỉ hủy Core job thuộc tác vụ đó.

Chat có thẻ **Công cụ thực** riêng với kết quả Core, trạng thái staging và số test đã lưu. Đây là dữ liệu app thu từ thực thi, tách với câu trả lời của model. Responses replay output stateless (`store:false`); các nội dung reasoning cần cho giao thức được giữ nội bộ, không hiển thị như hội thoại.

## Kiểm tra và đóng gói

```powershell
.\.venv\Scripts\python.exe scripts/test_agent.py
.\.venv\Scripts\python.exe scripts/test_agent_brain.py
.\.venv\Scripts\python.exe scripts/check_gam_portable.py
.\.venv\Scripts\python.exe scripts/check_gam_portable.py --brain --report build/gam-brain-source-smoke.json
.\.venv\Scripts\python.exe scripts/check_gam_portable.py --exe dist/MagIDE-m47/MagIDE.exe --report build/gam-portable-smoke.json
.\.venv\Scripts\python.exe scripts/check_gam_portable.py --brain --exe dist/MagIDE-m47/MagIDE.exe --report build/gam-brain-portable-smoke.json
```

HTTP fixture chỉ chạy ở loopback, không kiểm tra bằng tài khoản trả phí. Tài liệu thiết kế đầy đủ và phần còn lại ở [AG1](features/AG1-agent.md).
