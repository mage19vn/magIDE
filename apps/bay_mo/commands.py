"""Explicit pet commands. No shell, arbitrary file access or device control."""
import re

from .model import ACTIVITIES, SHARING_SESSION_SECONDS


ALIASES = {"heart":"hearts","tim":"hearts","om":"hug","grass":"graze","co":"graze",
           "nhay":"jump","liem":"lick","ngu":"sleep","stop_walk":"idle"}


def parse_command(text):
    match=re.fullmatch(r"/([a-zA-Z_]+)(?:@[A-Za-z0-9_]+)?(?:\s+([\s\S]*))?",text.strip())
    if not match:return None
    return match[1].lower(),(match[2]or"").strip()[:1500]


HELP = f"""Bầy Mo · hướng dẫn nhanh
/guide — nhớ lại các lệnh bất cứ lúc nào
/help — mở cùng hướng dẫn này
/status — xem Mo đang làm gì
/heart /hug /grass /lick /jump /sleep
/walk — đi dưới đáy, cụng cạnh, leo nửa màn hình rồi rơi
/idle — bật Pet đứng yên (vẫn làm trò tại chỗ)
/wave /dance /spin /shy /read
/stars /bubbles /stretch /sneeze /celebrate
/flower /sit /float /blush /rain /yawn
/action tên — chọn một trong 24 trò
/home — gọi Mo về góc màn hình
/remind water|eyes|love — gửi một lời nhắc
/say nội dung — gửi lời nhắn nổi bật
/screen — xin chia sẻ ảnh màn hình cập nhật
/camera — xin chia sẻ ảnh camera cập nhật
/stop — dừng ngay phiên chia sẻ
Màn hình/camera: Mây chọn nguồn và cho phép một lần tại lần mở đầu hoặc Cài đặt → Chia sẻ → Thiết lập camera và màn hình. Mo nhớ quyền riêng trên máy này cả sau khi mở lại; quyền không đi theo ZIP. Sau đó /screen hoặc /camera mở nguồn đã cho phép, không hỏi lại. Chưa cấp thì Mo hỏi tại máy. Thanh nhỏ đếm ngược và Dừng luôn hiện. Mỗi phiên tối đa {SHARING_SESSION_SECONDS//60} phút, ảnh cập nhật mỗi 5 giây; không thu âm. Nút Dừng tại máy thu hồi quyền đã nhớ, /stop chỉ dừng phiên hiện tại. Thoát Mo dừng chia sẻ, giữ lựa chọn; không tự mở lại khi khởi động."""


BOT_COMMANDS = [{"command":key,"description":text} for key,text in [
    ("guide","Hướng dẫn và các lệnh của Bầy Mo"),("help","Các lệnh của Bầy Mo"),("status","Mo đang làm gì?"),("heart","Thả tim cho Mây"),
    ("hug","Một cái ôm mềm"),("grass","Cho Mo gặm cỏ"),("jump","Mo nhảy lên"),
    ("lick","Mo liếm màn hình"),("walk","Đi dưới đáy, cụng cạnh, leo rồi rơi"),("idle","Cho Mo đứng yên"),
    ("sleep","Mo ngủ một chút"),("dance","Mo nhảy múa"),("home","Gọi Mo về"),
    ("say","Gửi lời nhắn nổi bật"),("remind","Nhắc water, eyes hoặc love"),
    ("screen","Xin chia sẻ màn hình, cần đồng ý trên máy"),
    ("camera","Xin mở camera, cần đồng ý trên máy"),("stop","Dừng phiên chia sẻ ngay"),
]]
