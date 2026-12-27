"""Standalone test of the actual MagIDE menu and application lifecycle."""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication
from apps.desktop import exam_entry
from apps.desktop.exam_store import ExamStore
from apps.desktop.exam_net import ExamServer
from apps.desktop.main import default_core_path
from apps.desktop.main_window import MainWindow


def smoke(root):
    app = QApplication([])
    store = ExamStore(root)
    server = ExamServer(store, root)
    try:
        store.authenticate("Q8!test-Teacher-2026")
        code = store.create("Demo", 120, [dict(id="SUM", title="Sum", languages=["python"],
                            statement_md="Add", tests=[])], {"01": "Demo"})["01"]
        port = server.start("127.0.0.1", 0)
        store.control("start")
        window = MainWindow(default_core_path(), test_mode=True)
        app.aboutToQuit.connect(window.shutdown_autosave)
        window.show()
        menu = next(a.menu() for a in window.menuBar().actions() if a.text() == "Thi LAN")
        with patch.object(QDesktopServices, "openUrl", return_value=True) as launch:
            for role in ("giao-vien", "hoc-sinh"):
                label = "giáo viên" if role == "giao-vien" else "học sinh"
                next(a for a in menu.actions() if label in a.text() and "PDF" in a.text()).trigger()
                guide = Path(launch.call_args.args[0].toLocalFile())
                assert guide.name == f"thi-lan-{role}.pdf" and guide.read_bytes().startswith(b"%PDF")
            assert launch.call_count == 2

        def fill():
            dialog = app.activeModalWidget()
            dialog.address.setText(f"127.0.0.1:{port}#{server.pin}")
            dialog.sid.setText("01")
            dialog.code.setText(code)
            dialog.join.click()

        def enter():
            QTimer.singleShot(100, fill)
            next(a for a in menu.actions() if "Học sinh" in a.text()).trigger()
            assert not window.isVisible()
            assert exam_entry.load_session(root / "student")
            poll()

        def poll():
            student = app.exam_window
            if student._exam_status == "finished":
                student._request_exit()
                return
            if student._current_pid == "SUM" and not student._editor.toPlainText().endswith("# done"):
                student._editor.setPlainText("# done")
                store.control("finish")
                student._poll_state()
            QTimer.singleShot(100, poll)

        QTimer.singleShot(0, enter)
        QTimer.singleShot(20000, lambda: app.exit(8))
        with patch.object(exam_entry, "exam_root", return_value=root):
            assert app.exec() == 0
            assert app.exam_window._exit_verified
            assert not exam_entry.load_session(root / "student")
    finally:
        server.stop()
        store.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        smoke(Path(folder))
    print("PASS: MagIDE menu, join, session, finish, exit")
