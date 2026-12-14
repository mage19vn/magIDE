"""Verify new release features inside the exact bundled application."""
import traceback
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from .contest_library import read_catalog


def start(window,finish):
    report={"core":True}
    timer=QTimer(window);timer.setInterval(30)
    state={"sent":False,"done":False}
    def done(ok,error=None):
        if state["done"]:return
        state["done"]=True;timer.stop()
        if error:report["error"]=error
        window.shell_terminal.shutdown()
        finish(ok,report)
    def loaded(problem,path):
        try:
            assert problem["kind"]=="judge" and problem.get("audience")=="contest"
            assert problem["id"]=="DZERO27" and problem["solutions"]==[]
            assert len(problem["tests"])==135
            assert all("input" not in test and "answer" not in test for test in problem["tests"] if test["visibility"]=="private")
            report["mgj_contest"]={"id":problem["id"],"tests":len(problem["tests"]),"solutions":0}
            if sys.platform == 'win32':
                window.shell_terminal.shell.setCurrentIndex(1)
            window.workspace.set_preset("code")
            window.show_panel("terminal")
            window.terminal_tabs.setCurrentIndex(0)
            timer.start()
        except Exception:done(False,traceback.format_exc())
    def check_terminal():
        try:
            terminal=window.shell_terminal
            if terminal.session is not None and not state["sent"]:
                if sys.platform == 'win32':
                    terminal.send_input('set "marker=RELEASE_"\r')
                    terminal.send_input("echo %marker%TERMINAL_OK\r")
                else:
                    terminal.send_input("printf 'RELEASE_%s\\n' TERMINAL_OK\r")
                state["sent"]=True
            if "RELEASE_TERMINAL_OK" in terminal.view.toPlainText():
                import pyte
                if sys.platform == 'win32':
                    import winpty
                assert Path(pyte.__file__).is_file()
                report["terminal"]={"backend":"ConPTY" if sys.platform == 'win32' else 'POSIX PTY',
                                    "interactive":True,"pyte_source_present":True}
                timer.stop()
                window.shell_terminal.shutdown()
                window.core.problem_loaded.disconnect(loaded)
                from .difficulty_smoke import start as start_difficulty
                def finish_difficulty(ok,data):
                    report.update(data)
                    done(ok)
                start_difficulty(window,finish_difficulty)
            elif state["sent"] and terminal.session is None:
                done(False,terminal.status.text())
        except Exception:done(False,traceback.format_exc())
    try:
        assert window.folder_path is None and window.file_tree.model() is None
        assert window.open_folder_action.shortcut().toString()=="Ctrl+K, Ctrl+O"
        report["empty_folder_default"]=True
        contests,errors=read_catalog()
        assert contests and not errors,errors
        report["bundled_contests"]=len(contests)
        problem=next(problem for contest in contests for problem in contest["problems"] if problem["id"]=="DZERO27")
        assert problem["path"].read_bytes().startswith(b"MGJ2|")
        window.core.problem_loaded.connect(loaded)
        window.core.problem_error.connect(lambda message:done(False,message))
        timer.timeout.connect(check_terminal)
        assert window.open_problem(problem["path"])
    except Exception:done(False,traceback.format_exc())
