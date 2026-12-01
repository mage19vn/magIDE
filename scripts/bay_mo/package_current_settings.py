"""Create a private gift package with saved settings; never export chat or live sessions."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from PySide6.QtCore import QSettings
from apps.bay_mo.configuration import PortableConfig
from apps.bay_mo.model import DEFAULTS, Preferences, atomic_json, clean_preferences


def digest(path):
    with path.open("rb")as source:return hashlib.file_digest(source,"sha256").hexdigest()


def personalize_instructions(target):
    guide=target/"HUONG-DAN-TELEGRAM.md"
    text=guide.read_text(encoding="utf-8")
    text=text.replace("bản ZIP mới không chứa token thật","gói cá nhân này có sẵn cấu hình Telegram hiện tại")
    guide.write_text(text,encoding="utf-8")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source-dir",type=Path,default=ROOT/"Bầy Mo 1.4.4")
    args=parser.parse_args();source=args.source_dir.resolve()
    if not source.is_relative_to(ROOT.resolve())or not(source/"BayMo.exe").is_file():raise ValueError("Expected an existing Bầy Mo folder inside this workspace.")
    config=PortableConfig(source,environ={})
    if not config.path.is_file()or"không hợp lệ"in config.status:raise ValueError("The saved config.json must be valid before packaging.")
    source_config_digest=digest(config.path)
    settings=QSettings("BayMoGift","BayMo");settings.sync()
    profile_configured=settings.value("configured",False,type=bool)
    values=config.initial_preferences()
    if profile_configured:
        values.update(Preferences(settings).values)
    preferences=clean_preferences(values)
    telegram={"enabled":preferences.pop("telegram_enabled"),"chat_id":preferences.pop("telegram_chat_id"),"bot_token":config.telegram_token}
    if telegram["enabled"]and(not telegram["bot_token"]or not telegram["chat_id"]):raise ValueError("The current Telegram connection is incomplete; no package was created.")
    snapshot={"preferences":preferences,"telegram":telegram}
    runtime=ROOT/"build/baymo-dist-v144/BayMo"
    if not(runtime/"BayMo.exe").is_file()or digest(runtime/"BayMo.exe")!=digest(source/"BayMo.exe"):
        raise ValueError("Clean runtime must match the currently installed executable.")
    baseline=json.loads((ROOT/"docs/bay-mo/original-baseline.json").read_text(encoding="utf-8"))
    if any(digest(ROOT/name)!=checksum for name,checksum in baseline.items()):raise ValueError("An original MagIDE/Gam file differs from the baseline.")
    stem="Bầy Mo - Cài đặt hiện tại";archive_stem="BayMo-setting-hien-tai"
    if(ROOT/stem).exists()or(ROOT/(archive_stem+".zip")).exists():
        suffix=datetime.now().strftime("-%Y%m%d-%H%M%S");stem+=suffix;archive_stem+=suffix
    target=ROOT/stem;archive=ROOT/(archive_stem+".zip")
    assert target.resolve().parent==ROOT.resolve()and archive.resolve().parent==ROOT.resolve()
    shutil.copytree(runtime,target)
    personalize_instructions(target)
    atomic_json(target/"config.json",snapshot)
    atomic_json(target/"gift.json",{key:preferences[key]for key in("recipient","sender","gift_message","skin","theme","font")})
    (target/"CAI-DAT-MAC-DINH.txt").write_text(
        "BẦY MO — CÀI ĐẶT HIỆN TẠI\n\n"
        "Giải nén cả thư mục rồi chạy BayMo.exe.\n"
        "Bản này có sẵn cấu hình đã lưu, gồm kết nối Telegram nếu đã bật.\n"
        "Máy nhận mở lần đầu sẽ dùng config.json này làm mặc định.\n"
        "Nếu máy đã từng chạy Mo, thoát bản cũ trước; vào Cài đặt → Đường thư → Nạp lại cấu hình ban đầu để áp dụng.\n"
        "Không kèm lịch sử chat, dữ liệu thông báo, mốc đọc Telegram hay quyền phiên chia sẻ.\n"
        "Màn hình/camera cần được cho phép tại máy; Mo nhớ quyền riêng trên máy nhận, không đưa quyền vào ZIP. Gõ /guide để xem lệnh.\n",
        encoding="utf-8-sig")
    loaded=PortableConfig(target,environ={});expected=clean_preferences({**preferences,"telegram_enabled":telegram["enabled"],"telegram_chat_id":telegram["chat_id"]})
    assert clean_preferences(loaded.initial_preferences())==expected
    assert loaded.telegram_token==config.telegram_token
    files=sorted(path for path in target.rglob("*")if path.is_file())
    private=[path for path in files if path.suffix.lower()in(".ini",".db",".sqlite",".sqlite3",".env")or path.name in("chat.json","sharing-consent.dat")or path.name.startswith("telegram-")]
    assert not private,"Unexpected history/profile file in runtime."
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED,compresslevel=6)as bundle:
        for path in files:bundle.write(path,path.relative_to(ROOT))
    with zipfile.ZipFile(archive)as bundle:
        assert bundle.testzip()is None
        packed=json.loads(bundle.read(stem+"/config.json").decode("utf-8"))
        assert packed==snapshot
    assert digest(config.path)==source_config_digest,"Source settings must remain unchanged."
    report={"folder":str(target),"archive":str(archive),"source_directory":str(source),
            "settings_source":"saved profile + connection file"if profile_configured else"current folder config.json / .env",
            "preferences_count":len(preferences),"telegram_connection_included":bool(telegram["enabled"]and telegram["bot_token"]),
            "defaults_roundtrip":"ok","zip_integrity":"ok","files":len(files),"archive_bytes":archive.stat().st_size,
            "archive_sha256":digest(archive),"source_settings_unchanged":True,"original_files_unchanged":len(baseline)}
    atomic_json(ROOT/"build/baymo-current-settings-release.json",report)
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__=="__main__":main()
