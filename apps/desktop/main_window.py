from .ui_config import ui_caption, ui_text, ui_value
from pathlib import Path
import codecs
import hashlib
import json
from .package_io import MAX_MGJ, pack, unpack
import tempfile
import uuid
import sys

from PySide6.QtCore import QByteArray, QEvent, QIODevice, QPoint, QSaveFile, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QFontDatabase, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDockWidget, QDoubleSpinBox, QFileDialog, QFileSystemModel, QFrame, QHBoxLayout, QLabel,
    QInputDialog, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy, QTabWidget, QTextBrowser,
    QToolBar, QToolButton, QTreeView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .toolchains import resolve_tools
from .core_client import CoreClient
from .contest_library import ContestLibraryDialog
from .contest_ui import ContestReader
from .contest_controller import ContestController
from .terminal_ui import TerminalWidget, TerminalTabs
from .dialogs import FindDialog, ToolchainDialog, tool_defaults
from .editor import CodeEditor
from .editor_dialogs import CommandDialog, EditorSettingsDialog, TemplateDialog
from .icons import FileIcons, icon
from .preferences import (BUILTIN_TEMPLATES, DEFAULTS, load_preferences, load_templates, save_preferences,
                          save_templates, validated_preferences, load_quick_template, save_quick_template)
from .recovery import RecoveryStore
from .problem_ui import ProblemPanel, SolutionDialog, atomic_write, public_problem, sample_problem_path, write_json
from .problem_editor import ProblemEditor
from .author_model import ProblemDraft
from .theme_tokens import colors, theme_name
from .panel_launchers import PanelLaunchers
from .panel_widgets import PanelHeader, TextPanel
from .document_workspace import DocumentWorkspace
from .submission_progress import ProgressStore, problem_key, sidecar_path, KEY


from .window_controls import AppDialog as QDialog


class MainWindow(QMainWindow):
    def __init__(self, core_path: Path, *, test_mode=False, recovery_dir=None):
        super().__init__()
        self.core_path = core_path
        self.test_mode = test_mode
        self.core = CoreClient(self)
        self.job_editor = None
        self.session_outputs = tempfile.TemporaryDirectory(prefix="magide-results-")
        self.last_output_file = None
        self.debugging = self.debug_paused = False
        self.judging = False
        self.problem = self.problem_path = None
        self.judge_editor = None
        self.judge_source = ""
        self.progress_store = None
        self.progress_key = None
        self.submission_progress = None
        self.author_job = None
        self.online_window = None
        self.tools = tool_defaults()
        self.preferences = dict(DEFAULTS) if test_mode else load_preferences()
        self.custom_templates = [] if test_mode else load_templates()
        self.quick_template_ids = {}
        self._restoring_drafts = True
        self._autosave_running = False
        self._closing = False
        self._autosave_errors = []
        self.recovery_temp = tempfile.TemporaryDirectory(prefix="magide-recovery-test-") if test_mode and recovery_dir is None else None
        recovery_root = recovery_dir or (self.recovery_temp.name if self.recovery_temp else
                                         Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "recovery")
        self.recovery = RecoveryStore(recovery_root)
        self.progress_dir = self.recovery.root / 'progress' if test_mode else None
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(1000)
        self.autosave_timer.timeout.connect(self.run_scheduled_autosave)
        if not test_mode:
            settings = QSettings("Mage", "MagIDE-PySide6")
            for key in self.tools:
                self.tools[key] = settings.value("tools/" + key, self.tools[key])
        self.tools = resolve_tools(self.tools)
        self.panels = {}
        self.panel_buttons = {}
        self.setObjectName("MagIDE")
        self.setWindowIcon(icon("code", ui_value('main_window.color.1')))
        self.resize(ui_value('main_window.MainWindow.__init__.resize.1.0'), ui_value('main_window.MainWindow.__init__.resize.1.1'))
        self.setMinimumSize(ui_value('main_window.MainWindow.__init__.setMinimumSize.1.0'), ui_value('main_window.MainWindow.__init__.setMinimumSize.1.1'))
        self.setDockNestingEnabled(True)
        self.setAnimated(False)
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)

        self.tabs = DocumentWorkspace(self)
        self.tabs.setObjectName("editorTabs")
        self.editor = CodeEditor(self.tabs)
        self.editor.setObjectName("codeEditor")
        self.code_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self.code_font.setPointSize(ui_value('main_window.MainWindow.__init__.setPointSize.1.0'))
        self.editor.apply_preferences(self.preferences)
        self.editor.line_ending = self.preferences["line_ending"]
        self.editor.setPlaceholderText(ui_text(ui_value('main_window.MainWindow.__init__.setPlaceholderText.1.0')))
        self.tabs.addTab(ui_text(self.editor), ui_text(icon("file")), ui_text(ui_value('main_window.MainWindow.__init__.addTab.1.2')))
        workspace = QWidget()
        outer = QVBoxLayout(workspace)
        outer.setContentsMargins(ui_value('main_window.MainWindow.__init__.setContentsMargins.1.0'), ui_value('main_window.MainWindow.__init__.setContentsMargins.1.1'), ui_value('main_window.MainWindow.__init__.setContentsMargins.1.2'), ui_value('main_window.MainWindow.__init__.setContentsMargins.1.3'))
        surface = QFrame()
        surface.setObjectName("editorSurface")
        inner = QVBoxLayout(surface)
        inner.setContentsMargins(ui_value('main_window.MainWindow.__init__.setContentsMargins.2.0'), ui_value('main_window.MainWindow.__init__.setContentsMargins.2.1'), ui_value('main_window.MainWindow.__init__.setContentsMargins.2.2'), ui_value('main_window.MainWindow.__init__.setContentsMargins.2.3'))
        inner.addWidget(self.tabs)
        outer.addWidget(surface)
        self.setCentralWidget(workspace)
        self.editor.document().modificationChanged.connect(self.update_title)
        self.editor.textChanged.connect(self.update_title)
        self.editor.document().contentsChange.connect(self.schedule_autosave)
        self.editor.cursorPositionChanged.connect(self.update_editor_status)
        self.editor.appearance_changed.connect(self.update_editor_status)
        self.tabs.currentChanged.connect(self.select_document)
        self.tabs.tabCloseRequested.connect(self.close_tab)

        file_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.1.0')))
        self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.1.1'), self.new_document, QKeySequence.StandardKey.New)
        self.new_problem_action = self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.2.1'), self.new_problem_editor, ui_value('main_window.MainWindow.__init__.action.2.3'))
        open_action = self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.3.1'), self.open_document, QKeySequence.StandardKey.Open)
        self.open_folder_action = self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.4.1'), self.choose_folder, ui_value('main_window.MainWindow.__init__.action.4.3'))
        self.open_folder_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        save_action = self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.5.1'), self.save_document, QKeySequence.StandardKey.Save)
        self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.6.1'), self.save_as, ui_value('main_window.MainWindow.__init__.action.6.3'))
        self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.7.1'), lambda: self.close_tab(self.tabs.currentIndex()), ui_value('main_window.MainWindow.__init__.action.7.3'))
        self.autosave_action = self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.8.1'), self.toggle_autosave)
        self.autosave_action.setCheckable(True)
        self.autosave_action.setChecked(self.preferences["auto_save"])
        file_menu.addSeparator()
        self.template_action = self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.9.1'), self.show_templates, ui_value('main_window.MainWindow.__init__.action.9.3'))
        self.insert_template_action = self.action(file_menu, 'Chèn code mẫu', self.insert_template, 'Ctrl+J')
        self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.10.1'), lambda: self.show_templates(from_editor=True))
        file_menu.addSeparator()
        self.action(file_menu, ui_value('main_window.MainWindow.__init__.action.11.1'), self.close, QKeySequence.StandardKey.Quit)
        edit_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.2.0')))
        for title, shortcut, callback in (
            ("Hoàn tác", QKeySequence.StandardKey.Undo, lambda: self.text_editor.undo()),
            ("Làm lại", QKeySequence.StandardKey.Redo, lambda: self.text_editor.redo()),
            ("Cắt", QKeySequence.StandardKey.Cut, lambda: self.text_editor.cut()),
            ("Sao chép", QKeySequence.StandardKey.Copy, lambda: self.text_editor.copy()),
            ("Dán", QKeySequence.StandardKey.Paste, lambda: self.text_editor.paste()),
        ):
            self.action(edit_menu, title, callback, shortcut)
        edit_menu.addSeparator()
        self.code_edit_actions = []
        find_action = self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.12.1'), self.find_text, ui_value('main_window.MainWindow.__init__.action.12.3'))
        find_action.setShortcuts([QKeySequence("Ctrl+F"), QKeySequence("Ctrl+H")])
        self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.13.1'), lambda: self.find_next(), ui_value('main_window.MainWindow.__init__.action.13.3'))
        self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.14.1'), lambda: self.find_next(True), ui_value('main_window.MainWindow.__init__.action.14.3'))
        self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.15.1'), self.go_to_line, ui_value('main_window.MainWindow.__init__.action.15.3'))
        edit_menu.addSeparator()
        for title, shortcut, callback in (
            ("Bật / tắt chú thích dòng", "Ctrl+/", lambda: self.editor.toggle_comment()),
            ("Di chuyển dòng lên", "Alt+Up", lambda: self.editor.transform_lines("move", -1)),
            ("Di chuyển dòng xuống", "Alt+Down", lambda: self.editor.transform_lines("move", 1)),
            ("Nhân bản dòng lên", "Alt+Shift+Up", lambda: self.editor.transform_lines("duplicate", -1)),
            ("Nhân bản dòng xuống", "Alt+Shift+Down", lambda: self.editor.transform_lines("duplicate", 1)),
            ("Xóa dòng", "Ctrl+Shift+K", lambda: self.editor.transform_lines("delete")),
            ("Chèn dòng phía dưới", "Shift+Return", lambda: self.editor.insert_newline("below")),
            ("Chèn dòng phía trên", "Ctrl+Shift+Return", lambda: self.editor.insert_newline("above")),
            ("Thụt lề", "Ctrl+]", lambda: self.editor.indent_selection(False)),
            ("Giảm thụt lề", "Ctrl+[", lambda: self.editor.indent_selection(True)),
        ):
            self.code_edit_actions.append(self.action(edit_menu, title, callback, shortcut))
        eol_menu = edit_menu.addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.3.0')))
        self.eol_actions = QActionGroup(self)
        for ending in ("LF", "CRLF"):
            action = self.action(eol_menu, ending, lambda value=ending: self.set_line_ending(value))
            action.setCheckable(True)
            self.eol_actions.addAction(ui_text(action))
        edit_menu.addSeparator()
        self.settings_action = self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.16.1'), self.configure_editor, ui_value('main_window.MainWindow.__init__.action.16.3'))
        self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.17.1'), lambda: self.zoom_text_editor(1), ui_value('main_window.MainWindow.__init__.action.17.3'))
        self.action(edit_menu, ui_value('main_window.MainWindow.__init__.action.18.1'), lambda: self.zoom_text_editor(-1), ui_value('main_window.MainWindow.__init__.action.18.3'))
        run_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.4.0')))
        self.run_action = self.action(run_menu, ui_value('main_window.MainWindow.__init__.action.19.1'), self.run_code, ui_value('main_window.MainWindow.__init__.action.19.3'))
        self.stop_action = self.action(run_menu, ui_value('main_window.MainWindow.__init__.action.20.1'), self.core.cancel, ui_value('main_window.MainWindow.__init__.action.20.3'))
        self.debug_action = self.action(run_menu, ui_value('main_window.MainWindow.__init__.action.21.1'), self.debug_code, ui_value('main_window.MainWindow.__init__.action.21.3'))
        self.step_actions = []
        for title, action, shortcut in [("Step Over", "next", "F10"), ("Step Into", "step", "F11"), ("Step Out", "out", "Shift+F11")]:
            self.step_actions.append(self.action(run_menu, title, lambda a=action: self.debug_control(a), shortcut))
        self.breakpoint_action = self.action(run_menu, ui_value('main_window.MainWindow.__init__.action.22.1'), lambda: self.editor.toggle_breakpoint(), ui_value('main_window.MainWindow.__init__.action.22.3'))
        run_menu.addSeparator()
        self.action(run_menu, ui_value('main_window.MainWindow.__init__.action.23.1'), self.configure_tools)
        self.action(run_menu, ui_value('main_window.MainWindow.__init__.action.24.1'), self.configure_run_limit)
        problem_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.5.0')))
        problem_menu.addAction(ui_text(self.new_problem_action))
        self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.25.1'), self.open_problem_editor)
        problem_menu.addSeparator()
        self.open_problem_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.26.1'), self.open_problem, ui_value('main_window.MainWindow.__init__.action.26.3'))
        self.library_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.27.1'), self.open_contest_library)
        self.new_contest_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.28.1'), lambda: self.contests.build())
        self.open_contest_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.29.1'), lambda: self.contests.open(), ui_value('main_window.MainWindow.__init__.action.29.3'))
        self.sample_problem_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.30.1'), lambda: self.open_problem(sample_problem_path()))
        self.online_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.31.1'), self.open_online)
        self.online_action.setIcon(icon('globe'))
        self.submit_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.32.1'), self.submit_code, ui_value('main_window.MainWindow.__init__.action.32.3'))
        self.submit_action.setIcon(icon("play", ui_value('main_window.color.2')))
        problem_menu.addSeparator()
        self.solution_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.33.1'), self.show_solution)
        self.copy_problem_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.34.1'), self.save_problem_copy)
        self.export_problem_action = self.action(problem_menu, ui_value('main_window.MainWindow.__init__.action.35.1'), lambda: self.save_problem_copy(export_public=True))
        from .exam_entry import join_exam, open_teacher, open_guide
        exam_menu = self.menuBar().addMenu("Thi LAN")
        self.action(exam_menu, "Học sinh · Vào phòng thi…", lambda: join_exam(self))
        self.action(exam_menu, "Giáo viên · Tổ chức và chấm thi…", lambda: open_teacher(self))
        exam_menu.addSeparator()
        self.action(exam_menu, "Hướng dẫn giáo viên (PDF)", lambda: open_guide(self, "giao-vien"))
        self.action(exam_menu, "Hướng dẫn học sinh (PDF)", lambda: open_guide(self, "hoc-sinh"))
        contest_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.6.0')))
        contest_menu.addAction(ui_text(self.new_contest_action))
        contest_menu.addAction(ui_text(self.open_contest_action))
        self.action(contest_menu, ui_value('main_window.MainWindow.__init__.action.36.1'), lambda: self.contests.open(self.contests.sample_path()))
        self.mag_bs_action = self.action(contest_menu, ui_value('main_window.MainWindow.__init__.action.37.1'), lambda: self.contests.open(self.contests.binary_search_path()))
        contest_menu.addSeparator()
        self.contest_overview_action = self.action(contest_menu, ui_value('main_window.MainWindow.__init__.action.38.1'), self.show_contest_overview)
        view_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.7.0')))
        self.wrap_action = self.action(view_menu, ui_value('main_window.MainWindow.__init__.action.39.1'), self.toggle_word_wrap, ui_value('main_window.MainWindow.__init__.action.39.3'))
        self.wrap_action.setCheckable(True)
        self.wrap_action.setChecked(self.preferences["word_wrap"])
        core_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.8.0')))
        self.action(core_menu, ui_value('main_window.MainWindow.__init__.action.40.1'), lambda: self.core.start(self.core_path))
        self.ping_action = self.action(core_menu, ui_value('main_window.MainWindow.__init__.action.41.1'), self.core.ping)
        self.ping_action.setEnabled(False)
        help_menu = self.menuBar().addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.9.0')))
        self.action(help_menu, ui_value('main_window.MainWindow.__init__.action.42.1'), self.show_commands, ui_value('main_window.MainWindow.__init__.action.42.3'))
        self.action(help_menu, ui_value('main_window.MainWindow.__init__.action.43.1'), self.show_commands, ui_value('main_window.MainWindow.__init__.action.43.3'))
        help_menu.addSeparator()
        self.update_action = self.action(help_menu, ui_value('main_window.MainWindow.__init__.action.44.1'), lambda: self.updates.show())
        self.auto_update_action = self.action(help_menu, ui_value('main_window.MainWindow.__init__.action.45.1'), self.toggle_update_checks)
        self.auto_update_action.setCheckable(True)
        self.auto_update_action.setChecked(True if test_mode else QSettings("Mage", "MagIDE-PySide6").value("updates/check_automatically", True, type=bool))
        help_menu.addSeparator()
        self.action(help_menu, ui_value('main_window.MainWindow.__init__.action.46.1'), self.show_about)
        for action, name in [(open_action, "folder"), (save_action, "save"), (self.run_action, "play"),
                             (self.stop_action, "stop"), (self.debug_action, "debug"),
                             (self.template_action, "template"), (self.settings_action, "settings")]:
            action.setIcon(icon(name, ui_value('main_window.color.4') if action is self.run_action else ui_value('main_window.color.5')))

        toolbar = self.addToolBar("Công cụ")
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.setIconSize(QSize(ui_value('main_window.MainWindow.__init__.QSize.1.0'), ui_value('main_window.MainWindow.__init__.QSize.1.1')))
        self.main_toolbar = toolbar
        toolbar.addAction(ui_text(open_action))
        toolbar.addAction(ui_text(save_action))
        toolbar.addSeparator()
        self.code_tools = QWidget()
        code_row = QHBoxLayout(self.code_tools)
        code_row.setContentsMargins(ui_value('main_window.MainWindow.__init__.setContentsMargins.3.0'), ui_value('main_window.MainWindow.__init__.setContentsMargins.3.1'), ui_value('main_window.MainWindow.__init__.setContentsMargins.3.2'), ui_value('main_window.MainWindow.__init__.setContentsMargins.3.3'))
        code_row.setSpacing(ui_value('main_window.MainWindow.__init__.setSpacing.1.0'))
        self.language = QComboBox()
        self.language.addItem("C++17", "cpp")
        self.language.addItem("Python", "python")
        self.language.setAccessibleName(ui_text(ui_value('main_window.MainWindow.__init__.setAccessibleName.1.0')))
        self.language.currentIndexChanged.connect(self.language_changed)
        code_row.addWidget(self.language)
        for action in (self.run_action, self.stop_action, self.debug_action):
            button = QToolButton()
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            if action is self.run_action:
                button.setObjectName("runButton")
            code_row.addWidget(button)
        self.code_tools_action = toolbar.addWidget(self.code_tools)
        self.stop_only_button = QToolButton()
        self.stop_only_button.setDefaultAction(self.stop_action)
        self.stop_only_action = toolbar.addWidget(self.stop_only_button)
        self.wall_time = QDoubleSpinBox()
        self.wall_time.setRange(0.1, 60)
        self.wall_time.setValue(3)
        self.wall_time.setSuffix(" s")
        self.wall_time.setToolTip(ui_text(ui_value('main_window.MainWindow.__init__.setToolTip.1.0')))
        self.wall_time.setAccessibleName(ui_text(ui_value('main_window.MainWindow.__init__.setAccessibleName.2.0')))
        self.wall_time.hide()
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        # Toolbar button toggles (works in every layout); the Problem menu item only opens.
        self.online_toggle_action = QAction(ui_text(icon('globe', '#99e9dc')), ui_text(ui_value('main_window.MainWindow.__init__.QAction.1.1')), ui_text(self))
        self.online_toggle_action.setCheckable(True)
        self.online_toggle_action.setToolTip(ui_text(ui_value('main_window.MainWindow.__init__.setToolTip.2.0')))
        self.online_toggle_action.triggered.connect(self.toggle_online)
        toolbar.addAction(ui_text(self.online_toggle_action))
        toolbar.widgetForAction(self.online_toggle_action).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.addAction(ui_text(self.settings_action))
        toolbar.widgetForAction(self.settings_action).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        # Child overlay: launchers never reserve space in the editor layout.
        self.panel_bar = PanelLaunchers(self.tabs)
        self.panel_layout = self.panel_bar.icons_layout
        self.panel_bar.expanded_changed.connect(self.launcher_group_changed)
        self.tabs.installEventFilter(self)
        self.create_file_tree(view_menu)

        self.input_box = QPlainTextEdit()
        self.input_box.setFont(self.code_font)
        self.input_box.setPlaceholderText(ui_text(ui_value('main_window.MainWindow.__init__.setPlaceholderText.2.0')))
        self.input_surface = TextPanel(self.input_box, editable=True)
        self.add_panel("input", "Input", self.input_surface)
        self.output = QPlainTextEdit()
        self.output.setFont(self.code_font)
        self.output.setReadOnly(True)
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.output.setMaximumBlockCount(3000)
        self.output.setPlaceholderText(ui_text(ui_value('main_window.MainWindow.__init__.setPlaceholderText.3.0')))
        output_host = QWidget()
        output_layout = QVBoxLayout(output_host)
        output_layout.setContentsMargins(ui_value('main_window.MainWindow.__init__.setContentsMargins.4.0'), ui_value('main_window.MainWindow.__init__.setContentsMargins.4.1'), ui_value('main_window.MainWindow.__init__.setContentsMargins.4.2'), ui_value('main_window.MainWindow.__init__.setContentsMargins.4.3'))
        output_layout.setSpacing(ui_value('main_window.MainWindow.__init__.setSpacing.2.0'))
        self.result_label = QLabel(ui_text(ui_value('main_window.MainWindow.__init__.QLabel.1.0')))
        self.result_label.setWordWrap(True)
        result_bar = QWidget()
        result_bar.setObjectName('popupResultBar')
        result_row = QHBoxLayout(result_bar)
        result_row.setContentsMargins(ui_value('main_window.MainWindow.__init__.setContentsMargins.5.0'), ui_value('main_window.MainWindow.__init__.setContentsMargins.5.1'), ui_value('main_window.MainWindow.__init__.setContentsMargins.5.2'), ui_value('main_window.MainWindow.__init__.setContentsMargins.5.3'))
        result_row.setSpacing(ui_value('main_window.MainWindow.__init__.setSpacing.3.0'))
        result_row.addWidget(self.result_label, 1)
        self.save_output_button = QPushButton(ui_text(ui_value('main_window.MainWindow.__init__.QPushButton.1.0')))
        self.save_output_button.setEnabled(False)
        self.save_output_button.clicked.connect(lambda: self.save_output())
        result_row.addWidget(self.save_output_button)
        result_bar.setFont(QApplication.font())
        for chrome in [result_bar, *result_bar.findChildren(QWidget)]:
            chrome.setProperty('popupChrome', True)
        self.output_surface = TextPanel(self.output)
        output_layout.addWidget(self.output_surface, 1)
        output_layout.addWidget(result_bar)
        self.add_panel("output", "Output", output_host)
        self.problem_widget = ProblemPanel()
        self.problem_widget.open_requested.connect(self.open_problem)
        self.problem_widget.library_requested.connect(self.open_contest_library)
        self.problem_widget.sample_requested.connect(lambda: self.open_problem(sample_problem_path()))
        self.problem_widget.submit_requested.connect(self.submit_code)
        self.problem_widget.online_requested.connect(self.open_online)
        self.problem_widget.solution_requested.connect(self.show_solution)
        self.problem_widget.sample_input_requested.connect(self.use_sample_input)
        self.contest_reader = ContestReader(self.problem_widget)
        self.contest_reader.open_requested.connect(self.open_contest_library)
        self.contests = ContestController(self)
        self.add_panel("statement", "Đề bài", self.contest_reader)
        self.panels["statement"].resize(ui_value('main_window.MainWindow.__init__.resize.2.0'), ui_value('main_window.MainWindow.__init__.resize.2.1'))
        self.online_chip=QToolButton(self.panel_bar);self.online_chip.setObjectName('panelBubble');self.online_chip.setIcon(icon('globe',ui_value('main_window.color.3')));self.online_chip.setIconSize(QSize(ui_value('main_window.MainWindow.__init__.QSize.2.0'),ui_value('main_window.MainWindow.__init__.QSize.2.1')));self.online_chip.setFixedSize(ui_value('main_window.MainWindow.__init__.setFixedSize.1.0'),ui_value('main_window.MainWindow.__init__.setFixedSize.1.1'));self.online_chip.setCheckable(True);self.online_chip.setAccessibleName(ui_text(ui_value('main_window.MainWindow.__init__.setAccessibleName.3.0')));self.online_chip.setToolTip(ui_text(ui_value('main_window.MainWindow.__init__.setToolTip.3.0')));self.online_chip.clicked.connect(self.toggle_online);self.panel_layout.addWidget(self.online_chip)
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setFont(self.code_font)
        self.terminal.setMaximumBlockCount(1000)
        self.terminal.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.shell_terminal = TerminalWidget(lambda: self.folder_path or Path.home(), lambda: self.tools)
        self.terminal_tabs = TerminalTabs(self.shell_terminal, self.terminal)
        self.add_panel("terminal", "Terminal", self.terminal_tabs)
        self.create_debug_panel()
        for panel in self.panels.values():
            view_menu.addAction(ui_text(panel.toggleViewAction()))
        view_menu.addSeparator()
        self.action(view_menu, ui_value('main_window.MainWindow.__init__.action.47.1'), self.reset_layout)
        self.resizeDocks([self.files_dock], [245], Qt.Orientation.Horizontal)
        from .workspace_layout import WorkspaceLayout
        self.workspace = WorkspaceLayout(self, view_menu)
        self.problem_widget.results_requested.connect(lambda: self.show_panel("results"))
        self.default_state = self.saveState(3)
        theme_menu = view_menu.addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.10.0')))
        self.theme_actions = QActionGroup(self)
        for key, title in [("dark", "Tối"), ("light", "Sáng")]:
            action = self.action(theme_menu, title, lambda name=key: self.set_theme(name))
            action.setCheckable(True)
            action.setChecked(theme_name() == key)
            action.setData(key)
            self.theme_actions.addAction(ui_text(action))
        theme_menu.addSeparator()
        self.action(theme_menu, ui_value('config.menu.open'), self.open_ui_config)
        self.action(theme_menu, ui_value('config.menu.reload'), self.reload_ui_config)
        self.position_panel_icons()
        self.core_status = QLabel(ui_text(ui_value('main_window.MainWindow.__init__.QLabel.2.0')))
        self.statusBar().setFixedHeight(ui_value('main_window.MainWindow.__init__.setFixedHeight.1.0'))
        self.statusBar().addWidget(self.core_status, 1)
        self.autosave_status = QLabel(ui_text("Tự lưu: bật" if self.preferences["auto_save"] else "Tự lưu: tắt"))
        self.statusBar().addPermanentWidget(self.autosave_status)
        self.editor_status = QLabel()
        self.statusBar().addPermanentWidget(self.editor_status)
        self.statusBar().addPermanentWidget(QLabel(ui_text(ui_value('main_window.MainWindow.__init__.QLabel.5.0'))))
        self.update_editor_status()
        self.core.log_message.connect(self.terminal.appendPlainText)
        self.core.status_changed.connect(self.core_status_changed)
        self.core.busy_changed.connect(self.update_run_actions)
        self.core.job_event.connect(self.handle_job_event)
        self.core.problem_loaded.connect(self.problem_loaded)
        self.core.problem_error.connect(self.problem_load_error)
        self.pending_output = {"stdout": [], "stderr": []}
        self.preview_bytes = 0
        self.output_timer = QTimer(self)
        self.output_timer.setInterval(40)
        self.output_timer.timeout.connect(self.flush_output)
        self.output_timer.start()
        self.update_run_actions()
        self.update_title()
        if not test_mode:
            self.restore_layout()
        self.restore_drafts()
        self._restoring_drafts = False
        self.schedule_autosave()
        from .agent.controller import GamController
        gam_settings = QSettings(str(Path(self.recovery_temp.name if self.recovery_temp else recovery_root) / "gam-test.ini"), QSettings.Format.IniFormat) if test_mode else None
        self.gam = GamController(self, settings=gam_settings, memory=test_mode)
        gam_menu = view_menu.addMenu(ui_text(ui_value('main_window.MainWindow.__init__.addMenu.11.0')))
        self.gam_chat_action = self.action(gam_menu, ui_value('main_window.MainWindow.__init__.action.48.1'), self.gam.show_chat, ui_value('main_window.MainWindow.__init__.action.48.3'))
        self.action(gam_menu, ui_value('main_window.MainWindow.__init__.action.49.1'), self.gam.show)
        self.action(gam_menu, ui_value('main_window.MainWindow.__init__.action.50.1'), lambda: self.gam.set_pref("visible", False))
        self.action(gam_menu, ui_value('main_window.MainWindow.__init__.action.51.1'), self.gam.reset_position)
        self.gam_stationary_action=self.action(gam_menu,ui_value('main_window.MainWindow.__init__.action.52.1'),lambda checked=False:self.gam.set_pref("wander",not checked))
        self.gam_stationary_action.setCheckable(True);self.gam_stationary_action.setChecked(not self.gam.pref("wander",True))
        self.gam.stationary_changed.connect(self.gam_stationary_action.setChecked)
        self.action(gam_menu, ui_value('main_window.MainWindow.__init__.action.53.1'), self.gam.configure)
        from .updates import UpdateController
        self.updates = UpdateController(self, settings=gam_settings)
        QTimer.singleShot(0, self, lambda: self.core.start(self.core_path))

    def toggle_update_checks(self):
        self.updates.settings.setValue("updates/check_automatically", self.auto_update_action.isChecked())

    def schedule_autosave(self, *changes):
        if changes and len(changes) == 3 and not changes[1] and not changes[2]:
            return
        if not self._restoring_drafts and not self._autosave_running and not self._closing and self.preferences["auto_save"]:
            self.autosave_timer.start()

    def run_scheduled_autosave(self):
        modal = QApplication.activeModalWidget()
        if modal is not None and not getattr(modal, "allows_autosave", False):
            self.autosave_timer.start()
            return
        self.autosave_now()

    def draft_records(self, excluded=()):
        records = []
        for index in range(self.tabs.count()):
            editor = self.tabs.widget(index)
            if editor in excluded:
                continue
            path = editor.property("filePath") or ""
            if path and not editor.document().isModified():
                continue
            source = editor.toPlainText()
            if editor.document().isModified() or (not path and source):
                record = dict(source=source, path=path, disk_hash=editor.property("diskHash") or "",
                                    language=editor.language, line_ending=editor.line_ending,
                                    cursor=editor.textCursor().position())
                if isinstance(editor, ProblemEditor):
                    record["kind"] = "problem"
                key = editor.property('problemKey')
                if isinstance(key, str) and KEY.fullmatch(key):
                    record['problem_key'] = key
                    record['problem_title'] = editor.property('contestTitle') or ''
                records.append(record)
        return records

    def checkpoint_recovery(self, excluded=()):
        try:
            self.recovery.write(self.draft_records(excluded))
            return True
        except (OSError, ValueError) as error:
            self._autosave_errors.append(f"Không lưu được bản nháp: {error}")
            return False

    def restore_drafts(self):
        records = self.recovery.recover()
        for record in records:
            if record.get("kind") == "problem":
                try:
                    if self.tabs.count() == 1 and isinstance(self.editor, CodeEditor) and not self.file_path and not self.editor.toPlainText():
                        empty = self.editor
                        self.tabs.removeTab(0)
                        empty.deleteLater()
                    editor = self.new_problem_editor(ProblemDraft.from_json(record["source"]))
                    editor.setProperty("filePath", record["path"])
                    editor.setProperty("diskHash", record["disk_hash"])
                    editor.document().setModified(True)
                    cursor = editor.textCursor()
                    cursor.setPosition(max(0, min(record.get("cursor", 0), editor.statement_editor.document().characterCount() - 1)))
                    editor.setTextCursor(cursor)
                    continue
                except (ValueError, KeyError, TypeError):
                    self.new_document()
                    self.editor.setPlainText(record["source"])
                    self.editor.document().setModified(True)
                    continue
            if self.file_path or self.editor.toPlainText():
                self.new_document()
            editor = self.editor
            editor.setProperty('problemKey', '')
            editor.setProperty('contestTitle', '')
            key = record.get('problem_key')
            if isinstance(key, str) and KEY.fullmatch(key):
                editor.setProperty('problemKey', key)
                editor.setProperty('contestTitle', record.get('problem_title', ''))
            editor.setProperty("filePath", record["path"])
            editor.setProperty("diskHash", record["disk_hash"])
            editor.set_language(record["language"])
            editor.line_ending = record["line_ending"]
            editor.setPlainText(record["source"])
            editor.document().setModified(True)
            cursor = editor.textCursor()
            cursor.setPosition(max(0, min(record.get("cursor", 0), editor.document().characterCount() - 1)))
            editor.setTextCursor(cursor)
        if records:
            self.select_document(self.tabs.currentIndex())
            self.statusBar().showMessage(f"Đã khôi phục {len(records)} bản nháp.", 7000)
        if self.recovery.errors:
            self.autosave_status.setText(ui_caption(self.autosave_status, ui_value('main_window.MainWindow.restore_drafts.setText.1.0')))
            self.autosave_status.setToolTip(ui_text("\n".join(self.recovery.errors)))

    def autosave_now(self):
        if not self.preferences["auto_save"] or self._autosave_running or self._closing:
            return False
        self.autosave_timer.stop()
        self._autosave_running = True
        self._autosave_errors = []
        saved = 0
        try:
            for index in range(self.tabs.count()):
                editor = self.tabs.widget(index)
                if editor.property("filePath") and editor.document().isModified() and not editor.isReadOnly():
                    saved += bool(self.save_document(editor=editor, automatic=True))
            protected = self.checkpoint_recovery()
            if self._autosave_errors:
                self.autosave_status.setText(ui_caption(self.autosave_status, ui_value('main_window.MainWindow.autosave_now.setText.1.0')))
                self.autosave_status.setToolTip(ui_text("\n".join(self._autosave_errors) + "\nBản code đang sửa vẫn được giữ trong editor."))
            elif self.draft_records():
                self.autosave_status.setText(ui_caption(self.autosave_status, ui_value('main_window.MainWindow.autosave_now.setText.2.0')))
                self.autosave_status.setToolTip(ui_text("Bản nháp sẽ được khôi phục khi mở lại ứng dụng.\n" + str(self.recovery.root)))
            elif saved:
                self.autosave_status.setText(ui_caption(self.autosave_status, ui_value('main_window.MainWindow.autosave_now.setText.3.0')))
                self.autosave_status.setToolTip(ui_text(ui_value('main_window.MainWindow.autosave_now.setToolTip.3.0')))
            return protected
        finally:
            self._autosave_running = False

    def toggle_autosave(self):
        self.set_editor_preferences(dict(self.preferences, auto_save=not self.preferences["auto_save"]))

    def shutdown_autosave(self):
        """Also flush and release locks when QApplication exits directly."""
        if hasattr(self, "updates"):
            self.updates.client.cancel()
            self.updates.schedule.stop()
        if hasattr(self, "gam"):
            self.gam.shutdown()
        if not self._closing:
            self.autosave_now()
            self._closing = True
        self.autosave_timer.stop()
        if self.online_window:self.online_window.shutdown()
        self.shell_terminal.shutdown()
        self.core.close()
        self.recovery.close()
        self.session_outputs.cleanup()
        self.contests.shutdown()
        if self.recovery_temp:
            self.recovery_temp.cleanup()

    def action(self, menu, title, callback, shortcut=None):
        action = QAction(ui_text(title), ui_text(self))
        if sys.platform == 'darwin':
            roles = {self.show_about: QAction.MenuRole.AboutRole,
                     self.configure_editor: QAction.MenuRole.PreferencesRole,
                     self.close: QAction.MenuRole.QuitRole}
            action.setMenuRole(roles.get(callback, QAction.MenuRole.NoRole))
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(lambda _checked=False: callback())
        menu.addAction(ui_text(action))
        return action

    def show_about(self):
        from .branding import AboutDialog
        AboutDialog(self).exec()

    def createPopupMenu(self):
        if not hasattr(self, "workspace"):
            return super().createPopupMenu()
        menu = QMenu(ui_text(self))
        menu.addAction(ui_text(self.files_dock.toggleViewAction()))
        for action in self.workspace.view_actions.values():
            if action.isVisible():
                menu.addAction(ui_text(action))
        menu.addSeparator()
        menu.addAction(ui_text(self.settings_action))
        return menu

    def set_theme(self, name):
        from .theme import apply_theme
        if not self.test_mode:
            from .ui_config import ui_config
            config = ui_config()
            if config.path is not None:
                try:
                    config.write_patch({'appearance': {'theme': name if name in ('dark', 'light') else 'dark'}})
                except (OSError, ValueError) as error:
                    self.statusBar().showMessage(str(error), 15000)
        apply_theme(QApplication.instance(), name)
        for action in self.theme_actions.actions():
            action.setChecked(action.data() == theme_name())
        if not self.test_mode:
            QSettings("Mage", "MagIDE-PySide6").setValue("appearance/theme", theme_name())

    def open_ui_config(self):
        from .ui_config import initialize_ui, ui_config
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        config = ui_config()
        if config.path is None:
            config = initialize_ui(QApplication.instance())
        if config.path and config.path.is_file():
            config.ensure_ai_guide()
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.path)))
        if config.errors:
            self.statusBar().showMessage('; '.join(config.errors), 15000)

    def reload_ui_config(self):
        from .ui_config import apply_ui, ui_config
        from .theme import apply_theme
        config = ui_config()
        if config.path is None:
            self.open_ui_config()
            return False
        if not config.load(config.path):
            self.statusBar().showMessage('; '.join(config.errors), 15000)
            return False
        config.ensure_ai_guide()
        apply_ui(QApplication.instance())
        apply_theme(QApplication.instance(), config.data['appearance']['theme'] or theme_name())
        QApplication.instance()._ui_config_rules.apply_all()
        for action in self.theme_actions.actions():
            action.setChecked(action.data() == theme_name())
        self.apply_ui_workspace()
        self.statusBar().showMessage('; '.join(config.errors) or ui_value('config.reloaded'), 15000)
        return True

    def apply_ui_workspace(self):
        from .ui_config import ui_config
        workspace = ui_config().data['workspace']
        if workspace['mode'] == 'floating':
            self.workspace.set_preset('legacy')
        elif workspace['mode'] == 'docked':
            self.workspace.set_preset(workspace['preset'] or 'code')

    def configure_run_limit(self):
        value, accepted = QInputDialog.getDouble(self, "Giới hạn chạy thử", "Thời gian tối đa (giây)", self.wall_time.value(), .1, 60, 1)
        if accepted:
            self.wall_time.setValue(value)

    def toggle_online(self, *_):
        window = self.online_window
        if window and window.isVisible() and not window.isMinimized():
            window.hide()
        else:
            if window and window.isMinimized():
                window.showNormal()
            self.open_online()
        self.sync_online_buttons()

    def sync_online_buttons(self, *_):
        shown = bool(self.online_window and self.online_window.isVisible())
        for button in (self.online_chip, self.online_toggle_action):
            button.setChecked(shown)

    def open_online(self):
        if self.online_window is None:
            from .online.window import OnlineWindow
            settings=QSettings(str(self.recovery.root/'online-test.ini'),QSettings.Format.IniFormat)if self.test_mode else None
            root=self.recovery.root/'online-test-session'if self.test_mode else None
            self.online_window=OnlineWindow(self,settings=settings,session_root=root)
            self.online_window.visibility_changed.connect(self.sync_online_buttons)
        self.online_window.open_for_editor(self.editor if isinstance(self.editor,CodeEditor)else None)
        self.position_panel_icons()

    @property
    def file_path(self):
        value = self.editor.property("filePath")
        return Path(value) if value else None

    @file_path.setter
    def file_path(self, value):
        self.editor.setProperty("filePath", str(value) if value else "")

    @property
    def data_document(self):
        return bool(self.file_path and self.file_path.suffix.lower() in ('.inp', '.out'))

    @property
    def text_editor(self):
        return self.editor.statement_editor if isinstance(self.editor, ProblemEditor) else self.editor

    def zoom_text_editor(self, delta):
        self.text_editor.zoomIn(delta)
        if isinstance(self.text_editor, CodeEditor):
            self.text_editor.update_margin()

    def select_document(self, index):
        if index < 0:
            return
        self.editor = self.tabs.widget(index)
        # Recovery activates each tab in turn. Keep the restored dock layout
        # intact until the user switches documents.
        if not self._restoring_drafts and hasattr(self, "workspace") and not self.workspace.legacy and not self.workspace.modern:
            if isinstance(self.editor, ProblemEditor) and self.workspace.preset != "author":
                self.workspace.previous_code_preset = self.workspace.preset
                self.workspace.set_preset("author")
            elif not isinstance(self.editor, ProblemEditor) and self.workspace.preset == "author":
                self.workspace.set_preset(getattr(self.workspace, "previous_code_preset", "code"))
        if hasattr(self, "language"):
            self.language.blockSignals(True)
            self.language.setCurrentIndex(self.language.findData(self.editor.language))
            self.language.blockSignals(False)
        self.update_title()
        if hasattr(self, "run_action"):
            self.update_run_actions()

    def language_changed(self):
        if isinstance(self.editor, ProblemEditor) or self.data_document:
            return
        self.editor.set_language(self.language.currentData())
        self.update_editor_status()
        self.schedule_autosave()

    def update_editor_status(self):
        if not hasattr(self, "editor_status"):
            return
        if isinstance(self.editor, ProblemEditor):
            draft = self.editor.draft
            self.editor_status.setText(ui_caption(self.editor_status, f"Soạn đề · {draft.document['id']} · {len(draft.tests)} test"))
            for action in self.eol_actions.actions():
                action.setEnabled(False)
            return
        cursor = self.editor.textCursor()
        language = ('Dữ liệu ' + self.file_path.suffix if self.data_document else
                    "Python" if self.editor.language == "python" else "C++17")
        self.editor_status.setText(ui_caption(self.editor_status, f"Dòng {cursor.blockNumber() + 1}, cột {cursor.positionInBlock() + 1}    "
                                   f"Tab: {self.preferences['tab_size']}    {self.editor.line_ending}    {language}    {self.editor.font().pointSize()} pt"))
        for action in self.eol_actions.actions():
            action.setEnabled(True)
            action.setChecked(action.text() == self.editor.line_ending)

    def set_line_ending(self, value):
        if isinstance(self.editor, ProblemEditor):
            return
        if self.editor.isReadOnly():
            self.update_editor_status()
            return
        if self.editor.line_ending != value:
            self.editor.line_ending = value
            self.editor.document().setModified(True)
        self.update_editor_status()
        self.schedule_autosave()

    def set_editor_preferences(self, values):
        self.preferences = validated_preferences(values)
        for index in range(self.tabs.count()):
            self.tabs.widget(index).apply_preferences(self.preferences)
        self.wrap_action.setChecked(self.preferences["word_wrap"])
        self.autosave_action.setChecked(self.preferences["auto_save"])
        self.autosave_status.setText(ui_caption(self.autosave_status, "Tự lưu: bật" if self.preferences["auto_save"] else "Tự lưu: tắt"))
        self.autosave_status.setToolTip(ui_text(""))
        if self.preferences["auto_save"]:
            self.schedule_autosave()
        else:
            self.autosave_timer.stop()
        if not self.test_mode:
            save_preferences(self.preferences)
        self.update_editor_status()

    def configure_editor(self):
        initial_layout = dict(mode="floating" if self.workspace.legacy else "docked", preset=self.workspace.docked_preset)
        dialog = EditorSettingsDialog(self.preferences, self, workspace=initial_layout, gam=self.gam)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            layout = dialog.workspace_values()
            theme_patch = dialog.theme_values()
            if theme_patch is not None and layout != initial_layout:
                from .ui_config import merge_json
                theme_patch = merge_json(theme_patch, {'workspace': layout})
            if theme_patch is not None and not self.apply_theme_preset(theme_patch):
                return
            self.set_editor_preferences(dialog.values())
            if layout != initial_layout or theme_patch is None or 'workspace' not in theme_patch:
                self.workspace.docked_preset = layout["preset"]
                self.workspace.set_preset(layout["preset"] if layout["mode"] == "docked" else "legacy")
            if not self.test_mode:
                self.workspace.save(QSettings("Mage", "MagIDE-PySide6"))

    def apply_theme_preset(self, patch):
        from .ui_config import apply_ui, initialize_ui, merge_json, ui_config
        from .theme import apply_theme
        config = ui_config()
        try:
            if config.path is None and not self.test_mode:
                config = initialize_ui(QApplication.instance())
            if config.path is not None:
                config.write_patch(patch)
            else:
                candidate = type(config)()
                if not candidate.load_data(merge_json(config.data, patch)) or candidate.errors:
                    raise ValueError('; '.join(candidate.errors))
                config.data = candidate.data
            apply_ui(QApplication.instance())
            apply_theme(QApplication.instance(), config.data['appearance']['theme'] or theme_name())
            QApplication.instance()._ui_config_rules.apply_all()
            for action in self.theme_actions.actions():
                action.setChecked(action.data() == theme_name())
            self.apply_ui_workspace()
            self.statusBar().showMessage('; '.join(config.errors) or ui_text('Đã áp dụng mẫu giao diện. Bạn có thể tiếp tục chỉnh file config.'), 10000)
            return True
        except (OSError, ValueError, RecursionError) as error:
            self.statusBar().showMessage(ui_text('Không áp dụng được mẫu: ') + str(error), 15000)
            return False

    def toggle_word_wrap(self):
        self.set_editor_preferences(dict(self.preferences, word_wrap=not self.preferences["word_wrap"]))

    def show_commands(self):
        CommandDialog(self).exec()

    def go_to_line(self):
        editor = self.text_editor
        line, accepted = QInputDialog.getInt(self, "Đi đến dòng", f"Dòng (1–{editor.blockCount()})",
                                             editor.textCursor().blockNumber() + 1, 1, editor.blockCount())
        if accepted:
            editor.setTextCursor(QTextCursor(editor.document().findBlockByNumber(line - 1)))
            editor.centerCursor()
            editor.setFocus()

    def show_templates(self, from_editor=False):
        if from_editor and isinstance(self.editor, ProblemEditor):
            self.statusBar().showMessage("Chọn một tab code để lưu mẫu code.", 3000)
            return
        source = dict(name=self.file_path.stem if self.file_path else "Mẫu của tôi", language=self.editor.language,
                      source=self.editor.toPlainText()) if from_editor else None
        dialog = TemplateDialog(self.custom_templates, self.preferences, self, source=source)
        dialog.templates_saved.connect(self.store_templates)
        dialog.template_opened.connect(self.open_template)
        dialog.exec()

    def store_templates(self, values):
        self.custom_templates = values
        if not self.test_mode:
            save_templates(values)

    def open_template(self, template):
        self.remember_quick_template(template)
        editor = self.new_document()
        editor.set_language(template["language"])
        editor.setPlainText(template["source"])
        editor.document().setModified(True)
        editor.setFocus()
        self.select_document(self.tabs.currentIndex())
        self.statusBar().showMessage(f"Đã tạo tệp từ mẫu: {template['name']}", 4000)

    def remember_quick_template(self, template):
        identifier = template.get('id')
        if not identifier or not any(t['id'] == identifier for t in self.custom_templates + BUILTIN_TEMPLATES):
            return
        self.quick_template_ids[template['language']] = identifier
        if not self.test_mode:
            save_quick_template(template['language'], identifier)

    def insert_template(self):
        if isinstance(self.editor, ProblemEditor) or self.data_document or self.editor.isReadOnly():
            self.statusBar().showMessage('Chọn tab code có thể chỉnh sửa để chèn mẫu.', 3000)
            return False
        language = self.editor.language
        custom = [t for t in self.custom_templates if t['language'] == language]
        available = custom + [t for t in BUILTIN_TEMPLATES if t['language'] == language]
        preferred = self.quick_template_ids.get(language) or ('' if self.test_mode else load_quick_template(language))
        template = next((t for t in available if t['id'] == preferred), None)
        if template is None and len(custom) > 1:
            choices = [f"{i+1} · {t['name']}" for i, t in enumerate(custom)]
            selected, accepted = QInputDialog.getItem(self, 'Chèn code mẫu · Ctrl+J',
                                                     'Chọn mẫu đã lưu (sẽ nhớ cho lần chèn sau):', choices, 0, False)
            if not accepted: return False
            template = custom[choices.index(selected)]
        if template is None:
            template = available[0]
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        cursor.insertText(template['source'])
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self.remember_quick_template(template)
        if self.workspace.modern: self.workspace.pages.setCurrentIndex(0)
        self.editor.setFocus()
        self.statusBar().showMessage(f"Đã chèn mẫu: {template['name']} · Ctrl+Z để hoàn tác.", 4000)
        return True

    def save_as(self):
        default = (self.editor.draft.document["id"] + ".magide.json") if isinstance(self.editor, ProblemEditor) else "main.py" if self.editor.language == "python" else "main.cpp"
        path, _ = QFileDialog.getSaveFileName(self, "Lưu thành", str(self.file_path) if self.file_path else
                                             default)
        if path:
            self.save_document(path)

    def find_next(self, backwards=False):
        if not hasattr(self, "find_dialog") or not self.find_dialog.query.text():
            self.find_text()
        else:
            self.find_dialog.find(backwards)

    def close_tab(self, index):
        editor = self.tabs.widget(index)
        if editor is None:
            return
        if self.core.active_job and editor is self.job_editor:
            self.statusBar().showMessage("Dừng chương trình trước khi đóng tệp đang chạy/debug.", 4000)
            return
        self.tabs.setCurrentIndex(index)
        if not self.maybe_save():
            return
        if editor is self.job_editor:
            self.last_result_base = None
            self.job_editor = None
        if editor is self.judge_editor:
            self.judge_editor = None
        self.tabs.removeTab(index)
        editor.deleteLater()
        if self.tabs.count() == 0:
            self.new_document()
        self.checkpoint_recovery()

    def find_text(self):
        if not hasattr(self, "find_dialog"):
            self.find_dialog = FindDialog(self)
        self.find_dialog.show()
        self.find_dialog.raise_()
        self.find_dialog.query.setFocus()

    def configure_tools(self):
        dialog = ToolchainDialog(self.tools, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.tools = resolve_tools(dialog.values())
            if not self.test_mode:
                settings = QSettings("Mage", "MagIDE-PySide6")
                for key, value in self.tools.items():
                    settings.setValue("tools/" + key, value)

    def create_debug_panel(self):
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(ui_value('main_window.MainWindow.create_debug_panel.setContentsMargins.1.0'), ui_value('main_window.MainWindow.create_debug_panel.setContentsMargins.1.1'), ui_value('main_window.MainWindow.create_debug_panel.setContentsMargins.1.2'), ui_value('main_window.MainWindow.create_debug_panel.setContentsMargins.1.3'))
        controls = QToolBar()
        controls.setMovable(False)
        controls.addAction(ui_text(self.debug_action))
        for action in self.step_actions:
            controls.addAction(ui_text(action))
        controls.addAction(ui_text(self.stop_action))
        layout.addWidget(controls)
        self.debug_status = QLabel(ui_text(ui_value('main_window.MainWindow.create_debug_panel.QLabel.1.0')))
        self.debug_status.setWordWrap(True)
        layout.addWidget(self.debug_status)
        tabs = QTabWidget()
        self.variables = QTreeWidget()
        self.variables.setHeaderLabels(ui_value('main_window.MainWindow.create_debug_panel.setHeaderLabels.1.0'))
        self.variables.setColumnWidth(ui_value('main_window.MainWindow.create_debug_panel.setColumnWidth.1.0'), ui_value('main_window.MainWindow.create_debug_panel.setColumnWidth.1.1'))
        self.variables.setColumnWidth(ui_value('main_window.MainWindow.create_debug_panel.setColumnWidth.2.0'), ui_value('main_window.MainWindow.create_debug_panel.setColumnWidth.2.1'))
        self.call_stack = QTreeWidget()
        self.call_stack.setHeaderLabels(ui_value('main_window.MainWindow.create_debug_panel.setHeaderLabels.2.0'))
        self.call_stack.itemActivated.connect(self.select_debug_frame)
        self.call_stack.itemClicked.connect(self.select_debug_frame)
        tabs.addTab(ui_text(self.variables), ui_text(ui_value('main_window.MainWindow.create_debug_panel.addTab.1.1')))
        tabs.addTab(ui_text(self.call_stack), ui_text(ui_value('main_window.MainWindow.create_debug_panel.addTab.2.1')))
        layout.addWidget(tabs)
        self.add_panel("debug", "Debug", host)
        self.panels["debug"].resize(ui_value('main_window.MainWindow.create_debug_panel.resize.1.0'), ui_value('main_window.MainWindow.create_debug_panel.resize.1.1'))

    def show_terminal_log(self):
        self.terminal_tabs.setCurrentWidget(self.terminal)
        self.show_panel("terminal")

    def show_panel(self, key):
        self.workspace.show(key)

    def update_run_actions(self, *_):
        busy = self.core.active_job is not None
        loading = self.core.pending_problem is not None or (hasattr(self, "contests") and self.contests.task is not None)
        code_tab = not isinstance(self.editor, ProblemEditor) and not self.data_document
        self.insert_template_action.setEnabled(code_tab and not self.editor.isReadOnly())
        self.panel_bar.setVisible(code_tab and self.workspace.legacy)
        self.code_tools_action.setVisible(code_tab)
        self.code_tools.setVisible(code_tab)
        self.stop_only_action.setVisible(busy and not code_tab)
        ready = self.core.ready and "run" in self.core.capabilities
        self.run_action.setEnabled(code_tab and ready and not busy and not loading)
        self.run_action.setToolTip(ui_text("Chạy · Ctrl+Enter" if code_tab else "Chọn tab code để chạy chương trình"))
        self.stop_action.setEnabled(busy)
        self.debug_action.setEnabled((code_tab and ready and not busy and not loading and "debug" in self.core.capabilities) or (self.debugging and self.debug_paused))
        self.language.setEnabled(code_tab and not (busy and self.debugging))
        self.breakpoint_action.setEnabled(code_tab)
        for action in self.code_edit_actions:
            action.setEnabled(code_tab)
        for action in self.step_actions:
            action.setEnabled(busy and self.debugging and self.debug_paused)
        can_open = self.core.ready and "problem_load" in self.core.capabilities and not busy and not loading
        can_submit = (code_tab and self.core.ready and "judge" in self.core.capabilities and not busy and not loading
                      and self.problem is not None and self.problem["kind"] == "judge")
        has_solution = self.problem is not None and bool(self.problem["solutions"])
        self.open_problem_action.setEnabled(can_open)
        self.sample_problem_action.setEnabled(can_open)
        self.library_action.setEnabled(can_open)
        self.new_contest_action.setEnabled(can_open)
        self.open_contest_action.setEnabled(can_open)
        self.mag_bs_action.setEnabled(can_open)
        self.contest_overview_action.setEnabled(self.contests.contest is not None)
        self.contest_reader.set_busy(not can_open)
        self.submit_action.setEnabled(can_submit)
        self.solution_action.setEnabled(has_solution)
        self.copy_problem_action.setEnabled(self.problem is not None and not loading)
        self.export_problem_action.setEnabled(self.problem is not None and not loading)
        self.problem_widget.set_actions(can_open, can_submit, has_solution)

    def show_contest_overview(self):
        if self.contests.contest is not None:
            self.contest_reader.stack.setCurrentIndex(0)
            self.show_panel("statement")

    def open_contest_library(self):
        if not self.library_action.isEnabled():
            return False
        dialog = ContestLibraryDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_path is not None:
            return self.open_problem(dialog.selected_path)
        return False

    def open_problem(self, path=None, *, contest_index=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Mở đề offline", "", "Đề / Bộ đề MagIDE (*.mgc *.mgj *.json)")
        if not path:
            return False
        if Path(path).suffix.lower() == ".mgc":
            return self.contests.open(path)
        if self.contests.task or self.core.active_job or self.core.pending_problem:
            return False
        try:
            self.core.load_problem(path)
            self.contests.pending_index = contest_index
        except (ValueError, RuntimeError) as error:
            self.problem_load_error(str(error))
            return False
        self.problem_widget.message.setText(ui_caption(self.problem_widget.message, ui_value('main_window.MainWindow.open_problem.setText.1.0')))
        self.show_panel("statement")
        self.update_run_actions()
        return True

    def problem_loaded(self, problem, path):
        self.problem, self.problem_path = problem, Path(path)
        source = self.contests.source if self.contests.pending_index is not None else Path(path)
        self.progress_store = self.progress_store_for(source)
        self.progress_key = problem_key(problem)
        self.judge_editor = None
        self.problem_widget.load_problem(problem, path)
        self.contests.problem_loaded()
        try:
            self.problem_widget.show_saved_progress(self.progress_store.get(self.progress_key))
        except (OSError, ValueError) as error:
            self.progress_error(error)
        self.show_panel("statement")
        self.update_run_actions()

    def progress_store_for(self, source):
        path = sidecar_path(source)
        if self.progress_dir is not None:
            folder = hashlib.sha256(str(Path(source).resolve().parent).encode('utf-8')).hexdigest()[:24]
            path = self.progress_dir / (folder + '.mgp')
        return ProgressStore(path)

    def progress_error(self, error):
        message = 'Không lưu/đọc được tiến độ: ' + str(error)
        self.statusBar().showMessage(message, 15000)
        self.problem_widget.message.setText(ui_caption(self.problem_widget.message, message))

    def ensure_problem_document(self, problem):
        key = problem_key(problem)
        editor = next((self.tabs.widget(i) for i in range(self.tabs.count())
                       if self.tabs.widget(i).property('problemKey') == key
                       and isinstance(self.tabs.widget(i), CodeEditor)), None)
        if editor is None:
            current = self.editor
            if (isinstance(current, CodeEditor) and not current.property('problemKey')
                    and not self.data_document and not current.isReadOnly()):
                editor = current
            else:
                editor = self.new_document()
            editor.setProperty('problemKey', key)
            editor.setProperty('contestTitle', problem['id'])
            if editor.language not in problem['languages']:
                editor.set_language(problem['languages'][0])
        self.tabs.setCurrentWidget(editor)
        self.update_title()
        return editor

    def problem_load_error(self, message):
        if self._closing:
            return
        self.contests.pending_index = None
        if self.contests.current >= 0:
            self.contest_reader.show_problem(self.contests.current)
        self.statusBar().showMessage("Không mở được đề: " + message, 10000)
        self.problem_widget.message.setText(ui_caption(self.problem_widget.message, "Không mở được đề: " + message))
        self.show_panel("statement")
        self.update_run_actions()

    def show_solution(self):
        if self.problem is None or not self.problem["solutions"]:
            return
        dialog = SolutionDialog(self.problem, self.preferences, self)
        dialog.use_solution.connect(self.open_template)
        dialog.exec()

    def use_sample_input(self, text):
        self.input_box.setPlainText(text)
        self.show_panel("input")
        self.statusBar().showMessage("Đã đưa ví dụ vào Input · Ctrl+Enter để chạy thử code.", 5000)

    def save_problem_copy(self, export_public=False, path=None):
        if self.problem is None or self.problem_path is None:
            return False
        if not path:
            name = self.problem["id"] + ("-public.mgj" if export_public else "-copy.mgj")
            path, _ = QFileDialog.getSaveFileName(self, "Xuất đề công khai" if export_public else "Lưu gói đầy đủ", name, "MagIDE (*.mgj);;JSON (*.json)")
        if not path:
            return False
        if Path(path).suffix.lower() not in (".mgj", ".json"):
            path = str(path) + ".mgj"
        try:
            with self.problem_path.open("rb") as source:
                data = source.read(MAX_MGJ + 1)
            if hashlib.sha256(data).hexdigest() != self.problem["file_hash"]:
                raise ValueError("Tệp đề đã thay đổi. Hãy mở lại đề trước khi lưu/xuất.")
            if export_public:
                if Path(path).resolve() == self.problem_path.resolve():
                    raise ValueError("Chọn tệp khác để giữ lại gói đầy đủ dùng chấm bài.")
                document = public_problem(json.loads(unpack(data, self.core_path, required=self.problem_path.suffix.lower() == ".mgj").decode("utf-8")))
                data = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            else:
                data = unpack(data, self.core_path, required=self.problem_path.suffix.lower() == ".mgj")
            atomic_write(path, pack(data, path, self.core_path))
            if self.progress_store is not None:
                try:
                    self.progress_store.export_to(self.progress_store_for(path).path, self.progress_key)
                except (OSError, ValueError) as error:
                    self.progress_error(error)
                    return True  # The package itself was saved successfully.
            self.problem_widget.message.setText(ui_caption(self.problem_widget.message, "Đã xuất đề công khai (không có lời giải/test ẩn)." if export_public else "Đã lưu bản sao gói đầy đủ."))
            return True
        except (OSError, ValueError) as error:
            self.problem_widget.message.setText(ui_caption(self.problem_widget.message, f"Không lưu được đề: {error}"))
            return False

    def submit_code(self):
        if self.data_document:
            self.statusBar().showMessage("Chọn tab mã nguồn để nộp bài.", 3000)
            return False
        if isinstance(self.editor, ProblemEditor):
            self.editor.notify("Chọn tab code của bài giải để nộp; tab này dùng soạn đề.")
            return False
        if self.problem is None or self.problem["kind"] != "judge":
            self.problem_load_error("Mở gói đề đầy đủ có test trước khi nộp.")
            return False
        if self.core.active_job or self.core.pending_problem:
            self.statusBar().showMessage("Đợi phiên hiện tại kết thúc trước khi nộp.", 3000)
            return False
        source = self.editor.toPlainText()
        if not source.strip() or len(source.encode("utf-8")) > 5 * 1024 * 1024:
            self.problem_widget.message.setText(ui_caption(self.problem_widget.message, ui_value('main_window.MainWindow.submit_code.setText.1.0')))
            self.show_panel("statement")
            return False
        if self.editor.language not in self.problem["languages"]:
            self.problem_widget.message.setText(ui_caption(self.problem_widget.message, ui_value('main_window.MainWindow.submit_code.setText.2.0')))
            return False
        self.judging = True
        self.judge_editor = self.job_editor = self.editor
        self.judge_source = self.job_source = source
        self.job_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
        self.last_result_base = None
        self.problem_widget.start_submission(self.job_hash)
        self.submission_progress = None
        try:
            self.core.start_job(dict(problem_path=str(self.problem_path), package_hash=self.problem["package_hash"],
                                     language=self.editor.language, source=source, tools=self.tools,
                                     source_dir=str(self.file_path.absolute().parent) if self.file_path else None), method="judge")
        except (ValueError, RuntimeError) as error:
            self.judging = False
            self.problem_widget.handle_judge_event("finished", dict(status="system_error", message=str(error), source_hash=self.job_hash))
            self.update_run_actions()
            self.show_panel("statement")
            return False
        if self.progress_store is not None:
            slot = None
            try:
                slot = self.progress_store.begin(self.progress_key, self.editor.language, len(self.problem['tests']))
            except (OSError, ValueError) as error:
                self.progress_error(error)
            self.submission_progress = (self.progress_store, self.progress_key, slot, self.editor.language)
        self.show_panel("statement")
        self.update_run_actions()
        return True

    def run_code(self, debug=False):
        if self.data_document:
            self.statusBar().showMessage("Chọn tab mã nguồn để chạy chương trình.", 3000)
            return
        if isinstance(self.editor, ProblemEditor):
            self.editor.notify("Tab này dùng soạn đề; dùng Sinh test để chạy file sinh/lời giải mẫu.")
            return
        if self.core.active_job:
            self.statusBar().showMessage("Dừng chương trình hiện tại trước khi chạy phiên mới.", 3000)
            return
        source = self.editor.toPlainText()
        if not source.strip():
            self.statusBar().showMessage("Hãy nhập mã nguồn trước khi chạy.", 3000)
            return
        if len(source.encode("utf-8")) > 5 * 1024 * 1024 or len(self.input_box.toPlainText().encode("utf-8")) > 1024 * 1024:
            self.statusBar().showMessage("Giới hạn mã nguồn 5 MiB, Input 1 MiB.", 5000)
            return
        self.job_editor = self.editor
        self.last_output_file = None
        self.save_output_button.setEnabled(False)
        for path in Path(self.session_outputs.name).glob("*.bin"):
            path.unlink(missing_ok=True)
        self.last_result_base = None
        self.job_source = source
        name = self.file_path.name if self.file_path else "Chưa đặt tên"
        self.job_name = f"{name} ({self.language.currentText()})"
        self.job_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()[:10]
        self.debugging, self.debug_paused = debug, False
        self.preview_bytes = 0
        self.pending_output = {"stdout": [], "stderr": []}
        self.decoders = {stream: codecs.getincrementaldecoder("utf-8")("replace") for stream in ("stdout", "stderr")}
        self.output.clear()
        self.workspace.compilation.clear()
        self.variables.clear()
        self.call_stack.clear()
        self.result_label.setText(ui_caption(self.result_label, f"{'Debug' if debug else 'Chạy'} · {self.job_name} · snapshot {self.job_hash}"))
        self.terminal.appendPlainText(f"\n[{self.job_name} · {self.job_hash}] {'Debug' if debug else 'Run'}")
        try:
            self.core.start_job({"language": self.editor.language, "source": source,
                                 "source_dir": str(self.file_path.absolute().parent) if self.file_path else None,
                                 "input": self.input_box.toPlainText(), "wall_ms": int(self.wall_time.value() * 1000),
                                 "debug": debug, "breakpoints": self.editor.breakpoints,
                                 "tools": self.tools, "result_dir": self.session_outputs.name,
                                 "debug_helper": str(Path(__file__).with_name("debug_worker.py").resolve())})
        except (ValueError, RuntimeError) as error:
            self.result_label.setText(ui_caption(self.result_label, str(error)))
            self.terminal.appendPlainText(str(error))
            self.debugging = False
            self.update_run_actions()
            self.show_terminal_log()
            return
        self.job_editor.setReadOnly(debug)
        self.show_panel("output")
        if debug:
            self.debug_status.setText(ui_caption(self.debug_status, ui_value('main_window.MainWindow.run_code.setText.2.0')))
            self.show_panel("debug")
        self.update_run_actions()

    def debug_code(self):
        if sys.platform == 'darwin' and self.editor.language != 'python':
            QMessageBox.information(self, 'Debug C++ trên macOS',
                                    'Bản Mac preview chưa có LLDB-DAP. Bạn vẫn có thể chạy/chấm C++ '
                                    'và debug Python. Debug C++ sẽ có sau khi adapter LLDB được kiểm thử.')
            return
        if self.debugging and self.core.active_job:
            if self.debug_paused:
                self.debug_control("continue")
        else:
            self.run_code(debug=True)

    def debug_control(self, action):
        if self.debugging and self.debug_paused and self.core.active_job:
            self.debug_paused = False
            self.core.debug_command(action)
            self.debug_status.setText(ui_caption(self.debug_status, ui_value('main_window.MainWindow.debug_control.setText.1.0')))
            self.job_editor.show_debug_line(0)
            self.update_run_actions()

    def select_debug_frame(self, item, _column=0):
        if self.debugging and self.debug_paused:
            self.core.debug_command("frame", index=item.data(0, Qt.ItemDataRole.UserRole))

    def handle_job_event(self, event, result):
        if hasattr(self, "gam") and self.gam.dispatcher.handle_core(event, result):
            return
        if self.author_job is not None:
            owner = self.author_job
            if event == "finished":
                self.author_job = None
            owner.handle_job_event(event, result)
            if event == "finished":
                self.update_run_actions()
                self.schedule_autosave()
            return
        if self.judging:
            self.problem_widget.handle_judge_event(event, result)
            if event == "finished":
                self.terminal.appendPlainText(f"\n[Chấm offline] {result.get('problem_id', '')} · "
                                              f"{result.get('verdict') or result.get('status', 'system_error')} · "
                                              f"{result.get('passed', 0)}/{result.get('total', 0)} test")
                if result.get("diagnostic"):
                    self.terminal.appendPlainText(result["diagnostic"])
                self.judging = False
                progress_state = None
                context, self.submission_progress = self.submission_progress, None
                if context is not None:
                    store, key, slot, language = context
                    try:
                        state = store.finish(key, slot, result, language)
                        progress_state = state
                        self.problem_widget.show_saved_progress(state, keep_current=True)
                    except (OSError, ValueError) as error:
                        self.progress_error(error)
                self.contest_reader.record_result(progress_state or result)
                self.update_run_actions()
                self.update_title()
            return
        if event == "output":
            stream = result.get("stream", "stdout")
            data = bytes(result.get("bytes", []))
            text = self.decoders[stream].decode(data)
            if self.preview_bytes < 256 * 1024:
                remaining = 256 * 1024 - self.preview_bytes
                encoded = text.encode("utf-8")[:remaining]
                self.pending_output[stream].append(encoded.decode("utf-8", "ignore"))
                self.preview_bytes += len(encoded)
                if self.preview_bytes >= 256 * 1024:
                    self.pending_output["stderr"].append("\n[Đã giới hạn preview 256 KiB; chương trình vẫn được giám sát tới quota 8 MiB.]\n")
            if result.get("phase") == "compile" and data:
                cursor = self.workspace.compilation.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertText(text)
                self.workspace.compilation.setTextCursor(cursor)
                self.show_panel("compile")
        elif event == "phase":
            self.result_label.setText(ui_caption(self.result_label, {"compile": "Đang biên dịch…", "run": "Đang chạy…", "debug": "Đang debug…"}.get(result.get("phase"), "Đang xử lý…") + f" · {self.job_name} · {self.job_hash}"))
        elif event == "debug":
            kind = result.get("kind")
            if kind == "stopped":
                self.debug_paused = True
                self.tabs.setCurrentWidget(self.job_editor)
                line = result.get("line", 0)
                source = result.get("source", "")
                own_source = Path(source).name in ("main.py", "main.cpp")
                self.job_editor.show_debug_line(line if own_source else 0)
                self.debug_status.setText(ui_caption(self.debug_status, f"Dừng: {result.get('reason', 'step')} · dòng {line}\n{result.get('message', '')}"))
                self.variables.clear()
                for value in result.get("variables", []):
                    self.variables.addTopLevelItem(QTreeWidgetItem([str(value.get(key, "")) for key in ("name", "value", "type")]))
                self.call_stack.clear()
                for frame in result.get("stack", []):
                    item = QTreeWidgetItem([frame.get("function", "?"), str(frame.get("line", "")), frame.get("file", "")])
                    item.setData(0, Qt.ItemDataRole.UserRole, frame.get("level", 0))
                    self.call_stack.addTopLevelItem(item)
                self.show_panel("debug")
                self.update_run_actions()
            elif kind == "running":
                self.debug_paused = False
                self.update_run_actions()
            elif kind == "warning":
                self.terminal.appendPlainText(result.get("message", "Debugger error"))
                self.show_terminal_log()
        elif event == "finished":
            for stream, decoder in self.decoders.items():
                self.pending_output[stream].append(decoder.decode(b"", final=True))
            self.flush_output()
            self.last_output_file = result.get("output_file")
            self.save_output_button.setEnabled(bool(self.last_output_file and Path(self.last_output_file).is_file()))
            if result.get("preview_truncated") and self.preview_bytes < 256 * 1024:
                self.terminal.appendPlainText("[Preview đã thu gọn. Lưu stdout để xem dữ liệu gốc, tối đa quota 8 MiB.]")
            statuses = {"ok": "Hoàn thành", "compile_error": "CE · Lỗi biên dịch", "runtime_error": "RE · Lỗi khi chạy",
                        "timeout": "TLE · Hết thời gian", "output_limit": "OLE · Vượt giới hạn output",
                        "cancelled": "Đã dừng", "system_error": "Lỗi công cụ/hệ thống"}
            status = result.get("status", "system_error")
            stale = self.job_editor.toPlainText() != self.job_source
            message = f"{statuses.get(status, status)} · {result.get('elapsed_ms', result.get('total_ms', 0))} ms · {self.job_name} · {self.job_hash}"
            if result.get("compile_ms"):
                message += f" · compile {result['compile_ms']} ms"
            if result.get("exit_code") is not None:
                message += f" · exit {result['exit_code']}"
            self.last_result_base = message
            if stale:
                message += " · Mã đã thay đổi sau snapshot"
            self.result_label.setText(ui_caption(self.result_label, message))
            self.terminal.appendPlainText(message + ("\n" + result["message"] if result.get("message") else ""))
            self.job_editor.setReadOnly(False)
            self.schedule_autosave()
            self.job_editor.show_debug_line(0)
            was_debugging = self.debugging
            self.debugging = self.debug_paused = False
            if was_debugging and not self.workspace.legacy:
                self.files_dock.raise_()
            self.debug_status.setText(ui_caption(self.debug_status, "Phiên debug đã kết thúc" if self.debug_status.text() else "F5 bắt đầu debug"))
            if status not in ("ok", "cancelled"):
                if status != "compile_error":
                    self.terminal_tabs.setCurrentWidget(self.terminal)
                self.show_panel("compile" if status == "compile_error" else "terminal")
            self.update_run_actions()

    def save_output(self, path=None):
        if not self.last_output_file:
            return False
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "Lưu stdout gốc", "output.txt")
        if not path:
            return False
        file = QSaveFile(str(path))
        if not file.open(QIODevice.OpenModeFlag.WriteOnly):
            QMessageBox.warning(self, "Không lưu được output", file.errorString())
            return False
        try:
            with Path(self.last_output_file).open("rb") as source:
                while chunk := source.read(65536):
                    if file.write(chunk) != len(chunk):
                        raise OSError(file.errorString())
            if not file.commit():
                raise OSError(file.errorString())
        except OSError as error:
            file.cancelWriting()
            QMessageBox.warning(self, "Không lưu được output", str(error))
            return False
        return True

    def flush_output(self):
        for stream, target in [("stdout", self.output), ("stderr", self.terminal)]:
            chunks = self.pending_output[stream]
            if chunks:
                cursor = target.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertText("".join(chunks))
                target.setTextCursor(cursor)
                target.ensureCursorVisible()
                chunks.clear()

    def create_file_tree(self, view_menu):
        self.files_dock = QDockWidget("Tệp", self)
        self.files_dock.setObjectName("filesDock")
        self.files_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        header = QWidget()
        header.setObjectName("filesHeader")
        row = QHBoxLayout(header)
        row.setContentsMargins(ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.1.0'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.1.1'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.1.2'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.1.3'))
        mark = QLabel()
        mark.setPixmap(icon("folder").pixmap(QSize(ui_value('main_window.MainWindow.create_file_tree.QSize.2.0'), ui_value('main_window.MainWindow.create_file_tree.QSize.2.1'))))
        row.addWidget(mark)
        row.addWidget(QLabel(ui_text(ui_value('main_window.MainWindow.create_file_tree.QLabel.3.0'))), 1)
        for name, tooltip, callback in [("plus", "Tệp mới (Ctrl+N)", self.new_document),
                                        ("folder", "Mở thư mục… (Ctrl+K, Ctrl+O)", self.choose_folder),
                                        ("refresh", "Về thư mục gốc", lambda: self.file_tree.collapseAll())]:
            button = QToolButton()
            button.setIcon(icon(name))
            button.setToolTip(ui_text(tooltip))
            button.setAccessibleName(ui_text(tooltip))
            button.clicked.connect(lambda _=False, cb=callback: cb())
            row.addWidget(button)
        self.files_dock.setTitleBarWidget(header)
        host = QWidget()
        host.setObjectName("filesHost")
        layout = QVBoxLayout(host)
        layout.setContentsMargins(ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.2.0'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.2.1'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.2.2'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.2.3'))
        self.file_filter = QLineEdit()
        self.file_filter.setPlaceholderText(ui_text(ui_value('main_window.MainWindow.create_file_tree.setPlaceholderText.1.0')))
        self.file_filter.setAccessibleName(ui_text(ui_value('main_window.MainWindow.create_file_tree.setAccessibleName.1.0')))
        self.file_filter.setClearButtonEnabled(True)
        self.file_filter.addAction(ui_text(icon("search")), ui_text(QLineEdit.ActionPosition.LeadingPosition))
        layout.addWidget(self.file_filter)
        self.file_model = QFileSystemModel(self)
        self.file_icons = FileIcons()
        self.file_model.setIconProvider(self.file_icons)
        self.file_model.setNameFilterDisables(False)
        self.file_filter.textChanged.connect(lambda text: self.file_model.setNameFilters(["*" + text + "*"] if text else []))
        self.folder_path = None
        self.file_filter.setEnabled(False)
        self.file_tree = QTreeView()
        # Attach the filesystem model only after the user selects a folder.
        self.file_tree.setModel(None)
        self.file_tree.setHeaderHidden(True)
        for column in range(1, self.file_model.columnCount()):
            self.file_tree.hideColumn(column)
        self.file_tree.setMinimumWidth(ui_value('main_window.MainWindow.create_file_tree.setMinimumWidth.1.0'))
        self.file_tree.setIndentation(ui_value('main_window.MainWindow.create_file_tree.setIndentation.1.0'))
        self.file_tree.setIconSize(QSize(ui_value('main_window.MainWindow.create_file_tree.QSize.1.0'), ui_value('main_window.MainWindow.create_file_tree.QSize.1.1')))
        self.file_tree.setAnimated(False)
        self.file_tree.doubleClicked.connect(self.tree_open)
        self.file_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_tree.customContextMenuRequested.connect(self.file_context_menu)
        layout.addWidget(self.file_tree)
        self.file_tree.hide()
        self.folder_empty = QWidget()
        empty = QVBoxLayout(self.folder_empty)
        empty.setContentsMargins(ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.3.0'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.3.1'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.3.2'), ui_value('main_window.MainWindow.create_file_tree.setContentsMargins.3.3'))
        empty.addStretch()
        hint = QLabel(ui_text(ui_value('main_window.MainWindow.create_file_tree.QLabel.2.0')))
        hint.setWordWrap(True)
        hint.setObjectName("readerCaption")
        empty.addWidget(hint)
        choose = QPushButton(ui_text(ui_value('main_window.MainWindow.create_file_tree.QPushButton.1.0')))
        choose.clicked.connect(self.choose_folder)
        empty.addWidget(choose)
        empty.addStretch()
        layout.addWidget(self.folder_empty, 1)
        self.files_dock.setWidget(host)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.files_dock)
        folder_toggle = self.files_dock.toggleViewAction()
        folder_toggle.setText(ui_text('Thanh thư mục'))
        folder_toggle.setShortcut(QKeySequence('Ctrl+B'))
        view_menu.addAction(ui_text(folder_toggle))

    def choose_folder(self):
        start_directory = str(self.folder_path) if self.folder_path is not None else (
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
            or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.HomeLocation))
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục", start_directory)
        if not folder:
            return False
        path = Path(folder).resolve()
        if not path.is_dir():
            self.statusBar().showMessage("Thư mục không còn tồn tại.", 5000)
            return False
        root = self.file_model.setRootPath(str(path))
        self.folder_path = path
        self.file_tree.setModel(self.file_model)
        self.file_tree.setRootIndex(root)
        for column in range(1, self.file_model.columnCount()):
            self.file_tree.hideColumn(column)
        self.file_filter.clear()
        self.file_filter.setEnabled(True)
        self.folder_empty.hide()
        self.file_tree.show()
        self.files_dock.setToolTip(ui_text(str(path)))
        self.files_dock.show()
        self.files_dock.raise_()
        self.statusBar().showMessage("Đã mở thư mục: " + str(path), 5000)
        return True

    def tree_open(self, index):
        if self.folder_path is not None and index.isValid() and not self.file_model.isDir(index):
            self.open_document(self.file_model.filePath(index))

    def file_context_menu(self, point):
        if self.folder_path is None:
            return
        index = self.file_tree.indexAt(point)
        path = Path(self.file_model.filePath(index)) if index.isValid() else Path(self.file_model.rootPath())
        folder = path if path.is_dir() else path.parent
        menu = QMenu(ui_text(self))
        create = menu.addAction(ui_text(ui_value('main_window.MainWindow.file_context_menu.addAction.1.0')))
        create_folder = menu.addAction(ui_text(ui_value('main_window.MainWindow.file_context_menu.addAction.2.0')))
        rename = menu.addAction(ui_text(ui_value('main_window.MainWindow.file_context_menu.addAction.3.0')))
        delete = menu.addAction(ui_text(ui_value('main_window.MainWindow.file_context_menu.addAction.4.0')))
        rename.setEnabled(index.isValid())
        delete.setEnabled(index.isValid())
        selected = menu.exec(self.file_tree.viewport().mapToGlobal(point))
        try:
            if selected in (create, create_folder, rename):
                name, accepted = QInputDialog.getText(self, "Tên tệp/thư mục", "Tên mới:", text=path.name if selected is rename else "")
                if not accepted or not name:
                    return
                if name in (".", "..") or Path(name).drive or any(char in name for char in ('/', '\\')):
                    raise ValueError("Chỉ nhập tên, không nhập đường dẫn.")
                destination = (path.parent if selected is rename else folder) / name
                if destination.exists():
                    raise ValueError("Tên này đã tồn tại.")
                if selected is create:
                    destination.touch(exist_ok=False)
                    self.open_document(str(destination))
                elif selected is create_folder:
                    destination.mkdir()
                else:
                    if path.is_dir():
                        raise ValueError("M1 hỗ trợ đổi tên tệp; đổi tên thư mục cần đóng các tệp bên trong trước.")
                    path.rename(destination)
                    for i in range(self.tabs.count()):
                        editor = self.tabs.widget(i)
                        if editor.property("filePath") and Path(editor.property("filePath")).resolve() == path.resolve():
                            editor.setProperty("filePath", str(destination))
                    self.update_title()
                    self.schedule_autosave()
            elif selected is delete:
                if any(self.tabs.widget(i).property("filePath") and Path(self.tabs.widget(i).property("filePath")).resolve() == path.resolve() for i in range(self.tabs.count())):
                    raise ValueError("Đóng tệp trong editor trước khi xóa.")
                if QMessageBox.question(self, "Xóa tệp/thư mục?", str(path), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
                    path.rmdir() if path.is_dir() else path.unlink()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Không thay đổi được tệp", str(error))

    def add_panel(self, key, title, content):
        dock = QDockWidget(title, self)
        dock.setObjectName(key + "Dock")
        dock.setProperty("chatPanel", True)
        dock.setProperty("positioned", False)
        dock.setAllowedAreas(Qt.DockWidgetArea.NoDockWidgetArea)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable |
                         QDockWidget.DockWidgetFeature.DockWidgetClosable)
        dock.setMinimumSize(ui_value('main_window.MainWindow.add_panel.setMinimumSize.1.0'), ui_value('main_window.MainWindow.add_panel.setMinimumSize.1.1'))
        dock.setWidget(content)
        captions = {'input': 'Dữ liệu đầu vào · stdin', 'output': 'Kết quả chương trình · stdout',
                    'statement': 'Đề bài, ví dụ và bài nộp', 'terminal': 'Dòng lệnh và thông báo',
                    'debug': 'Biến, điểm dừng và từng bước chạy'}
        header = PanelHeader(dock, title, captions[key], key, content,
                             detach=lambda: self.detach_panel(dock))
        compact = header.compact
        panel_icon = icon(key)
        dock.setTitleBarWidget(header)
        dock.hide()
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        dock.setFloating(True)
        dock.resize(ui_value('main_window.MainWindow.add_panel.resize.1.0'), 420 if key == "statement" else 340)
        chip = QToolButton(self.panel_bar)
        chip.setObjectName("panelBubble")
        chip.setIcon(panel_icon)
        chip.setIconSize(QSize(ui_value('main_window.MainWindow.add_panel.QSize.1.0'), ui_value('main_window.MainWindow.add_panel.QSize.1.1')))
        chip.setFixedSize(ui_value('main_window.MainWindow.add_panel.setFixedSize.1.0'), ui_value('main_window.MainWindow.add_panel.setFixedSize.1.1'))
        chip.setToolTip(ui_text(f"Mở / thu nhỏ {title}"))
        chip.setAccessibleName(ui_text(title))
        chip.setCursor(Qt.CursorShape.PointingHandCursor)
        chip.setCheckable(True)
        chip.clicked.connect(lambda: self.toggle_panel(dock))
        dock.visibilityChanged.connect(lambda visible: self.panel_visibility_changed(dock, chip, visible))
        self.panel_layout.addWidget(chip)
        self.panels[key] = dock
        self.panel_buttons[key] = (compact, chip)

    def eventFilter(self, watched, event):
        if watched is self.tabs and event.type() == QEvent.Type.Resize:
            self.position_panel_icons()
        return super().eventFilter(watched, event)

    def position_panel_icons(self):
        if hasattr(self, "workspace") and not self.workspace.legacy:
            self.panel_bar.hide()
            return
        self.panel_bar.fit_to_width(max(100, self.tabs.width() - 32))
        self.panel_bar.move(self.tabs.width() - self.panel_bar.width() - 22,
                            self.tabs.height() - self.panel_bar.height() - 22)
        self.panel_bar.raise_()

    def launcher_group_changed(self, *_):
        self.position_panel_icons()
        if not self.test_mode:
            self.panel_bar.save(QSettings("Mage", "MagIDE-PySide6"))

    def panel_visibility_changed(self, dock, chip, visible):
        chip.setChecked(not dock.isHidden())
        if visible and (not hasattr(self, "workspace") or self.workspace.legacy):
            self.position_popup(dock)

    def position_popup(self, dock):
        if not dock.property("positioned"):
            area = (dock.screen() or self.screen()).availableGeometry()
            statement = dock is self.panels.get('statement')
            width = max(680 if statement else 560, round(area.width() * (.78 if statement else .46)))
            height = max(480 if statement else 380, round(area.height() * (.8 if statement else .52)))
            dock.resize(QSize(width, height).boundedTo(area.size() - QSize(32, 48)))
            chip = next(buttons[1] for key, buttons in self.panel_buttons.items()
                        if self.panels[key] is dock)
            if not chip.isVisible():
                chip = self.panel_bar.toggle
            anchor = chip.mapToGlobal(QPoint(chip.width(), -16))
            dock.move(anchor.x() - dock.width(), anchor.y() - dock.height())
            dock.setProperty("positioned", True)
        self.clamp_panels(include_window=False)

    def toggle_panel(self, dock):
        dock.setVisible(dock.isHidden())
        if not dock.isHidden():
            dock.raise_()
            dock.activateWindow()
            dock.widget().setFocus()

    def detach_panel(self, dock):
        if not self.workspace.legacy:
            dock.setFloating(not dock.isFloating())
            dock.show()
            if dock.isFloating():
                dock.resize(900 if dock is self.panels["statement"] else 640, 700 if dock is self.panels["statement"] else 440)
            self.clamp_panels(include_window=False)

    def core_status_changed(self, text, ready):
        self.core_status.setText(ui_caption(self.core_status, text))
        self.core_status.setToolTip(ui_text(text))
        self.ping_action.setEnabled(ready)
        self.update_run_actions()

    def update_title(self, *_args):
        name = self.file_path.name if self.file_path else "Chưa đặt tên"
        modified = self.editor.document().isModified()
        self.setWindowTitle(ui_text(f"{name}{' *' if modified else ''} — MagIDE"))
        for index in range(self.tabs.count()):
            editor = self.tabs.widget(index)
            path = editor.property("filePath")
            title = Path(path).name if path else editor.property("contestTitle") or "Chưa đặt tên"
            if isinstance(editor, ProblemEditor):
                title = "Đề · " + (Path(path).name if path else editor.draft.document["title"] or "Chưa đặt tên")
            self.tabs.setTabText(index, title + (" •" if editor.document().isModified() else ""))
            self.tabs.setTabToolTip(index, path or "Tệp chưa lưu")
        self.update_editor_status()
        if self.judge_editor is not None and hasattr(self, "problem_widget"):
            self.problem_widget.mark_stale(self.judge_editor.toPlainText() != self.judge_source)
        if not self.core.active_job and getattr(self, "last_result_base", None):
            stale = self.job_editor.toPlainText() != self.job_source
            self.result_label.setText(ui_caption(self.result_label, self.last_result_base + (" · Mã đã thay đổi sau snapshot" if stale else "")))

    def maybe_save(self):
        if not self.editor.document().isModified():
            return True
        choice = QMessageBox.question(
            self, "Lưu thay đổi?", "Tệp đang có thay đổi chưa lưu.",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        return choice == QMessageBox.StandardButton.Discard or (choice == QMessageBox.StandardButton.Save and self.save_document())

    def new_document(self):
        editor = CodeEditor(self.tabs)
        editor.setObjectName("codeEditor")
        editor.apply_preferences(self.preferences)
        editor.line_ending = self.preferences["line_ending"]
        editor.set_language(self.language.currentData())
        editor.setPlaceholderText(ui_text(ui_value('main_window.MainWindow.new_document.setPlaceholderText.1.0')))
        editor.document().modificationChanged.connect(self.update_title)
        editor.textChanged.connect(self.update_title)
        editor.document().contentsChange.connect(self.schedule_autosave)
        editor.cursorPositionChanged.connect(self.update_editor_status)
        editor.appearance_changed.connect(self.update_editor_status)
        self.tabs.setCurrentIndex(self.tabs.addTab(ui_text(editor), ui_text(icon("file")), ui_text(ui_value('main_window.MainWindow.new_document.addTab.1.2'))))
        self.update_title()
        return editor

    def new_problem_editor(self, draft=None):
        editor = ProblemEditor(self.preferences, self.tabs, draft=draft)
        editor.document().modificationChanged.connect(self.update_title)
        editor.changed.connect(self.update_title)
        editor.changed.connect(self.schedule_autosave)
        editor.save_requested.connect(self.save_document)
        editor.job_requested.connect(self.start_author_job)
        editor.cancel_requested.connect(self.core.cancel)
        self.tabs.setCurrentIndex(self.tabs.addTab(ui_text(editor), ui_text(icon("statement", "#83dcc0")), ui_text(ui_value('main_window.MainWindow.new_problem_editor.addTab.1.2'))))
        self.update_title()
        self.schedule_autosave()
        return editor

    def open_problem_editor(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Mở bản soạn hoặc gói đề để chỉnh sửa", "", "MagIDE (*.mgj *.json)")
        if path:
            return self.open_document(path)
        return False

    def start_author_job(self, owner, request):
        config=request.get("config",{})
        if config.get("engine")=="structured-v1" and "input_rules" not in self.core.capabilities:
            from .generation_model import walk
            if any(f.get("rules") for f in walk(config["fields"])) or any(g["pattern"]=="edge" for g in config["groups"]):
                owner.handle_job_event("finished",dict(status="system_error",message="Core chưa hỗ trợ ràng buộc. Hãy build lại magide-core."))
                return
        if request.get("config",{}).get("engine")=="blockly-v1" and "author_blockly" not in self.core.capabilities:
            owner.handle_job_event("finished",dict(status="system_error",message="Blockly cần core 0.6.0. Chạy dev.cmd build rồi mở lại ứng dụng."));return
        if (request.get("config",{}).get("engine")=="structured-v1" and "author_structured" not in self.core.capabilities) or (request.get("validator") and "input_validator" not in self.core.capabilities):
            owner.handle_job_event("finished",dict(status="system_error",message="Chức năng này cần core 0.5.0. Chạy dev.cmd build rồi mở lại ứng dụng."))
            return
        if not self.core.ready or "author" not in self.core.capabilities or self.core.active_job or self.core.pending_problem:
            owner.handle_job_event("finished", dict(status="system_error", message="Core M3 chưa sẵn sàng hoặc đang bận. Build lại core, kết nối và thử lại."))
            return
        params = dict(request)
        if request.get("mode") == "export":
            params["package_encoding"] = "mgj-v2" if Path(request["destination"]).suffix.lower() == ".mgj" else "json"
            if params["package_encoding"] == "mgj-v2" and "mgj_v2" not in self.core.capabilities:
                owner.handle_job_event("finished", dict(status="system_error", message="MGJ requires an updated core. Run dev.cmd build and reconnect the core."))
                return
        params.pop("destination", None)
        params["tools"] = self.tools
        params["artifact_file"] = str(Path(self.session_outputs.name) / ("author-" + uuid.uuid4().hex + ".json"))
        self.author_job = owner
        self.job_editor = owner
        self.last_result_base = None
        try:
            self.core.start_job(params, method="author")
        except (ValueError, RuntimeError) as error:
            self.author_job = None
            owner.handle_job_event("finished", dict(status="system_error", message=str(error)))
        self.update_run_actions()

    def save_document(self, path=None, *, editor=None, automatic=False):
        editor = editor or self.editor
        current_path = Path(editor.property("filePath")) if editor.property("filePath") else None
        path = Path(path) if path else current_path

        def fail(title, message):
            if automatic:
                self._autosave_errors.append(f"{path.name}: {message}")
            else:
                QMessageBox.warning(self, title, message)
            return False

        if path is None:
            if automatic:
                return False
            default = editor.draft.document["id"] + ".magide.json" if isinstance(editor, ProblemEditor) else "main.py" if editor.language == "python" else "main.cpp"
            chosen, _ = QFileDialog.getSaveFileName(self, "Lưu bản soạn" if isinstance(editor, ProblemEditor) else "Lưu tệp", default)
            if not chosen:
                return False
            path = Path(chosen)
        path = path.resolve()
        same_file = current_path is not None and path == current_path.resolve()
        if automatic and (editor.isReadOnly() or not same_file):
            return False
        if automatic and (not path.is_file() or not editor.property("diskHash")):
            return fail("Không tự lưu được", "Tệp gốc không còn hoặc chưa xác minh được. Dùng Lưu / Lưu thành để chọn cách lưu.")
        if same_file and path.is_file() and editor.property("diskHash"):
            try:
                with path.open("rb") as existing:
                    digest = hashlib.file_digest(existing, "sha256").hexdigest()
            except OSError as error:
                return fail("Không đọc được tệp để kiểm tra", str(error))
            if digest != editor.property("diskHash"):
                if automatic:
                    return fail("Tệp đã thay đổi bên ngoài", "Tệp đã thay đổi bên ngoài; đã giữ bản đang sửa để bạn kiểm tra bằng Lưu / Lưu thành.")
                if QMessageBox.question(self, "Tệp đã thay đổi bên ngoài", "Ghi đè nội dung trên đĩa bằng nội dung editor?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return False
        file = QSaveFile(str(path))
        try:
            data = editor.serialized_text().encode("utf-8")
        except ValueError as error:
            return fail("Không lưu được bản soạn", str(error))
        if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
            message = file.errorString()
            file.cancelWriting()
            return fail("Không lưu được", message)
        editor.setProperty("filePath", str(path))
        editor.setProperty("diskHash", hashlib.sha256(data).hexdigest())
        if not automatic and not isinstance(editor, ProblemEditor) and path.suffix.lower() in (".py", ".cpp", ".cc", ".cxx", ".c++"):
            editor.set_language("python" if path.suffix.lower() == ".py" else "cpp")
            if editor is self.editor:
                self.select_document(self.tabs.currentIndex())
        editor.document().setModified(False)
        self.update_title()
        if not automatic:
            self.tabs.route(editor)
            self.checkpoint_recovery()
            self.statusBar().showMessage("Đã lưu UTF-8", 2000)
        return True

    def open_document(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Mở mã nguồn hoặc bản soạn đề")
        if not path:
            return False
        if Path(path).suffix.lower() == ".mgc":
            return self.contests.open(path)
        resolved = Path(path).resolve()
        for index in range(self.tabs.count()):
            existing = self.tabs.widget(index).property("filePath")
            if existing and Path(existing).resolve() == resolved:
                self.tabs.setCurrentIndex(index)
                return True
        try:
            size_limit = MAX_MGJ if Path(path).suffix.lower() == ".mgj" else 16 * 1024 * 1024 if Path(path).suffix.lower() == ".json" else 5 * 1024 * 1024
            with Path(path).open("rb") as file:
                data = file.read(size_limit + 1)
            if len(data) > size_limit:
                raise ValueError(f"Tệp vượt giới hạn {size_limit // (1024 * 1024)} MiB.")
            text = unpack(data, self.core_path, required=True).decode("utf-8-sig") if Path(path).suffix.lower() == ".mgj" else data.decode("utf-8-sig")
            if "\0" in text:
                raise ValueError("Tệp có dữ liệu nhị phân, không thể mở trong editor.")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Không mở được tệp UTF-8", str(error))
            return False
        if Path(path).suffix.lower() in (".json", ".mgj"):
            try:
                value = json.loads(text)
                if isinstance(value, dict) and value.get("format") in ("magide.author", "magide.problem"):
                    draft = ProblemDraft.from_json(text)
                    editor = self.new_problem_editor(draft)
                    if value["format"] == "magide.author":
                        editor.setProperty("filePath", str(resolved))
                        editor.setProperty("diskHash", hashlib.sha256(data).hexdigest())
                        editor.document().setModified(False)
                    else:
                        editor.document().setModified(True)
                        editor.notify("Đã tạo bản soạn từ gói đề. Lưu bản soạn vào tệp riêng; gói chấm gốc được giữ nguyên.")
                    self.update_title()
                    return True
            except (ValueError, KeyError, TypeError) as error:
                QMessageBox.warning(self, "Không mở được bản soạn đề", str(error))
                return False
        if self.file_path or self.editor.toPlainText() or self.editor.isReadOnly():
            self.new_document()
        self.file_path = Path(path)
        self.editor.setProperty("diskHash", hashlib.sha256(data).hexdigest())
        self.editor.set_language("python" if Path(path).suffix.lower() == ".py" else "cpp")
        self.editor.line_ending = "CRLF" if "\r\n" in text else "LF"
        self.select_document(self.tabs.currentIndex())
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self.update_title()
        self.tabs.route(self.editor)
        return True

    def restore_layout(self):
        # Separate from the abandoned C++ prototype's settings.
        settings = QSettings("Mage", "MagIDE-PySide6")
        geometry = settings.value("window/geometry", QByteArray())
        from .ui_config import ui_config
        if ui_config().data['workspace']['restore_geometry'] and isinstance(geometry, QByteArray) and geometry:
            self.restoreGeometry(geometry)
        self.workspace.restore(settings)
        self.panel_bar.restore(settings)
        self.apply_ui_workspace()
        QTimer.singleShot(0, self, self.clamp_panels)

    def restore_panel_layout(self, state):
        restored = self.restoreState(state, 3)
        if not restored:
            self.reset_layout()
        return restored

    def clamp_panels(self, *, include_window=True):
        screens = QApplication.screens()
        if not screens:
            return
        widgets = ([self] if include_window else []) + [dock for dock in [self.files_dock, self.workspace.run_dock, *self.panels.values()] if dock.isFloating()]
        for widget in widgets:
            if widget.isMaximized() or widget.isMinimized():
                continue
            if any(screen.availableGeometry().contains(widget.frameGeometry()) for screen in screens):
                continue
            screen = QApplication.screenAt(widget.frameGeometry().center()) or self.screen() or screens[0]
            available = screen.availableGeometry()
            widget.resize(widget.size().boundedTo(available.size() - QSize(ui_value('main_window.MainWindow.clamp_panels.QSize.1.0'), ui_value('main_window.MainWindow.clamp_panels.QSize.1.1'))))
            frame = widget.frameGeometry()
            widget.move(max(available.left(), min(frame.x(), available.right() - frame.width() + 1)),
                        max(available.top(), min(frame.y(), available.bottom() - frame.height() + 1)))

    def reset_layout(self):
        self.workspace.reset()
        self.panel_bar.set_expanded(True)
        self.clamp_panels()

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return
        if self.contests.task is not None:
            self.statusBar().showMessage("Đang xử lý bộ đề, đợi hoàn tất trước khi đóng.", 4000)
            event.ignore()
            return
        protected = self.autosave_now() if self.preferences["auto_save"] else False
        discarded = []
        if not self.test_mode:
            for index in range(self.tabs.count()):
                self.tabs.setCurrentIndex(index)
                if protected and not self.file_path:
                    continue  # Untitled code remains a recoverable draft after closing.
                if not self.maybe_save():
                    event.ignore()
                    self.schedule_autosave()
                    return
                if self.editor.document().isModified():
                    discarded.append(self.editor)
        recovered = self.checkpoint_recovery(excluded=discarded)
        if self.updates.pending_install and not recovered:
            QMessageBox.warning(self, "Chưa cập nhật", "Không lưu được bản nháp. Hãy lưu công việc trước khi cập nhật.")
            event.ignore()
            self.schedule_autosave()
            return
        if not self.updates.before_close():
            event.ignore()
            self.schedule_autosave()
            return
        self._closing = True
        self.autosave_timer.stop()
        if not self.test_mode:
            settings = QSettings("Mage", "MagIDE-PySide6")
            settings.setValue("window/geometry", self.saveGeometry())
            self.workspace.save(settings)
            self.panel_bar.save(settings)
        self.shutdown_autosave()
        event.accept()

