"""Capture real native Gam surfaces; no API keys or cloud requests."""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_m2 import APP, CORE, wait_for
from PySide6.QtTest import QTest
from apps.desktop.main_window import MainWindow
from apps.desktop.agent.settings_ui import GamSettingsDialog
from apps.desktop.theme import apply_theme


root = Path(__file__).resolve().parents[1]
out = root / "docs/screenshots"
out.mkdir(exist_ok=True)
apply_theme(APP, "dark")
window = MainWindow(CORE, test_mode=True)
window.editor.setPlainText('#include <iostream>\nusing namespace std;\n\nint main() {\n\tlong long n;\n\tcin >> n;\n\tcout << n * (n + 1) / 2;\n\treturn 0;\n}\n')
window.resize(1220, 800); window.show()
wait_for(lambda: window.core.ready)
gam = window.gam
gam.show_chat(); QTest.qWait(150)
gam.chat.grab().save(str(out / "gam-chat.png"))
gam.session["entries"]=[dict(role="user",text="Giúp mình kiểm tra công thức tổng từ 1 tới n với số lớn nhé."),
                         dict(role="assistant",ai="Groq · Gam",text="Nếu n lớn, phép nhân trung gian có thể tràn long long. Dùng __int128 rồi chia 2:\n\n```cpp\n__int128 result = (__int128)n * ((__int128)n + 1) / 2;\n```\n\nMình có thể đề xuất bản sửa và chạy các trường hợp biên sau khi bạn duyệt.")]
gam.render();QTest.qWait(250);gam.chat.grab().save(str(out/"gam-chat-messenger.png"))
gam.chat.context_toggle.setChecked(True);QTest.qWait(100);gam.chat.grab().save(str(out/"gam-chat-context.png"));gam.chat.context_toggle.setChecked(False)
apply_theme(APP,"light");QTest.qWait(100);gam.chat.grab().save(str(out/"gam-chat-light.png"));apply_theme(APP,"dark")
for skin in ("pixel", "round", "ink"):
    gam.set_pref("skin", skin); gam.pet.phase = 25; gam.pet.render_frame(); QTest.qWait(30)
    gam.pet.grab().save(str(out / ("gam-" + skin + ".png")))
dialog = GamSettingsDialog(gam); dialog.show(); QTest.qWait(100)
dialog.pages.setCurrentIndex(2); QTest.qWait(50)
dialog.grab().save(str(out / "gam-settings.png"))
dialog.reject(); window.close(); APP.processEvents()
print("Gam native captures saved.")
