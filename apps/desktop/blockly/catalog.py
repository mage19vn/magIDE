"""Shared block catalogue consumed by the offline web editor and backend compiler."""
from ..ui_config import ui_value
GROUPS = [
    ("program", "Bắt đầu & ghi Input", ui_value('blockly.catalog.color.1')),
    ("data", "Sinh dữ liệu", ui_value('blockly.catalog.color.2')),
    ("math", "Biến & phép toán", ui_value('blockly.catalog.color.3')),
    ("bit", "Bit & mặt nạ", ui_value('blockly.catalog.color.4')),
    ("control", "Điều kiện & vòng lặp", ui_value('blockly.catalog.color.5')),
    ("collection", "Danh sách · Set · Map", ui_value('blockly.catalog.color.6')),
    ("constraint", "Ràng buộc & ngân sách", ui_value('blockly.catalog.color.7')),
    ("function", "Hàm & nâng cao", ui_value('blockly.catalog.color.8')),
]


def field(name, label, default="", kind="text", options=None):
    return dict(name=name,label=label,default=default,kind=kind,options=options or [])


def block(key,label,group,fields=(),bodies=(),tip="",output=None):
    return dict(type="mag_"+key,label=label,group=group,fields=list(fields),bodies=list(bodies),tooltip=tip,output=output)


def var(default="x"):return field("VAR","biến",default,"variable")
def text(key,label,value):return field(key,label,value)
def menu(key,label,default,options):return field(key,label,default,"dropdown",options)
def check(key,label,default="FALSE"):return field(key,label,default,"checkbox")

TYPES=[("Tự suy ra","auto"),("Số nguyên","int"),("Đúng/sai","bool"),("Chuỗi","str"),("Danh sách","list[any]"),("Tập hợp","set[any]"),("Ánh xạ","dict[any,any]"),("Linh hoạt","any")]
POLICY=menu("POLICY","chọn theo","group",[("Nhóm phủ test","group"),("Random thuần","pure")])
BOUNDS=[text("MIN","cận dưới","0"),text("MAX","cận trên","100")]
GRAPH=[text("N","số đỉnh","n"),text("START","đánh số từ","1"),check("WEIGHTED","có trọng số"),text("WMIN","trọng số min","1"),text("WMAX","trọng số max","100")]

BLOCKS = [
    block("start","Khi sinh một test","program",bodies=[("BODY","thực hiện")],tip="Mỗi lần chạy tạo một Input. Seed, index và nhóm phủ do MagIDE truyền vào."),
    block("write","Ghi Input","program",[menu("MODE","cách ghi","line",[("Một dòng","line"),("Các dòng của bảng","rows"),("Nối trên dòng hiện tại","value"),("Xuống dòng","newline")]),text("EXPR","giá trị / danh sách","[n, a]")],tip="[n,a] mở rộng cả dãy a. Muốn n và a hai dòng, dùng hai khối Ghi Input."),
    block("template","Ghi theo khuôn","program",[field("TEXT","khuôn","{n}\n{a}","multiline")],tip="Dùng {tên_biến}, dấu cách và xuống dòng; có thể chèn số/ký tự cố định."),
    block("random","Sinh số nguyên","data",[var("n"),*BOUNDS,menu("ROLE","vai trò","size",[("Kích thước / số lượng","size"),("Giá trị dữ liệu","data")]),POLICY],tip="Nhập công thức: 2^64-1, n^2, min(n,100). Cận có thể dùng biến đã khai báo trước."),
    block("array","Sinh dãy số","data",[var("a"),text("LENGTH","độ dài","n"),*BOUNDS,check("UNIQUE","không trùng"),menu("ORDER","thứ tự","any",[("Bất kỳ","any"),("Tăng","ascending"),("Giảm","descending")]),POLICY],tip="Dãy dài n, cận 0 và n-1, không trùng → hoán vị 0…n−1."),
    block("permutation","Sinh hoán vị","data",[var("p"),text("LENGTH","độ dài","n"),text("START","bắt đầu từ","1")],tip="Thuật toán xáo trộn hữu hạn, không bốc lại để loại trùng."),
    block("string","Sinh chuỗi","data",[var("s"),text("LENGTH","số ký tự","n"),text("ALPHABET","ký tự cho phép","abc")],tip="Mỗi ký tự lấy từ tập cho phép. Độ dài có thể phụ thuộc biến trước."),
    block("matrix","Sinh ma trận","data",[var("a"),text("ROWS","số hàng","r"),text("COLS","số cột","c"),*BOUNDS]),
    block("intervals","Sinh các đoạn l ≤ r","data",[var("segments"),text("COUNT","số đoạn","q"),*BOUNDS],tip="Mỗi đoạn sinh l trước, rồi r trong [l,max]. Nhóm đoạn đơn/toàn miền dùng đúng quan hệ."),
    block("points","Sinh điểm / cặp số","data",[var("points"),text("COUNT","số điểm","n"),text("XMIN","x nhỏ nhất","-100"),text("XMAX","x lớn nhất","100"),text("YMIN","y nhỏ nhất","-100"),text("YMAX","y lớn nhất","100"),check("UNIQUE","không trùng cặp")],tip="Lấy cặp không hoàn lại khi chọn không trùng; không lặp bốc lại để loại trùng."),
    block("tree","Sinh cây","data",[var("edges"),*GRAPH],tip="Cây vô hướng liên thông n−1 cạnh. Nhóm đường đi/sao/cân bằng điều khiển hình dạng."),
    block("graph","Sinh đồ thị / DAG","data",[var("edges"),*GRAPH,text("M","số cạnh","m"),check("DIRECTED","có hướng"),check("CONNECTED","liên thông"),check("DAG","không chu trình (DAG)")],tip="Không khuyên/trùng cạnh; DAG luôn có hướng. Liên thông yếu cho graph có hướng."),
    block("choice","Chọn theo trọng số","data",[var("kind"),text("VALUES","các lựa chọn","[1, 2, 3]"),text("WEIGHTS","trọng số (rỗng = đều)","[]")],tip="Trọng số nguyên không âm. Tập rỗng bị báo lỗi thay vì lặp vô hạn."),
    block("assign","Đặt giá trị biến","math",[var(),menu("TYPE","kiểu","auto",TYPES),text("EXPR","giá trị","0")],tip="Dùng công thức, list [1,2], tuple (u,v), set(), map(), hoặc gọi hàm. Có thể nối khối giá trị vào ô VALUE."),
    block("expression","Biểu thức","math",[text("EXPR","công thức","n^2")],output="Any",tip="Phép toán nguyên chính xác, so sánh, len(a), a[i], các hàm đã định nghĩa."),
    block("variable","Giá trị biến","math",[var("n")],output="Any"),
    block("compare","So sánh","math",[text("LEFT","vế trái","n"),menu("OP","phép so sánh","<=",[("≤","<="),("<","<"),("=","=="),("≠","!="),("≥",">="),(">",">")]),text("RIGHT","vế phải","100")],output="Boolean"),
    block("arithmetic","Phép toán","math",[text("LEFT","vế trái","n"),menu("OP","phép toán","+",[("+","+"),("−","-"),("×","*"),("÷ nguyên","/"),("lũy thừa","^"),("modulo","%")]),text("RIGHT","vế phải","1")],output="Integer"),
    block("if","Nếu · thì · khác","control",[text("COND","điều kiện","n > 1")],[('THEN','thì'),('ELSE','nếu không')],tip="Có thể gõ điều kiện hoặc nối khối so sánh vào TEST. Hỗ trợ and/or/not, in, 0 <= x <= n."),
    block("for","Lặp theo chỉ số","control",[var("i"),text("FROM","từ","1"),text("TO","đến (gồm cả cận)","n"),text("STEP","bước","1")],[('BODY','thực hiện')]),
    block("foreach","Với mỗi phần tử","control",[var("item"),text("VALUES","trong danh sách","a")],[('BODY','thực hiện')]),
    block("while","Lặp khi điều kiện đúng","control",[text("COND","điều kiện","len(S) < n")],[('BODY','thực hiện')],tip="Có trần số bước và thời gian. Dùng Thoát lặp khi đã đạt yêu cầu."),
    block("break","Thoát vòng lặp","control"),block("continue","Sang lượt lặp tiếp","control"),
    block("collection","Thay đổi danh sách / set / map","collection",[var("a"),menu("OP","thao tác","append",[("Thêm cuối list","append"),("Thêm vào set","add"),("Bỏ khỏi set nếu có","discard"),("Xóa giá trị","remove"),("Xóa phần tử cuối list","pop"),("Gán tại vị trí / key","put"),("Xóa tại vị trí / key","delete"),("Sắp xếp tăng","sort"),("Xáo trộn","shuffle")]),text("KEY","vị trí / key","0"),text("VALUE","giá trị","x")],tip="Chỉ số list từ 0. Khối chỉ hiện tham số cần thiết cho thao tác đã chọn."),
    block("assert","Yêu cầu điều kiện","constraint",[text("COND","điều kiện","0 <= x <= n"),text("MESSAGE","nếu sai, báo","Dữ liệu không thỏa ràng buộc")]),
    block("retry","Thử lại đến khi hợp lệ","constraint",[text("TRIES","tối đa lần thử","100"),text("COND","đạt khi","x != 0")],[('BODY','sinh thử')],tip="Dữ liệu/Output/ngân sách của lần thử thất bại được khôi phục. Khai báo biến kết quả trước khối này."),
    block("budget","Khai báo tổng ngân sách","constraint",[text("NAME","tên","n"),text("TOTAL","tổng tối đa","10^5")]),
    block("budget_number","Sinh số có dự trữ ngân sách","constraint",[var("n"),text("NAME","ngân sách","n"),*BOUNDS,text("REMAINING","case còn lại","T-i"),text("RESERVE","mỗi case còn lại ít nhất","1")],tip="Cận trên được giao với ngân sách còn lại sau dự trữ. Không âm thầm thay đổi cận dưới."),
    block("consume","Trừ ngân sách","constraint",[text("NAME","ngân sách","n"),text("AMOUNT","lượng dùng","n")]),
    block("function","Định nghĩa hàm","function",[text("NAME","tên hàm","make_value"),text("PARAMS","tham số (tên:kiểu)","x:int"),menu("RETURNS","trả về","int",TYPES[1:])],[('BODY','nội dung hàm')],tip="Đặt riêng ngoài entry. Có thể gọi đệ quy; tối đa 64 mức lời gọi."),
    block("return","Trả kết quả","function",[text("EXPR","kết quả","x")]),
    block("call","Gọi hàm","function",[text("NAME","hàm","make_value"),text("ARGS","tham số","n")],output="Any"),
    block("python","Hàm Python bổ sung","function",[text("NAME","tên hàm","custom_value"),text("PARAMS","tham số (tên:kiểu)","x:int"),menu("RETURNS","trả về","int",TYPES[1:]),field("CODE","thân hàm","return x * 2","multiline")],tip="Nâng cao: nội dung thân hàm chạy trong tiến trình generator, cùng giới hạn thời gian với file sinh."),
]
BLOCKS.extend([
    block('bit_binary','Phép toán bit','bit',[text('LEFT','số thứ nhất','n'),menu('OP','phép','bit_and',[('AND · &','bit_and'),('OR · |','bit_or'),('XOR','bit_xor'),('Dịch trái · <<','shl'),('Dịch phải · >>','shr')]),text('RIGHT','số thứ hai / số bit','1')],output='Integer',tip='AND, OR, XOR và dịch trái/phải trên số nguyên lớn. Dịch phải số âm giữ bit dấu. Trong công thức dùng bit_xor(a,b); ^ vẫn là lũy thừa.'),
    block('bit_not','Đảo bit · NOT','bit',[text('VALUE','số nguyên','n')],output='Integer',tip='Đảo mọi bit: ~n = -n-1. Muốn đảo trong k bit, dùng (~n) & bit_mask(k).'),
    block('bit_get','Đọc một bit','bit',[text('VALUE','số nguyên','n'),text('BIT','vị trí từ 0','0')],output='Integer',tip='Trả 0 hoặc 1. Bit 0 là bit thấp nhất bên phải. Có thể dùng vị trí là công thức.'),
    block('bit_update','Bật / tắt / đảo một bit','bit',[menu('OP','thao tác','bit_set',[('Bật thành 1','bit_set'),('Tắt thành 0','bit_clear'),('Đảo 0 ↔ 1','bit_flip')]),text('VALUE','số nguyên','n'),text('BIT','vị trí từ 0','0')],output='Integer',tip='Trả số mới sau khi sửa một bit. Nối vào Đặt giá trị biến để lưu kết quả; số gốc không tự thay đổi.'),
    block('bit_info','Đếm / độ dài / bit thấp','bit',[menu('OP','lấy','popcount',[('Đếm bit 1 · popcount','popcount'),('Độ dài nhị phân','bit_length'),('Giá trị bit 1 thấp nhất · lowbit','lowbit')]),text('VALUE','số nguyên','n')],output='Integer',tip='popcount và bit_length tính trên trị tuyệt đối. lowbit(n) = n & (-n); cả ba trả 0 với n=0.'),
    block('bit_mask','Tạo mặt nạ k bit','bit',[text('WIDTH','số bit','64')],output='Integer',tip='Trả 2^k-1, gồm k bit 1. k=0 trả 0; hỗ trợ 64, 256 và công thức, trong quota BigNum.'),
])
BY_TYPE={b['type']:b for b in BLOCKS}
