"""Own contest sessions and temporary MGJ files without changing the judge protocol."""
from .ui_config import ui_text
from pathlib import Path
import tempfile

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QFileDialog

from .contest_package import load_contest
from .contest_ui import ContestBuilderDialog, ContestTask, letter
from .problem_ui import atomic_write


from .window_controls import AppDialog as QDialog


class ContestController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.task = None
        self.contest = None
        self.folder = None
        self.paths = []
        self.source = None
        self.current = -1
        self.pending_index = None
        self.code_tabs = {}
        view = window.contest_reader
        view.problem_requested.connect(self.select_problem)
        view.edit_requested.connect(lambda: self.build(self.contest))
        view.export_requested.connect(self.export_problem)

    @staticmethod
    def sample_path():
        from .contest_library import library_root
        return library_root() / "practice.mgc"

    @staticmethod
    def binary_search_path():
        from .contest_library import library_root
        return library_root() / "mag-bs" / "MAG_BS.mgc"

    def open(self, path=None):
        window = self.window
        if self.task is not None or not window.core.ready or window.core.active_job or window.core.pending_problem:
            return False
        if not path:
            path, _ = QFileDialog.getOpenFileName(window, "Mở bộ đề", "", "Bộ đề MagIDE (*.mgc)")
        if not path:
            return False
        def operation(progress):
            contest = load_contest(path, window.core_path, progress)
            folder = tempfile.TemporaryDirectory(prefix="magide-contest-")
            try:
                paths = []
                for index, problem in enumerate(contest.problems):
                    destination = Path(folder.name) / f"{index:04d}.mgj"
                    destination.write_bytes(problem.package)
                    paths.append(destination)
                return contest, folder, paths
            except Exception:
                folder.cleanup()
                raise
        task = self.task = ContestTask(operation, self)
        task.progress.connect(lambda message: window.statusBar().showMessage(message))
        task.progress.connect(window.contest_reader.loading_message.setText)
        def loaded(result):
            contest, folder, paths = result
            if self.folder:
                self.folder.cleanup()
            self.contest, self.folder, self.paths = contest, folder, paths
            self.source = Path(path)
            self.current = -1
            self.code_tabs = {}
            window.problem = window.problem_path = None
            window.progress_store = window.progress_store_for(path)
            window.progress_key = None
            window.judge_editor = None
            states = {}
            progress_failure = None
            try:
                keys = [entry.info['progress_key'] for entry in contest.problems]
                states = window.progress_store.summaries(keys)
            except (OSError, ValueError) as error:
                progress_failure = str(error)
            window.contest_reader.load(contest, states)
            window.show_panel("statement")
            window.statusBar().showMessage(f"Đã mở {contest.title} · {len(paths)} bài. Chọn bài để bắt đầu.", 6000)
            if progress_failure:
                window.progress_error(progress_failure)
                window.contest_reader.opening_notice.setText(ui_text('Không đọc được tiến độ: ' + progress_failure))
                window.contest_reader.opening_notice.show()
        task.succeeded.connect(loaded)
        task.failed.connect(lambda message: window.statusBar().showMessage("Không mở được bộ đề: " + message, 15000))
        task.failed.connect(window.contest_reader.fail_loading)
        def finished():
            self.task = None
            window.update_run_actions()
            task.deleteLater()
        task.finished.connect(finished)
        window.contest_reader.show_loading()
        window.show_panel("statement")
        window.statusBar().showMessage("Đang giải nén và kiểm tra bộ đề…")
        window.update_run_actions()
        task.start()
        return True

    def build(self, contest=None):
        window = self.window
        if self.task or not window.core.ready or window.core.active_job or window.core.pending_problem:
            return False
        dialog = ContestBuilderDialog(window.core_path, window, contest)
        selected = []
        dialog.saved.connect(lambda path: selected.append(path))
        # Saving never changes the currently open contest. Opening is explicit.
        from PySide6.QtWidgets import QDialogButtonBox
        buttons = dialog.findChild(QDialogButtonBox)
        open_button = buttons.addButton("Mở bộ đề đã lưu", QDialogButtonBox.ButtonRole.AcceptRole)
        open_button.setEnabled(False)
        dialog.saved.connect(lambda _: open_button.setEnabled(True))
        open_button.clicked.connect(dialog.accept)
        if dialog.exec() == QDialog.DialogCode.Accepted and selected:
            return self.open(selected[-1])
        return False

    def select_problem(self, index):
        if not self.contest or not 0 <= index < len(self.paths):
            return False
        if index == self.current and not self.window.core.pending_problem:
            self.code_tabs[index] = self.window.ensure_problem_document(self.window.problem)
            self.window.contest_reader.show_problem(index)
            return True
        return self.window.open_problem(self.paths[index], contest_index=index)

    def problem_loaded(self):
        if self.pending_index is None:
            self.clear()
            self.window.ensure_problem_document(self.window.problem)
            return
        index = self.current = self.pending_index
        self.pending_index = None
        window = self.window
        info = self.contest.problems[index].info
        editor = window.ensure_problem_document(window.problem)
        editor.setProperty("contestTitle", f"{letter(index)} · {info['id']}")
        self.code_tabs[index] = editor
        window.tabs.setCurrentWidget(editor)
        window.update_title()
        window.contest_reader.show_problem(index)
        window.problem_widget.title.setToolTip(ui_text(f"{self.source.name} · {letter(index)} · {info['id']}"))

    def export_problem(self, path=None):
        if self.current < 0 or self.contest is None or self.task or self.window.core.pending_problem or self.window.core.active_job:
            return False
        problem = self.contest.problems[self.current]
        if not path:
            path, _ = QFileDialog.getSaveFileName(self.window, "Xuất riêng bài toán", problem.info["id"] + ".mgj", "Đề MagIDE (*.mgj)")
        if not path:
            return False
        path = Path(path)
        if path.suffix.lower() != ".mgj":
            path = Path(str(path) + ".mgj")
        try:
            atomic_write(path, problem.package)
        except OSError as error:
            self.window.statusBar().showMessage("Không xuất được bài: " + str(error), 10000)
            return False
        try:
            self.window.progress_store_for(self.source).export_to(
                self.window.progress_store_for(path).path, problem.info['progress_key'])
        except (OSError, ValueError) as error:
            self.window.progress_error(error)
            return True
        self.window.statusBar().showMessage("Đã xuất nguyên gói đề: " + path.name, 5000)
        return True

    def clear(self):
        self.contest = None
        self.paths = []
        self.current = -1
        self.code_tabs = {}
        self.window.contest_reader.clear()
        if self.folder:
            self.folder.cleanup()
            self.folder = None

    def shutdown(self):
        if self.task is not None:
            self.task.wait()
        self.clear()
