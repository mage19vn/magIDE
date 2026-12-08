# Gói đề JSON — M2

Gói v1 là một JSON UTF-8 tự chứa. `statement_md`, solution source, input và answer đều
inline; không giải nén archive hay đọc tài nguyên theo đường dẫn trong đề.

```json
{
  "format": "magide.problem",
  "schema_version": 1,
  "kind": "judge",
  "id": "sum",
  "title": "Tổng hai số",
  "statement_md": "# Tổng hai số\n\nĐọc a, b và in tổng.\n",
  "languages": ["cpp", "python"],
  "limits": {"wall_ms": 1000, "memory_mib": 256, "output_bytes": 8388608},
  "checker": {"type": "tokens", "version": 1},
  "io": {"mode": "stdio"},
  "solutions": [
    {"language": "python", "source": "a,b=map(int,input().split());print(a+b)\n", "explanation_md": "Cộng hai số."}
  ],
  "tests": [
    {"id": "001", "input": "2 3\n", "answer": "5\n", "visibility": "sample"},
    {"id": "002", "input": "-1 1\n", "answer": "0\n", "visibility": "private"}
  ]
}
```

- `id` đề/test: 1–64 ký tự ASCII chữ/số/`_`/`-`; ID test duy nhất trong gói.
- `kind`: `judge` có ít nhất 1 test; `statement` là bản xuất công khai chỉ đọc, không có
  solution/test private và không được chấm. `solutions` bắt buộc là mảng, có thể rỗng.
- Ngôn ngữ: `cpp` (C++17), `python`; không trùng. Mỗi ngôn ngữ có tối đa một solution.
- `checker.type`: `tokens` tách bằng ASCII whitespace rồi so byte từng token;
  `exact` so byte nguyên trạng (LF/CRLF khác nhau). `float` so từng token số thực,
  dùng `absolute_tolerance` và `relative_tolerance` hữu hạn trong 0..1, ít nhất một giá trị dương.
  Chấp nhận khi `abs(actual - expected) <= max(absolute_tolerance, relative_tolerance * abs(expected))`;
  số token phải bằng nhau, NaN/vô cực và token không phải số đều bị từ chối.
  Cả ba dùng `version: 1`.
- `difficulty_stars`: số nguyên 0–6; bỏ trường hoặc `null` nghĩa là chưa xếp sao.
  Mức 0 sao khác với chưa xếp sao. Trường được giữ khi xuất MGJ và đóng gói MGC.
  Test v1 là văn bản UTF-8, không có encoding nhị phân riêng. Output chương trình là raw bytes;
  ký tự không UTF-8 chỉ được thay khi preview, không thay khi so đáp án.
- `input` và `answer` bắt buộc là chuỗi, **chuỗi rỗng hợp lệ**, thiếu trường là lỗi.
- IO `stdio`: stdin/stdout. IO `files`: thêm `input_file`/`output_file`, bắt buộc có tệp output.
  IO `auto`: cũng tạo input tệp; dùng output tệp nếu có, còn lại stdout. Tên tệp là basename
  an toàn, không chứa đường dẫn, không dùng tên thiết bị Windows hoặc các tệp supervisor.
- JSON tối đa 16 MiB, tối đa 500 test; từng input/answer ≤1 MiB; statement ≤2 MiB;
  từng solution/source ≤5 MiB. Wall time 100–60000 ms/test; output 1–8388608 byte/test.
  Output quota gồm stdout + stderr + output tệp. Supervisor có thể ghi vượt quota trong một
  khoảng polling trước khi dừng, không phải giới hạn ổ đĩa tuyệt đối.
- `memory_mib` (1–65536) là thông tin, `memory_enforced: false` trong kết quả;
  không suy ra MLE từ RE. Compile timeout 30 giây, output compile 8 MiB.
- Các trường bổ sung như `source`/`generator`/`provenance` phục vụ tác giả. Bộ chấm không
  chạy mã generator/solution hay đọc file do JSON tham chiếu.

Core kiểm tra lại gói khi nộp, khớp SHA-256 canonical JSON với bản đã mở; nếu gói thay đổi,
báo `data_error` và yêu cầu mở lại. Code và gói được snapshot trước khi chấm. Report có hash,
language/tool version, limits/checker/IO, số test đạt và kết quả theo thứ tự test.
Nếu không có CE/lỗi hệ thống/hủy, verdict tổng là verdict không AC đầu tiên; tất cả AC thì tổng AC.
CE dừng trước test; lỗi hệ thống/hủy không phải verdict của thí sinh, các test còn lại `NOT_RUN`.

Test private và solution vẫn nằm trong gói đầy đủ trên máy; ẩn ở giao diện không phải bảo mật
đối với người giữ file. Xuất công khai dùng danh sách trường cho phép, bỏ seed và dữ liệu bổ sung.

## Bản soạn M3 và metadata tác giả

`magide.author` schema_version 1 là JSON làm việc, tách khỏi gói `magide.problem` xuất đi:

```json
{
  "format": "magide.author",
  "schema_version": 1,
  "reference_language": "python",
  "batch_number": 0,
  "document": {"format": "magide.problem", "schema_version": 1, "kind": "judge"},
  "generator_settings": {"nocode": {}, "file": {}, "wall_ms": 3000}
}
```

Ví dụ trên chỉ minh họa envelope; `document` thực tế có metadata/statement/languages/limits/
checker/io/solutions/tests như gói đề. Bản soạn cho phép tests rỗng hoặc thiếu answer;
chưa đủ điều kiện xuất/chấm vẫn lưu được. Xem [bản soạn hoàn chỉnh](../examples/author/SUM_ARRAY.magide.json).

Test tác giả có thêm `answer_origin` (`kind`, `input_hash`, và `source_hash`/`tool_version`
khi dùng reference), `provenance` của NoCode/file. Export M3 kiểm tra input hash còn khớp;
với reference, source hash phải khớp một lời giải đang lưu. `authoring` trong gói giáo viên
giữ generator_settings/reference_language/batch_number, bỏ đường dẫn file sinh trên máy.

M3 yêu cầu **đúng 3 test sample** khi xuất. Bản học sinh vẫn dùng schema v1, `kind=statement`,
`solutions=[]`, chỉ 3 test mẫu với id/input/answer/visibility; không authoring/seed/provenance.
Bản giáo viên `kind=judge`, toàn bộ tests và solutions; M2 tiếp tục nhận gói cũ có số mẫu khác 3.
Chi tiết form, seed, file sinh và quota tại [hướng dẫn M3](authoring.md).

Từ core 0.4.1, NoCode hỗ trợ cận BigNum dạng chuỗi thập phân, ví dụ
`{"name":"n","type":"int","min":"-1000000000000000000000000000000","max":"1000000000000000000000000000000"}`.
Form nhận thêm `10^N` và chuẩn hóa về chuỗi chữ số trước khi lưu/gửi core. Không lưu BigNum
bằng JSON float. Input/answer vẫn là text UTF-8 như trước, bộ chấm không giới hạn độ lớn số.

Config NoCode có thêm `total_count` (bằng tổng count các group) và `distribution`
(`uniform`, `boundary`, `near_zero`, `clustered`). UI tự tính count nhóm `random` bằng
tổng yêu cầu trừ các nhóm khác. Config cũ thiếu hai trường vẫn dùng tổng groups và uniform.
Test sinh từ UI mặc định private; test mẫu nhập riêng hoặc giáo viên chủ động chọn từ bảng.

## Structured-v1 (core 0.5.0)

Config NoCode có `engine: "structured-v1"` khi dùng khối phức hợp hoặc cận biểu thức.
Vẫn dùng seed/groups/total_count/distribution; `ui` là metadata form, không chạy mã.
Ví dụ nhiều case có tổng n ≤ 100:

```json
{
  "engine": "structured-v1", "seed": 2027,
  "fields": [
    {"name":"t","type":"int","min":1,"max":3,"role":"size"},
    {"name":"cases","type":"repeat","count":"t","fields":[
      {"name":"n","type":"int","min":1,"max":80},
      {"name":"edges","type":"tree","vertices":"n"}
    ]}
  ],
  "budgets":{"n":100},
  "groups":[{"id":"path","pattern":"tree_path","count":1,"size_mode":"max"}],
  "total_count":1
}
```

Thêm type `permutation` (length/start), `tree` (vertices/weight tùy chọn), `graph`
(vertices/edges/directed/dag/connected/weight), `repeat` (count/fields), `records`
(count/variants; mỗi variant có prefix và fields các số nguyên). Cận/kích thước tham chiếu
biến trước; `+ - * / % ^` (hoặc `**`), min/max và ngoặc là parser riêng checked i128, không eval.
Giá trị BigNum hằng vẫn dùng helper decimal, không ép qua i128.

Form tính biểu thức hằng như `2^64-1` chính xác rồi lưu min/max dạng thập phân
(chuỗi nếu vượt i64). Khai báo có thể giữ `math: {"max":"2^64-1"}` để mở lại công thức.
`ui.parameters` giữ các biểu thức của form preset; `ui.seed_expression` giữ cách nhập seed.
`budgets` nhận số nguyên hoặc biểu thức hằng có kết quả trong 0…1000000.
Biểu thức phụ thuộc biến vẫn là chuỗi (`"max":"n^2"`, `"length":"n"`) và được core tính
trên giá trị đã sinh của từng case. Không tham chiếu vào phần tử dãy hay biến chưa có.

`ui.input_template` là khuôn bố trí tên biến do giáo viên gõ, ví dụ `"n a"` hoặc
`"t\ncases:\n    n q\n    a\n    queries"`. UI biên dịch thành thứ tự fields và
`join_previous` để core dùng trực tiếp. Khối repeat theo thụt lề, mỗi tên đúng một lần
trong phạm vi; blank/comment bỏ qua, không thực thi source hoặc nội suy biểu thức.
Số, dãy, chuỗi, hoán vị hỗ trợ join_previous; khối nhiều dòng đứng riêng trong khuôn.
Teacher giữ cấu hình/formulas/template, student vẫn loại toàn bộ cấu hình sinh test.

Variant có thể chỉ có prefix và fields rỗng để biểu diễn lệnh không đối số. Khối lặp có scope
riêng; ngân sách theo tên biến dùng chung cho toàn Input, dự trữ min của phần chưa sinh.
Nhóm thêm: tree_path/tree_star/tree_balanced, graph_sparse/graph_dense, queries_single/queries_full.
Đồ thị có hướng connected là liên thông yếu; không hứa mọi đồ thị liên thông được lấy đều.

`generator_settings.validator` lưu enabled/language/source và tên file tùy chọn. Khi bật, UI
gửi source snapshot cho core author. Core compile một lần, stdin chứa Input, exit 0 chấp nhận;
kiểm tra lại mọi test lúc export. Teacher giữ `input_validation` (hash source/input/tool version),
student loại trường này cùng metadata riêng. M2 judge không tự chạy validator/generator từ gói đề.

## Blockly-v1 (core 0.6.0)

`generator_settings.blockly` giữ `schema_version:1`, `compiler_version:"1.0.0"`,
`blockly_version:"13.5.0"`, `runtime_version:"magide-blockly-1"`, workspace/viewport,
seed và công thức seed, total_count/groups/strategy/distribution, trace, hash và generated_source.
`.blockly.json` dùng `{format:"magide.blockly", blockly:{...settings}}`.
Schema mới bị từ chối mà không ghi lại tệp; block chưa biết được giữ nguyên, không deserialize rồi mất khối.

Workspace dùng codec `magide_graph:1`: `roots` là danh sách ID khối gốc;
`blocks.blocks` chứa mọi node phẳng; `next.block` và `inputs.NAME.block/shadow` tham chiếu ID.
`variables` cùng metadata Blockly được giữ nguyên. Codec tương đương JSON serializer chính thức,
tránh giới hạn đệ quy JSON/deepcopy cho chuỗi dài; nhận workspace serializer lồng cũ và chuẩn hóa khi lưu.
Mọi liên kết phải tồn tại, không chu trình/ID trùng/nhiều cha. JS inflate trước khi nạp Blockly.

Author request dùng `mode:"blockly"` hoặc `"preview"`, config `engine:"blockly-v1"`,
`program_hash` (SHA256 source), runtime_version, seed, groups, total_count, distribution và trace;
generator là Python source vừa biên dịch. Core kiểm hash trước khi chuẩn bị runtime một lần/lô.
Context JSON qua stdin chứa seed/index/group/size_mode/distribution/trace, stdout chỉ chứa Input.
Seed con là 16 chữ số hex đầu (64 bit, big-endian) của SHA256 `ROOT_SEED:blk-GROUP_ID-INDEX_4_DIGITS`.
Group/index được giữ trong provenance; đổi vị trí/zoom/collapse không đổi source hash.

Workspace là nguồn chỉnh sửa; generated_source chỉ là cache đối chiếu và luôn được compiler dựng lại khi chạy.
Teacher export giữ authoring và provenance; student export loại tất cả metadata riêng theo hợp đồng M3.
Preview trả `blockly` gồm tóm tắt biến và timeline có ID khối (≤64 KiB); trace không làm đổi stdout.
