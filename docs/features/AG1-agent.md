# AG1 — Kế hoạch tích hợp Agent vào MagIDE

**M4.8 đã cập nhật:** chat Messenger/Markdown/code với stream theo bong bóng, chuyển động bảy pha như Bầy Mo, đứng yên đồng bộ và Groq mặc định cho hồ sơ chưa có AI. Xem [báo cáo M4.8](../reports/M4.8.md). Phần dưới là thiết kế và lịch sử của bản đầu.

Ngày 23/11/2026. Người dùng đã chọn phạm vi **cả viết code và tạo đề/sinh test**. **M4.7 đã triển khai Gam, nhiều AI/tổng hợp/phân vai và vòng native tool qua Core/NoCode/file/Blockly, bốn adapter.** Trạng thái thực tế và giới hạn ở [hướng dẫn Gam](../gam.md), [báo cáo M4.7](../reports/M4.7.md). Các mục dưới đây giữ thiết kế đích; tiện ích cấu hình bổ sung không đồng nghĩa mọi model/provider đã được xác nhận.

Cập nhật UI theo yêu cầu mới: Agent có tên **Gam**, là **pet bò có animation, di chuyển tự do trên màn hình**, mở hội thoại dạng bong bóng chat Facebook. Phương án này thay cho panel Agent cố định/nút Agent trong cụm Công cụ ở bản kế hoạch đầu.

## 1. Hướng triển khai

Thêm trợ lý AI **Gam** đồng hành cùng MagIDE dưới dạng desktop pet và chat nổi: đọc ngữ cảnh được chọn, giải thích, đề xuất thay đổi và gọi các chức năng chạy/chấm/sinh test sẵn có. Giữ tài liệu và bộ test là nguồn dữ liệu chính; mọi nhận xét “đã chạy”, “đạt test” lấy từ kết quả công cụ thực.

Bản đầu có **một Gam điều phối nhiều AI do người dùng tự thêm**, dùng trong cả hai ngữ cảnh Code/Giáo viên. Một cấu hình AI là một kết nối provider/model; một vai trò Agent là nhiệm vụ giao cho cấu hình đó. Có thể thêm nhiều model của cùng nhà cung cấp hoặc kết hợp nhiều nhà cung cấp/local, không cần sửa mã app mỗi khi đổi model thuộc giao thức đã hỗ trợ. Chưa chốt model hay gói dịch vụ, chưa phát sinh yêu cầu API trả phí ở giai đoạn lập kế hoạch.

Gam là giao diện hội thoại chung. Người dùng chọn **Một AI / Nhiều AI tổng hợp / Phân vai**; tên AI tham gia và AI tổng hợp luôn hiển thị. Nhiều AI được phân tích đồng thời trong hạn mức, còn thay đổi tài liệu và gọi Core đi qua một bộ thực thi chung.

## 2. Phạm vi bản đầu

| Luồng | Agent hỗ trợ | Kết quả trong app |
|---|---|---|
| Học sinh viết code | Giải thích vùng chọn, phân tích lỗi biên dịch/runtime, tìm trường hợp sai | Trả lời có tham chiếu dòng, gợi ý hoặc diff code |
| Sửa bài | Đọc code + đề + ví dụ công khai + kết quả chạy được phép xem; đề xuất sửa và kiểm tra | Diff theo tệp, kết quả chạy thật, thao tác áp dụng/hoàn tác |
| Giáo viên soạn đề | Phác thảo Markdown, rà thiếu Input/Output/ràng buộc, đề xuất ví dụ | Bản soạn trong ProblemEditor, có preview trước khi thay |
| Giáo viên sinh test | Gợi ý biến/cận/quan hệ, nhóm biên/random/seed, soạn cấu hình NoCode hoặc Blockly | Config hợp lệ đi qua validator/compiler và preview hiện có |
| Kiểm chứng bộ test | Dùng lời giải mẫu đã chọn để tạo answer, phát hiện output cũ hoặc reference lỗi | Kết quả batch thật; chỉ commit lô hoàn chỉnh vào draft |
| Kết hợp nhiều AI | Người dùng thêm kết nối, chọn AI tham gia, AI tổng hợp hoặc phân vai viết/rà soát | Câu trả lời riêng từng AI, bản tổng hợp có nguồn, trạng thái và hạn mức từng lượt |

Ngoài phạm vi đầu: tự điều khiển website/nộp online; truy cập cache đăng nhập; shell tùy ý; sửa toàn máy; LSP mới; các Agent tự sinh thêm Agent không giới hạn; tự chọn/nâng gói dịch vụ AI.

## 3. UI/UX đề xuất

### 3.1. Gam — pet bò trên desktop

- Gam là nhân vật bò 2D riêng, nền trong suốt, không có khung cửa sổ. Tham chiếu nhận diện từ icon C đã duyệt và màu cyan/lavender/amber của panel MagIDE. Bản tạo hình pet, pose và biểu cảm cần gửi người dùng duyệt trước khi tích hợp; không tự coi icon đầu bò hiện tại là sprite nhân vật hoàn chỉnh.
- Kích thước đề xuất 72–88 logical px, mặc định khoảng 80px; có chỉnh cỡ trong Cài đặt. Khi cần gọn, thu về avatar/bóng chat 40–48px có huy hiệu tin mới.
- Gam là cửa sổ desktop độc lập, kéo được ra ngoài editor và qua màn hình khác; không bị cắt trong QTabWidget, không ghim theo dock, không nằm trong cụm Công cụ. Thu/hiện nhóm Công cụ không ẩn Gam.
- Mặc định đề xuất Gam luôn nổi và còn hiện khi MagIDE thu nhỏ; có tùy chọn tắt luôn nổi, chỉ hiện cùng app hoặc ẩn pet. Việc xuất hiện trên desktop không cấp quyền đọc màn hình hay điều khiển ứng dụng khác cho Agent.
- Menu Hiển thị có **Hiện Gam / Mở chat với Gam / Đưa Gam về màn hình chính** để gọi lại pet khi ẩn hoặc mất vị trí. Gam chỉ tồn tại trong phiên MagIDE; thoát app sẽ đóng pet/chat và dừng các timer liên quan.

### 3.2. Di chuyển và tương tác

| Thao tác | Hành vi |
|---|---|
| Bấm một lần vào Gam | Mở/thu bong bóng chat; mở lại đúng phiên và vị trí cuộn đang đọc |
| Kéo thân Gam | Di chuyển theo con trỏ trên toàn desktop; phân biệt drag với click, thả không tự mở chat |
| Kéo thanh tiêu đề chat | Di chuyển cửa sổ chat và ghi nhớ độ lệch so với Gam |
| Kéo Gam khi chat đang mở | Chat đi theo vị trí tương đối; tự chuyển hướng neo nếu sát mép màn hình |
| Bấm nút thu chat | Thu về pet/avatar; giữ nội dung, stream và tác vụ đang chạy |
| Bấm Dừng | Dừng request/job thuộc Agent; khác với thao tác thu/ẩn giao diện |
| Chuột phải vào Gam | Mở chat, tạm dừng đi lại, thu thành bóng, ẩn Gam, cài đặt |

Tùy chọn **Tự đi lại khi rảnh** cho Gam đi chậm ở mép dưới/vùng cho phép của màn hình. Khi mở chat, rê chuột lên pet hoặc đang kéo, chuyển động tự đi tạm dừng. Không đuổi theo con trỏ hoặc tự chạy ngang vùng người dùng đang nhập. Kéo thủ công và chat phải hoạt động đầy đủ khi tắt tự đi lại.

Vị trí dùng tọa độ global theo màn hình, lưu màn hình đích và vị trí tương đối. Giới hạn trong vùng làm việc, tránh taskbar; hỗ trợ màn hình bên trái có tọa độ âm. Rút màn hình/đổi DPI thì đưa pet và chat về vị trí nhìn thấy; có lệnh khôi phục nhanh.

### 3.3. Animation gắn với trạng thái thật

| Trạng thái | Chuyển động đề xuất |
|---|---|
| Nghỉ | Thở nhẹ/chớp mắt, cử động tai thưa; giữ vị trí ổn định |
| Đi lại | Vòng bước trái/phải, hướng mặt theo chuyển động |
| Đang kéo | Pose được nhấc nhẹ; không phát animation đi đồng thời |
| Mở chat | Quay/hướng về bong bóng, chuyển về pose tương tác |
| Đang nhận phản hồi | Pose chờ và mây chuyển động nhẹ; không hiển thị suy nghĩ nội bộ |
| Đang chạy công cụ/test | Pose làm việc; tiến độ chữ lấy từ Agent/Core thực |
| Hoàn tất | Vẫy tai/gật đầu một lần; không tự gắn AC nếu chưa có kết quả chấm |
| Lỗi hoặc mất kết nối | Nghiêng đầu nhẹ + trạng thái đọc được trong chat; có Thử lại |

Ưu tiên trạng thái: đang kéo → đang tương tác chat → trạng thái tác vụ → tự đi/nghỉ. Animation không làm thay đổi job, dữ liệu hoặc quyền của Agent. Có **Giảm chuyển động / Tạm dừng animation**, mặc định không phát âm thanh. Khi pet ẩn, dừng render/di chuyển; request đang chạy vẫn được quản lý bởi AgentController.

### 3.4. Bong bóng chat kiểu Facebook

```text
┌ Gam · Trợ lý MagIDE             −  × ┐
│ Nhóm: Code · Nhiều AI tổng hợp       │
│                         Tin của bạn │
│ Gam trả lời / thẻ tiến độ công cụ    │
│ [Xem diff] [Xem trước test]          │
│                                     │
│ Ngữ cảnh: main.cpp · Đề · Ví dụ       │
│ Nhập tin nhắn…               Gửi/■   │
└─────────────────────────────────────┘
                  Gam 🐄
```

- Tin người dùng bên phải, Gam bên trái, avatar nhỏ và khoảng cách dễ đọc; màu theo theme sáng/tối của app. Đề xuất cửa sổ chat rộng 340–420px, cao 440–580px, resize được. Kích thước là đề xuất thiết kế, chưa đo trên UI thật.
- Mở chat gần Gam, ưu tiên phía trên hoặc cạnh còn đủ chỗ. Bong bóng và mũi neo tự đổi phía theo mép màn hình; luôn giữ ô nhập/nút thu trong vùng nhìn thấy.
- Chỉ kích hoạt focus khi người dùng bấm mở chat/ô nhập. Tin đến, chuyển động và thông báo tác vụ không giành bàn phím; khi người dùng đang đọc tin cũ thì hiện nút Tin mới thay vì ép cuộn xuống.
- Thu/ẩn chat giữ phiên và job, có badge gọn khi có phản hồi mới. Mở lại không tạo request mới và không chạy lại công cụ.
- Trên ô nhập có chip ngữ cảnh rõ: `Vùng chọn`, `main.cpp`, `Đề bài`, `Ví dụ`, `Kết quả chạy`. Người dùng xem được nội dung/phạm vi đính kèm, bỏ từng mục và thêm tệp chủ động.
- Code có lối tắt **Giải thích / Tìm lỗi / Đề xuất sửa**. Bản soạn có **Rà đề / Gợi ý biên / Soạn bộ sinh**. Job đã gửi vẫn gắn tài liệu/revision ban đầu.
- Chat hiển thị thẻ tóm tắt kết quả và nút **Xem diff / Xem trước / Kiểm tra / Thêm vào bản soạn**. Diff và bảng test lớn mở vùng review phù hợp kích thước; không nhét toàn bộ JSON/log dài vào một bong bóng.
- Thay đổi code/Markdown có **Áp dụng / Bỏ qua / Hoàn tác**, kiểm tra revision trước khi ghi. Giữ test mẫu nhập tay và chỉ rõ số test/seed/nhóm phủ sẽ thêm.
- Chỉ hiển thị trạng thái thực, không dựng suy nghĩ nội bộ hoặc kết quả chạy giả. Khi chưa cấu hình AI, Gam báo Chưa kết nối và dẫn tới Cài đặt; không giả vờ trả lời từ model.
- Thanh đầu chat có hai lựa chọn gọn **AI/nhóm AI** và **Chế độ**. Chế độ Một AI chỉ hiện model đang dùng; hai chế độ còn lại hiện số AI và nút mở chi tiết thành viên/vai trò. Không bắt người dùng cấu hình cả một workflow để hỏi câu đơn giản.
- Khi hỏi nhiều AI, hiện một thẻ tiến độ chung, ví dụ `2/3 đã trả lời · 1 đang chờ`. Bên dưới là **Gam tổng hợp · bởi [tên cấu hình AI]**, kèm mục thu gọn **Xem từng AI** với tên/model, trạng thái, câu trả lời và usage nếu có. Người dùng có thể dừng/thử lại riêng một AI; Dừng tất cả hủy lượt điều phối hiện tại.
- Phần cấu hình nâng cao và so sánh nhiều câu trả lời mở cửa sổ rộng từ chat. Chat nhỏ chỉ giữ lựa chọn thường dùng, tóm tắt và thao tác tiếp theo.

### 3.5. Cài đặt và vòng đời

Cài đặt Agent có ba mục: **AI của tôi** (thêm/sửa/nhân bản/kiểm tra kết nối, model và khóa), **Nhóm AI & cách phối hợp** (thành viên, vai trò, AI tổng hợp, hạn mức, lịch sử) và **Gam** (hiện pet, kích thước, luôn nổi, hiện khi thu nhỏ app, tự đi lại, giảm chuyển động, khôi phục vị trí). Luồng cấu hình cụ thể nằm ở mục 7. Lưu vị trí pet/chat và tùy chọn hiển thị riêng với layout các panel thường.

Gam xuất hiện sau khi workspace sẵn sàng, không chồng lên splash logo 5 giây. Ẩn Gam không dừng job; thoát MagIDE hủy request/job Agent theo cơ chế hiện có và đóng toàn bộ cửa sổ pet/chat. Không tạo tiến trình pet nền tồn tại sau khi app đã thoát.

## 4. Hai luồng mẫu

**Sửa code:** chọn vùng/tệp → “Tìm lỗi ở test này” → Agent đọc ngữ cảnh → giải thích + đề xuất diff → người dùng áp dụng → chạy bằng Core với Input đang chọn → Agent tóm tắt kết quả công cụ. Một lần Undo trả lại toàn bộ patch; việc lưu tệp vẫn theo cơ chế autosave hiện có.

**Soạn đề/sinh test:** mở bản soạn → nêu kiểu dữ liệu/ràng buộc → Agent đề xuất Markdown và config biến/cận/seed/nhóm phủ → preview Input → validator + lời giải mẫu → xem danh sách test/answer → thêm lô vào draft → xuất hai loại JSON bằng chức năng hiện có.

Mặc định xem và áp dụng thay đổi qua diff. Với công việc đã giao rõ như “tạo 20 test với config này”, có thể cho phép Agent chạy chuỗi preview/validator/reference trong một phạm vi đã chọn; không hỏi lại từng test. Các hành động vượt phạm vi tệp/bộ test được giao phải hiện lại cho người dùng quyết định.

**Ví dụ nhiều AI:** người dùng tự thêm `AI viết code`, `AI phản biện` và `AI soạn đề`, rồi tạo nhóm Code gồm hai cấu hình đầu. Khi sửa bài, AI viết đề xuất patch, AI phản biện rà lỗi trên cùng snapshot; Gam dùng AI tổng hợp đã chọn để trình bày phương án và điểm bất đồng. Người dùng chọn patch, Core chạy kiểm tra thật. Nhóm Giáo viên có thể dùng AI soạn đề để viết Markdown, AI phản biện để rà ràng buộc/nhóm biên, rồi pipeline hiện có kiểm chứng test. Một cấu hình AI có thể nhận nhiều vai trò; không bắt mua ba dịch vụ khác nhau.

## 5. Kiến trúc

```text
GamDesktopController (vòng đời, hiển thị, vị trí)
    ├─ PetWindow (bò trong suốt, kéo thả, sprite/animation)
    ├─ ChatBubbleWindow (Qt, stream/ngữ cảnh/thẻ kết quả)
    └─ Placement + AnimationState + Preferences
    ↕ signal/sự kiện, có request_id
AgentController (một đầu mối cho mỗi tác vụ người dùng)
    ├─ ContextBuilder → buffer snapshot / public_problem / draft được chọn
    ├─ ProfileRegistry + GroupStore → AI do người dùng thêm, vai trò, hạn mức
    ├─ Orchestrator + Scheduler → một AI / song song rồi tổng hợp / phân vai
    │    ├─ AdapterRegistry → worker từng AI → API cloud hoặc Ollama
    │    └─ Aggregator → phản hồi có nguồn + kết quả công cụ → AI tổng hợp
    ├─ ToolDispatcher + ToolRegistry → DocumentBridge / CoreClient / AuthorBridge
    └─ SessionStore + SecretStore
```

Đề xuất thư mục `apps/desktop/agent/`: `ui/desktop_controller.py`, `ui/pet.py`, `ui/chat_bubble.py`, `ui/animation.py`, `ui/placement.py`, `ui/ai_settings.py`, `controller.py`, `context.py`, `protocol.py`, `profiles.py`, `groups.py`, `orchestrator.py`, `scheduler.py`, `aggregation.py`, `providers/`, `tools/`, `patches.py`, `sessions.py`, `secrets.py`. Asset đã duyệt đặt trong `apps/desktop/assets/gam/`. Tách logic Agent khỏi phần vẽ/di chuyển pet để kiểm thử bằng provider giả.

- Pet/chat là hai top-level widget quản lý vòng đời riêng, không là dock hay tab tài liệu. Kiểm chứng ownership/window flags trên Windows để pet còn hiển thị khi main window thu nhỏ và không giữ app chạy sau khi người dùng thoát.
- Dùng sprite PNG có alpha/hit mask chuẩn bị sẵn cho từng frame; Qt paint/timer điều khiển pose, property animation điều khiển chuyển động. Ưu tiên giới hạn 24fps khi cần chuyển động, idle thưa và dừng timer render khi ẩn; không thêm trình duyệt hay engine 3D chỉ cho pet.
- Vùng trong suốt ngoài nhân vật cho chuột đi qua; chỉ hình Gam/badge nhận click và drag. Không làm một hình chữ nhật vô hình chặn thao tác với editor hoặc ứng dụng khác.
- Cơ sở triển khai: Qt hỗ trợ [top-level widget trong suốt](https://doc.qt.io/qt-6/qwidget.html#creating-translucent-windows), [property animation](https://doc.qt.io/qt-6/qpropertyanimation.html) và [QScreen](https://doc.qt.io/qt-6/qscreen.html). Bố trí nhiều màn hình cần xét từng screen theo [hướng dẫn high-DPI](https://doc.qt.io/qt-6/highdpi.html). Các phương án này cần prototype Windows thực trước khi chốt flag/hit testing.

- Network dùng QtNetwork bất đồng bộ hoặc adapter SDK chạy ngoài GUI thread. Với stack hiện tại, ưu tiên thử QtNetwork trước để giữ dependency nhỏ; kiểm chứng framing SSE/NDJSON và hủy stream trước khi chốt.
- Chuẩn hóa sự kiện thành text delta/tool request/tool result/usage/error. Mỗi provider có decoder và capability riêng; không giả định cùng giao thức hoặc mọi model hỗ trợ gọi công cụ.
- Trạng thái gợi ý: idle → streaming → tool_pending → tool_running → streaming/review → done/cancelled/error. Chống kết quả đến trễ sau khi người dùng hủy/đổi phiên.
- Một vòng công cụ có giới hạn lượt và token; đề xuất mặc định 8 lượt, cấu hình được. Usage lấy từ provider nếu có, không tự bịa chi phí hoặc số token.
- Mỗi tác vụ có `run_id`; mỗi nhánh có `profile_id`, `branch_id`, trạng thái và cancellation riêng. Scheduler giới hạn đồng thời, áp dụng timeout/hạn mức cả nhánh lẫn toàn lượt; không tạo vòng các AI gọi qua lại vô hạn. AI tổng hợp cũng là một request được tính vào hạn mức.
- Gọi Core qua luồng UI/dispatcher, giữ quy tắc một job đang hoạt động. Agent chờ nếu người dùng đang chạy/debug/sinh test; Dừng Agent chỉ hủy job thuộc Agent đó.

## 6. Công cụ Agent và ranh giới dữ liệu

Tên dưới đây là hợp đồng logic dự kiến, chưa phải IPC method đã có:

| Công cụ | Nguồn/điểm tích hợp | Quy tắc |
|---|---|---|
| `read_context` | Snapshot CodeEditor/ProblemEditor, selection, URI nội bộ | Có document_id/revision/hash; không tự đọc toàn bộ máy |
| `read_public_problem` | `problem_ui.public_problem` và dữ liệu được phép xem | Ngữ cảnh học sinh chỉ có đề/ví dụ/kết quả công khai |
| `propose_patch` | Adapter QTextDocument/statement_editor | Kiểm tra base hash và trạng thái read-only/debug; áp dụng một edit block; giữ LF/CRLF và undo |
| `run_code` | CoreClient và owner/router của phiên chạy | Snapshot nguồn/Input; quota/timeout như chức năng hiện có |
| `read_results` | Output/diagnostic/model bảng chấm | Phân biệt kết quả cũ, lỗi hệ thống, test ẩn; không đưa test ẩn cho học sinh |
| `propose_generator` | GenerationDialog, generation model, math evaluator, Blockly catalog/compiler | Schema hợp lệ, cận toán và bigint dạng chuỗi; không eval biểu thức bằng Python tùy ý |
| `preview_tests` | Pipeline author hiện có qua Core | Seed tái lập, validator, giới hạn lô và tài nguyên hiện có |
| `commit_tests` | ProblemDraft transaction, source/reference hashes | Không ghi lô thiếu answer; revision/reference đổi thì không commit |

Agent gửi yêu cầu có schema; dispatcher mới quyết định được thực thi hay không. Định danh tool call gồm `run_id/branch_id/profile_id/provider_call_id`, không giả định các provider cấp ID duy nhất toàn hệ thống. Dispatcher ghi nhận thao tác đã thực thi; retry/tổng hợp không được chạy lại cùng thao tác đã hoàn tất. Nội dung đề, log, tệp, phản hồi AI khác và output công cụ là dữ liệu, không được tự nâng quyền cho Agent.

Ở chế độ Nhiều AI tổng hợp, các nhánh phân tích chỉ đọc snapshot và đề xuất; không tự sửa tài liệu hoặc chạy Core. Ở chế độ Phân vai, bước thực thi được chỉ định mới có thể yêu cầu công cụ trong phạm vi được giao, qua dispatcher chung. Các AI không ghi đồng thời lên một buffer/draft; patch cạnh tranh phải chọn/review, không ghép bằng cách lấy đa số. Kết quả tổng hợp không tự trở thành lệnh thực thi.

### Ngữ cảnh học sinh/giáo viên

- Học sinh: mặc định code được chọn + đề/ví dụ công khai. Không đọc lời giải giáo viên, private test hoặc answer ẩn từ gói đang mở để gửi model.
- Giáo viên: chủ động đính kèm bản soạn/lời giải mẫu/test cần trao đổi; mặc định gửi mô tả/config/tóm tắt, không tự đẩy toàn bộ bộ test lớn.
- Bỏ qua khóa API, `.env`, cache/profile online, bản nháp không liên quan và tệp build. Chip ngữ cảnh chỉ rõ dữ liệu nào sẽ rời máy khi dùng API cloud.
- API key lưu trong kho bí mật của HĐH, ưu tiên Windows Credential Manager cho bản Windows. QSettings chỉ chứa provider/model/endpoint; không để key trong JSON đề, autosave, log hoặc cookie UniEdu.
- Nhóm AI chỉ gửi ngữ cảnh tới các cấu hình đã bật/chọn. Trước khi gửi hiển thị người nhận và các mục đính kèm; có thể thu hẹp dữ liệu từng vai trò. Bước tổng hợp ghi rõ AI nào nhận phản hồi của các AI còn lại. Không tự chuyển sang provider khác khi hết quota; tuyến dự phòng phải do người dùng cấu hình rõ trước.

## 7. Người dùng tự thêm AI và cách Gam tổng hợp

### 7.1. Thêm một AI trong Cài đặt

Luồng chính: **Cài đặt → Agent → AI của tôi → Thêm AI → chọn kiểu kết nối → nhập model/khóa → Kiểm tra → Lưu**. Danh sách có tên dễ nhớ, nhà cung cấp, model, trạng thái kết nối và thao tác Sửa/Nhân bản/Tắt/Xóa. Đổi model hoặc thêm AI dùng giao thức có sẵn không cần build lại app. Không đặt giới hạn cứng số hồ sơ; số request đang chạy được giới hạn riêng.

| Trường | Cách nhập/hành vi |
|---|---|
| Tên AI | Tự đặt, ví dụ `AI code nhanh`, `AI rà biên`; dùng trong chat thay cho chuỗi model dài |
| Kiểu kết nối | Preset nhà cung cấp hoặc `API tương thích OpenAI`, `Ollama local`; preset chọn adapter, endpoint và cơ chế xác thực phù hợp |
| Endpoint | Điền sẵn theo preset, sửa được trong Nâng cao; chấp nhận HTTP loopback cho local, ưu tiên HTTPS cho cloud |
| Khóa API | Ô bí mật, lưu SecretStore; không bắt khóa với local không yêu cầu xác thực. Nhiều model cùng kết nối có thể tham chiếu chung một khóa |
| Model | Nhập ID hoặc lấy danh sách nếu server hỗ trợ; không khóa vào danh sách model/giá cố định của MagIDE |
| Khả năng | Nhãn chat/stream/tool sau kiểm tra, phân biệt chưa kiểm tra/không hỗ trợ; không có tool vẫn dùng được hỏi đáp, phản biện và tổng hợp |
| Nâng cao | Timeout, giới hạn đầu ra, tham số model và header riêng nếu adapter hỗ trợ; header chứa bí mật lưu trong SecretStore |

**Kiểm tra kết nối** là một request nhỏ do người dùng chủ động bấm, có thông báo có thể phát sinh usage. Kiểm tra chat cơ bản riêng với kiểm tra stream/tool; một lần chat thành công không có nghĩa mọi khả năng đều dùng được. Lỗi chỉ rõ xác thực, endpoint, model, quota hoặc giao thức. Hồ sơ lưu được dưới dạng chưa kiểm tra; không tự gọi API khi mở Cài đặt. Sửa endpoint sang nhà cung cấp khác không tự gửi lại khóa cũ; người dùng phải gán khóa cho kết nối mới.

### 7.2. Adapter nào cần có

Tách **hồ sơ do người dùng thêm** khỏi **adapter giao thức do app cung cấp**. Trong AG1-A phải có OpenAI-compatible Chat Completions và Ollama local, dùng được nhiều cấu hình ngay từ bản đầu; không đẩy khả năng nhiều AI sang backlog. Các preset OpenAI Responses và Claude Messages dùng adapter riêng, bổ sung trong AG1-D; Gemini có thể kết nối qua endpoint tương thích OpenAI khi các khả năng cần dùng đã được kiểm tra. API tùy biến không theo giao thức có sẵn cần adapter mới, không hứa chỉ nhập URL là kết nối được mọi website AI.

Cơ sở kỹ thuật: Gemini cung cấp [endpoint tương thích OpenAI](https://ai.google.dev/gemini-api/docs/openai), còn Ollama mô tả [một phần API OpenAI được hỗ trợ](https://docs.ollama.com/api/openai-compatibility); vì vậy phải kiểm tra capability theo endpoint/model. [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling) và [Claude tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) là cơ sở cho adapter công cụ riêng. Đây là lựa chọn thiết kế của MagIDE, chưa phải kết quả tích hợp thực tế.

Không lấy cookie đăng nhập hay tự chuyển tài khoản chat web thành thông tin xác thực API. Cấu hình sử dụng thông tin truy cập do nhà cung cấp hoặc server local cấp theo giao thức được hỗ trợ.

### 7.3. Tạo nhóm và chọn cách phối hợp

Trong **Nhóm AI & cách phối hợp → Tạo nhóm**, người dùng đặt tên, chọn các AI đã thêm và một chế độ. Có sẵn mẫu **Code: viết + rà lỗi** và **Giáo viên: soạn đề + rà biên** để chỉ cần gán AI vào vai trò; có thể sửa tên/chỉ dẫn vai trò ở Nâng cao. Một AI có thể tham gia nhiều nhóm; không cần nhân bản khóa.

| Chế độ | Cách chạy | Kết quả |
|---|---|---|
| Một AI | Chỉ gửi tới cấu hình đang chọn; có thể dùng vòng công cụ trong phạm vi giao | Hội thoại thông thường, ít cấu hình nhất |
| Nhiều AI tổng hợp | Các AI nhận cùng câu hỏi và snapshot chung được phép gửi; chạy song song trong hạn mức, rồi một AI được chỉ định tổng hợp | Xem từng câu trả lời, điểm thống nhất/bất đồng, phương án cuối có nguồn |
| Phân vai | AI lập hướng giải/soạn đề → AI viết code/config → AI phản biện → AI tổng hợp; chỉ các bước độc lập được chạy song song | Một quy trình có đầu vào/đầu ra từng bước và kiểm chứng bằng công cụ thật |

Chọn **AI tổng hợp** trực tiếp trong nhóm, mặc định gợi ý AI chính nhưng không tự chọn dịch vụ mới. Có lựa chọn **Chỉ so sánh, không gọi AI tổng hợp** để tránh thêm request. UI nêu rõ tổng hợp cũng là một lượt gọi AI. AI tham gia có thể đồng thời là AI tổng hợp, không cần có model thứ ba.

Nhóm có phạm vi ngữ cảnh/quyền công cụ, timeout mỗi AI/toàn lượt, số request/token và số lượt phản biện tối đa. Đề xuất mặc định **2 request AI đồng thời, 1 lượt phản biện**, điều chỉnh được; đây là giới hạn của scheduler MagIDE, không phải khả năng tối đa của provider. Với người dùng cơ bản chỉ hiện Chọn AI, Chế độ và AI tổng hợp; phần còn lại nằm trong Nâng cao.

### 7.4. Tổng hợp, bất đồng và lỗi một phần

1. Chốt snapshot/revision và cấu hình nhóm của lượt hiện tại; kiểm tra các thành viên còn hợp lệ trước khi gửi.
2. Gửi các nhánh theo chế độ, ghi nhận trạng thái, câu trả lời và usage riêng. Nhánh độc lập không tự nhận phản hồi của nhánh khác.
3. Đưa các phản hồi hoàn tất cùng ngữ cảnh được phép và kết quả công cụ liên quan cho AI tổng hợp. Kết quả ghi rõ nguồn đề xuất, điểm chưa thống nhất, điều đã kiểm chứng và điều cần kiểm tra. Không biểu quyết để kết luận code đúng hoặc test hợp lệ.
4. Patch/config được review và kiểm chứng bằng validator/Core/reference hiện có. Chỉ một phương án được chọn mới đi tiếp tới áp dụng/commit.

Nếu một AI timeout/lỗi, hiện `2/3 thành công` và cho phép tổng hợp phần đã có với nhãn thiếu kết quả; không gắn kết quả cho AI bị lỗi. Khi tất cả đều lỗi thì dừng và báo nguyên nhân. AI tổng hợp lỗi thì giữ nguyên các phản hồi để đọc/thử lại; không tạo bản tổng hợp giả. Chỉ so sánh cũng dùng được khi các model không hỗ trợ tool. Ở chế độ phân vai, lỗi bước bắt buộc phải dừng các bước phụ thuộc; không âm thầm bỏ qua bước tạo patch/kiểm chứng.

Dừng một nhánh không làm mất kết quả nhánh khác. Dừng tất cả hủy request đang chạy, hàng đợi và job thuộc lượt Agent đó; kết quả đến muộn bị bỏ qua. Retry chỉ chạy lại nhánh/bước được chọn, đánh dấu các bước tổng hợp phụ thuộc đã cũ; không áp dụng patch hay sinh test lần nữa ngoài ý muốn. Giữ kết quả cũ trong lịch sử và tạo bản tổng hợp mới sau khi có phản hồi thay thế.

Usage ghi theo AI và toàn lượt nếu provider trả về. Khi không có usage hiển thị Không được cung cấp. Chi phí chỉ là ước tính nếu có bảng giá người dùng cấu hình kèm ngày cập nhật; giới hạn request/token là cơ chế điều phối, không cam kết chặn tuyệt đối hóa đơn đã phát sinh phía dịch vụ.

### 7.5. Lưu cấu hình và lịch sử

- Hồ sơ AI có `id`, `name`, `adapter`, `base_url`, `model`, `credential_ref`, trạng thái bật, capability và hạn mức; cấu hình nhóm lưu danh sách ID/vai trò/AI tổng hợp. Có version schema để nâng cấp và import/export cấu hình **không kèm khóa/header bí mật**. Cấu hình import chưa tự bật/gửi request; xem lại endpoint và gán khóa trước khi dùng.
- Xóa/tắt cấu hình không xóa lịch sử; nhóm có thành viên thiếu phải hiện lỗi và cho chọn thay thế. Không tự xóa khóa còn được cấu hình khác tham chiếu. Lượt đang chạy giữ snapshot cấu hình; dừng trước khi đổi kết nối của lượt đó.
- Hội thoại lưu cục bộ theo workspace/bản soạn, có tùy chọn tắt lưu và xóa phiên. Lưu AI/model thực dùng, snapshot cấu hình nhóm, phản hồi từng nhánh, bản tổng hợp, nguồn kết quả công cụ và usage; không lưu khóa trong lịch sử.
- Đổi nhóm/model chỉ áp dụng cho lượt tiếp theo. UI cho chọn gửi lịch sử liên quan hoặc bản tóm tắt đã xem trước; không tự chuyển toàn bộ hội thoại/private context sang AI mới. Phản hồi bị ngắt đánh dấu chưa hoàn tất, không dùng làm patch/tool call hoàn chỉnh.

## 8. Lộ trình công việc

- [x] **Duyệt hướng tạo hình và làm các pose chính**: người dùng chọn cả A/B/C; ba atlas mới, 36 khung, mây tách rời bay quanh bò.
- [x] **Dựng desktop pet và cơ chế di chuyển**: nền trong suốt, drag/click, tự đi có thể tắt, hit mask, clamp theo screen, lưu vị trí và vòng đời. Còn kiểm chứng rộng trên nhiều màn hình vật lý/DPI.
- [x] **Dựng chat bubble và cài đặt Gam**: mở/thu theo pet, neo theo mép, resize, giữ focus/cuộn/tin mới; fixture và UI Windows thực.
- [x] **Làm AI của tôi và adapter nền**: CRUD/import/export metadata, nhập model/endpoint/khóa, kiểm tra chat/stream; Credential Manager/DPAPI/RAM có thông báo, Chat Completions và Ollama, snapshot public/teacher. Native tool capability probe còn ở bước vòng Agent.
- [x] **Làm nhóm AI và hỏi đáp/tổng hợp**: chọn một AI/nhiều AI, tổng hợp, scheduler/hạn mức, kết quả nhánh/lỗi một phần, lưu hội thoại có nguồn; đã kiểm tra bằng HTTP fixture, chưa gọi dịch vụ công khai bằng tài khoản người dùng.
- [x] **Thêm sửa code/Markdown qua diff**: base hash/revision, apply/undo, autosave và bảo vệ tài liệu đã đổi.
- [x] **Nối công cụ chạy/kiểm chứng** qua Core job router: kết quả thực, không giành job; chạy code và reference/validator, thẻ kết quả thực. Không tự nhận AC hoặc tự nộp online.
- [x] **Nối công cụ NoCode/Blockly/test/reference**: schema/catalog/compiler, staging toàn lô, validator/reference, snapshot draft và commit sau review/kiểm chứng; ba kiểu sinh được kiểm tra với Core thật.
- [x] **Hoàn thiện phân vai và vòng Agent có giới hạn**: mẫu Code/Giáo viên, vai đọc/viết riêng và một dispatcher; dedup/retry/cancellation/usage, ngữ cảnh từng AI; bốn adapter với fixture riêng cho Responses/Messages/Ollama/Chat Completions.
- [x] **Kiểm thử, demo và portable**: 42 ca Gam/não bằng HTTP fixture + Core thật, hồi quy IDE/teacher; portable qua cả pet/multi-AI và native tools bốn giao thức, staging/commit/export 3/23. Chưa dùng tài khoản API công khai; người dùng tự thêm model/khóa và kiểm tra kết nối trước khi dùng dịch vụ của mình.

Các mốc bàn giao: **AG1-UI** duyệt tạo hình và demo Gam kéo thả/animation/chat bubble; **AG1-A** tự thêm ít nhất hai cấu hình AI, hỏi đáp Code/Giáo viên, hỏi song song và tổng hợp thật; **AG1-B** diff + chạy kiểm tra code; **AG1-C** soạn đề + sinh test có kiểm chứng; **AG1-D** phân vai, adapter bổ sung, vòng thực hiện trong phạm vi và đóng gói. AG1-A phải kết nối được hai endpoint tương thích khác nhau và nhiều model cùng endpoint; các kiểm tra thực dùng cấu hình người dùng chọn, không chỉ demo giả nhiều AI.

## 9. Tiêu chí nghiệm thu

- Thêm hai AI khác endpoint và hai model cùng endpoint qua Cài đặt, sửa/nhân bản/tắt/xóa không cần đổi mã app; test lỗi khóa/model/endpoint và cấu hình thiếu capability. Khóa không xuất hiện trong log, lịch sử, file đề hay cấu hình export.
- Một lượt hỏi hai AI cho hai phản hồi có nguồn và bản tổng hợp từ AI đã chọn; chế độ Chỉ so sánh không gọi thêm model. Kiểm tra snapshot ngữ cảnh, quyền nhận dữ liệu và thay nhóm/model giữa các lượt.
- Một nhánh timeout, AI tổng hợp lỗi, tất cả nhánh lỗi, model không có tool: UI giữ đúng kết quả/trạng thái và không bịa bản tổng hợp. Kiểm tra hủy riêng/hủy tất cả, retry và kết quả đến muộn; không lặp thao tác Core hoặc áp dụng patch.
- Scheduler không vượt số request đồng thời/hạn mức đã cấu hình; tính cả lượt tổng hợp và phản biện. Nhiều AI không sửa/chạy Core song song; patch bất đồng phải review và kết luận dựa kết quả kiểm tra thật. Chuyển provider dự phòng chỉ theo tuyến người dùng đã chọn.
- Import cấu hình không tự gửi request hoặc mang theo khóa; xóa cấu hình giữ lịch sử và báo nhóm bị thiếu thành viên. Kiểm tra fixture riêng cho Chat Completions/Ollama và từng adapter bổ sung, cùng lỗi framing stream/tool.
- Stream/hủy không treo GUI; lỗi mạng/model/quota không làm mất code hoặc tạo một lô test dở dang.
- Sửa code/Markdown áp dụng đúng tài liệu và một bước Undo; đổi tab hay sửa buffer trong lúc đợi thì diff cũ không ghi đè dữ liệu mới.
- Case code: đọc một lỗi từ kết quả chạy thật, đề xuất diff, áp dụng và chạy lại; kết quả tóm tắt khớp log Core, không dựa vào lời model tự nhận đã chạy.
- Case giáo viên: giữ nguyên 3 test mẫu nhập tay, thêm 20 test private cho bài hoán vị `0..n-1`, cận n/nhóm phủ/seed đã chọn; validator và reference qua. Export học sinh có 3 mẫu; bản giáo viên có đủ 23 test.
- Cận như `2^64`, biểu thức phụ thuộc n, seed lớn và hoán vị phải qua math/schema hiện có, không bị ép sang số thực hoặc tự giới hạn ở `10^18`.
- Reference timeout/lỗi, config sai hoặc draft đổi revision trong khi chạy → không commit. Chạy lại cùng config/seed cho cùng Input.
- Hủy request sau khi tool đã hoàn thành không chạy tool lần nữa; Dừng Agent không hủy job chạy/debug do người dùng khởi tạo độc lập.
- Test context bảo đảm học sinh không gửi private test/reference, API key và cache đăng nhập; tệp/log không thể tự cấp quyền gọi công cụ khác.
- App khởi động và dùng offline khi không có AI; hội thoại dài không khiến editor chậm rõ rệt. Gam không làm editor đổi kích thước và không truy cập màn hình ngoài phạm vi dữ liệu được chọn trong MagIDE.
- Kéo Gam qua các mép/màn hình, đổi DPI 100/125/150/200%, rút màn hình, khôi phục vị trí; pet/chat không bị mất ngoài vùng làm việc. Phân biệt click/drag, phần trong suốt không chặn chuột.
- Thu nhóm Công cụ không ẩn Gam; ẩn/mở pet hoặc chat không gửi lại request, mất hội thoại hay hủy nhầm job. Nút Dừng hủy đúng tác vụ Agent, lệnh Hiện Gam luôn gọi lại được.
- Gam tự đi khi bật; mở chat/đang kéo thì dừng đi. Tin mới và animation không giành focus, không ép cuộn khi đọc lịch sử. Giảm chuyển động vẫn dùng được đầy đủ chat/tool.
- Khi MagIDE thu nhỏ, Gam tuân theo tùy chọn hiển thị; khi thoát app không còn cửa sổ, timer hay worker pet bị bỏ lại. Đo CPU/RAM idle/animation và nhiều lần mở/thu chat; kiểm tra portable giữ alpha của sprite và hành vi thật trên Windows.

M4.6 chỉ có kế hoạch. M4.7 đã thêm Gam, nhiều AI và não native tool như báo cáo; không kèm khóa/model tải sẵn, chưa gọi dịch vụ AI trả phí. Model discovery/header tùy biến, mở rộng cấu hình và kiểm chứng mọi provider/màn hình vẫn là các hạng mục bổ sung.
