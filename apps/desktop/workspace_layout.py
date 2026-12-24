"""Docked workbench and reversible legacy layout, sharing the same live widgets."""
from .ui_config import ui_value, ui_text
import json
from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDockWidget, QHBoxLayout, QLabel, QPlainTextEdit, QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget

from .icons import icon
from .panel_widgets import PanelHeader


class WorkspaceLayout(QObject):
    VERSION = 3
    PRESETS = {"sublime": "Sublime · Code và I/O", "free": "Tự do · Chỉ code",
               "code": "Viết code", "solve": "Giải bài", "author": "Soạn đề", "legacy": "Nổi"}

    def __init__(self, window, view_menu):
        super().__init__(window)
        self.window = window
        self.preset = None
        self.states = {}
        self.focus_state = None
        self.docked_preset = "code"
        self._changing = False
        self.page_visibility = {}
        self._pending_tabify = False
        self.pages = QTabWidget()
        self.pages.setObjectName('workspacePages')
        self.code_page = window.takeCentralWidget()
        self.statement_page = QWidget()
        self.statement_layout = QVBoxLayout(self.statement_page)
        self.statement_layout.setContentsMargins(0, 0, 0, 0)
        self.pages.addTab(self.code_page, ui_text('Code'))
        self.pages.addTab(self.statement_page, ui_text('Đề bài'))
        self.pages.tabBar().hide()
        self.pages.setTabVisible(1, False)
        window.setCentralWidget(self.pages)
        self.pages.currentChanged.connect(self.page_changed)
        self.contents = {key: dock.widget() for key, dock in window.panels.items()}
        self.run_dock = QDockWidget("Chạy thử", window)
        self.run_dock.setObjectName("runWorkbenchDock")
        self.run_dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.run_dock.setMinimumSize(ui_value('workspace_layout.WorkspaceLayout.__init__.setMinimumSize.1.0'), ui_value('workspace_layout.WorkspaceLayout.__init__.setMinimumSize.1.1'))
        hidden_title = QWidget()
        hidden_title.setFixedHeight(ui_value('workspace_layout.WorkspaceLayout.__init__.setFixedHeight.1.0'))
        self.run_dock.setTitleBarWidget(hidden_title)
        self.run_tabs = QTabWidget()
        self.run_tabs.setObjectName("runTabs")
        self.run_tabs.setDocumentMode(True)
        self.run_dock.setWidget(self.run_tabs)
        popup_header = PanelHeader(self.run_dock, 'Chạy thử', 'Input, Output và kết quả biên dịch',
                                   'play', self.run_tabs, detach=self.toggle_float)
        popup_header.hide()
        self.run_dock.topLevelChanged.connect(lambda floating: self.run_dock.setTitleBarWidget(popup_header if floating else hidden_title))
        self.io = QSplitter(Qt.Orientation.Horizontal)
        self.io.setChildrenCollapsible(False)
        self.io.installEventFilter(self)
        self.input_host = QWidget()
        self.input_layout = QVBoxLayout(self.input_host)
        self.input_layout.setContentsMargins(ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.1.0'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.1.1'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.1.2'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.1.3'))
        caption = QLabel(ui_text(ui_value('workspace_layout.WorkspaceLayout.__init__.QLabel.1.0')))
        caption.setObjectName("sectionCaption")
        self.input_layout.addWidget(caption)
        self.output_host = QWidget()
        self.output_layout = QVBoxLayout(self.output_host)
        self.output_layout.setContentsMargins(ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.2.0'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.2.1'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.2.2'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.2.3'))
        self.io.addWidget(self.input_host)
        self.io.addWidget(self.output_host)
        self.io.setStretchFactor(0, 2)
        self.io.setStretchFactor(1, 3)
        self.compilation = QPlainTextEdit()
        self.compilation.setReadOnly(True)
        self.compilation.setFont(window.code_font)
        self.compilation.setMaximumBlockCount(1500)
        self.compilation.setPlaceholderText(ui_text(ui_value('workspace_layout.WorkspaceLayout.__init__.setPlaceholderText.1.0')))
        self.compilation.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.run_tabs.addTab(ui_text(self.io), ui_text(ui_value('workspace_layout.WorkspaceLayout.__init__.addTab.1.1')))
        self.run_tabs.addTab(ui_text(self.compilation), ui_text(ui_value('workspace_layout.WorkspaceLayout.__init__.addTab.2.1')))
        self.run_tabs.currentChanged.connect(self.sync_actions)
        corner = QWidget()
        corner.setObjectName("runCorner")
        row = QHBoxLayout(corner)
        row.setContentsMargins(ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.3.0'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.3.1'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.3.2'), ui_value('workspace_layout.WorkspaceLayout.__init__.setContentsMargins.3.3'))
        row.setSpacing(ui_value('workspace_layout.WorkspaceLayout.__init__.setSpacing.1.0'))
        for name, title, callback in [("external", "Tách / ghim khung chạy thử", self.toggle_float),
                                       ("minus", "Thu khung dưới", self.run_dock.hide)]:
            button = QToolButton()
            button.setIcon(icon(name))
            button.setToolTip(ui_text(title))
            button.setAccessibleName(ui_text(title))
            button.clicked.connect(callback)
            row.addWidget(button)
        self.run_tabs.setCornerWidget(corner)
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.run_dock)
        self.run_dock.visibilityChanged.connect(self.sync_actions)
        self.view_actions = {}
        for dock in window.panels.values():
            view_menu.removeAction(dock.toggleViewAction())
            dock.visibilityChanged.connect(self.sync_actions)
        for key, title in [("input", "Chạy thử · Input / Output"), ("compile", "Biên dịch"),
                           ("output", "Output"), ("results", "Bài nộp"), ("statement", "Đề bài"), ("terminal", "Terminal"), ("debug", "Debug")]:
            action = QAction(ui_text(title), ui_text(window))
            action.setCheckable(True)
            action.triggered.connect(lambda checked, k=key: self.toggle(k, checked))
            view_menu.addAction(ui_text(action))
            self.view_actions[key] = action
        view_menu.addSeparator()
        self.view_actions["terminal"].setShortcut("Ctrl+`")
        self.view_actions["terminal"].setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.focus_action = QAction(ui_text(ui_value('workspace_layout.WorkspaceLayout.__init__.QAction.1.0')), ui_text(window))
        self.focus_action.setCheckable(True)
        self.focus_action.setShortcut("Ctrl+K, Z")
        self.focus_action.triggered.connect(self.toggle_focus)
        view_menu.addAction(ui_text(self.focus_action))
        window.tabs.panelChanged.connect(self.sync_actions)
        self.set_preset("legacy")
        window.installEventFilter(self)

    @property
    def legacy(self):
        return self.preset == "legacy"

    @property
    def modern(self):
        return self.preset in ('sublime', 'free')

    def page_changed(self, index):
        if self._changing or not self.modern:
            return
        docks = [self.window.files_dock, self.run_dock, self.window.panels['debug']]
        if index == 1:
            self.page_visibility = {dock: not dock.isHidden() for dock in docks}
            for dock in docks: dock.hide()
        else:
            for dock, visible in self.page_visibility.items(): dock.setVisible(visible)
            self.page_visibility = {}
        self.sync_actions()

    def eventFilter(self, watched, event):
        if watched is self.window and event.type() == QEvent.Type.Show and self._pending_tabify:
            QTimer.singleShot(0, self.apply_pending_tabify)
        if watched is self.io and event.type() == QEvent.Type.Resize:
            orientation = Qt.Orientation.Vertical if self.io.width() < 440 else Qt.Orientation.Horizontal
            if self.io.orientation() != orientation:
                self.io.setOrientation(orientation)
        return super().eventFilter(watched, event)

    def apply_pending_tabify(self):
        if not self._pending_tabify or not self.window.isVisible():
            return
        self._pending_tabify = False
        files = self.window.files_dock
        debug = self.window.panels["debug"]
        if debug not in self.window.tabifiedDockWidgets(files):
            self.window.tabifyDockWidget(files, debug)
        files.raise_()

    def remember(self):
        if self.preset:
            self.states[self.preset] = self.window.saveState(self.VERSION)

    def set_preset(self, name, *, remember=True):
        if name not in self.PRESETS:
            name = "legacy"
        if self.preset == name:
            return
        self.pages.setCurrentIndex(0)
        self.leave_focus()
        if remember:
            self.remember()
        self._changing = True
        w = self.window
        active_document = w.tabs.currentWidget()
        w.tabs.changing = True
        self.preset = name
        if name != "legacy":
            self.docked_preset = name
        w.setUpdatesEnabled(False)
        try:
            for dock in [self.run_dock, *w.panels.values()]:
                dock.hide()
            w.panels['statement'].setWidget(self.contents['statement'])
            if self.legacy:
                self.run_tabs.removeTab(self.run_tabs.indexOf(w.problem_widget.results_page))
                self.run_tabs.removeTab(self.run_tabs.indexOf(self.contents["terminal"]))
                w.problem_widget.set_results_external(False)
                for key, dock in w.panels.items():
                    dock.setWidget(self.contents[key])
                    dock.setAllowedAreas(Qt.DockWidgetArea.NoDockWidgetArea)
                    w.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
                    dock.setFloating(True)
                    dock.setProperty("positioned", False)
            else:
                for key in ("input", "output", "terminal"):
                    w.removeDockWidget(w.panels[key])
                self.input_layout.addWidget(self.contents["input"], 1)
                self.output_layout.addWidget(self.contents["output"], 1)
                self.contents["input"].show()
                self.contents["output"].show()
                w.problem_widget.set_results_external(True)
                if self.run_tabs.indexOf(w.problem_widget.results_page) < 0:
                    self.run_tabs.addTab(ui_text(w.problem_widget.results_page), ui_text(ui_value('workspace_layout.WorkspaceLayout.set_preset.addTab.1.1')))
                if self.run_tabs.indexOf(self.contents["terminal"]) < 0:
                    self.run_tabs.addTab(ui_text(self.contents["terminal"]), ui_text(ui_value('workspace_layout.WorkspaceLayout.set_preset.addTab.2.1')))
                for key, area in [("statement", Qt.DockWidgetArea.RightDockWidgetArea), ("debug", Qt.DockWidgetArea.LeftDockWidgetArea)]:
                    dock = w.panels[key]
                    dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
                    if dock.isFloating() or w.dockWidgetArea(dock) != area:
                        dock.setFloating(False)
                        w.addDockWidget(area, dock)
                debug_dock = w.panels["debug"]
                if not w.isVisible():
                    self._pending_tabify = True
                elif debug_dock not in w.tabifiedDockWidgets(w.files_dock):
                    w.tabifyDockWidget(w.files_dock, debug_dock)
                w.files_dock.raise_()
                self.run_dock.setFloating(False)
                w.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.run_dock)
            w.tabs.configure(name if self.modern else 'single', force=self.modern)
            self.pages.setTabVisible(1, self.modern)
            self.pages.tabBar().setVisible(self.modern)
            if self.modern:
                w.removeDockWidget(w.panels['statement'])
                self.statement_layout.addWidget(self.contents['statement'])
                self.contents['statement'].show()
                if name == 'sublime':
                    w.tabs.add_panel(self.contents['input'], 'input', 'Input · chạy thử')
                    w.tabs.add_panel(self.contents['output'], 'output', 'Output · chạy thử')
            w.files_dock.show()
            if name == "solve":
                w.files_dock.hide()
                w.panels["statement"].show()
            state = self.states.get(name)
            if state:
                w.restoreState(state, self.VERSION)
            elif self.legacy and getattr(self, "legacy_state", None):
                w.restoreState(self.legacy_state, 2)
            else:
                w.resizeDocks([w.files_dock], [220], Qt.Orientation.Horizontal)
                if name == "solve":
                    w.resizeDocks([w.panels["statement"]], [370], Qt.Orientation.Horizontal)
            if self.modern:
                w.panels['statement'].hide()
                if not state:
                    w.files_dock.hide()
                    self.run_dock.hide()
                    w.panels['debug'].hide()
            if self.legacy:
                # Floating tools overlay the editor; an empty dock must not reserve its width.
                w.files_dock.hide()
            w.panel_bar.setVisible(self.legacy)
            self.view_actions["input"].setText("Input" if self.legacy else "Chạy thử · Input / Output")
            self.view_actions["output"].setVisible(self.legacy or self.preset == 'sublime')
            self.sync_actions()
        finally:
            w.tabs.changing = False
            if active_document in w.tabs.documents:
                w.tabs.setCurrentWidget(active_document)
            w.setUpdatesEnabled(True)
            self._changing = False
            self.sync_actions()

    def toggle_float(self):
        self.run_dock.setFloating(not self.run_dock.isFloating())
        self.run_dock.show()
        if self.run_dock.isFloating():
            self.run_dock.resize(ui_value('workspace_layout.WorkspaceLayout.toggle_float.resize.1.0'), ui_value('workspace_layout.WorkspaceLayout.toggle_float.resize.1.1'))
        self.window.clamp_panels(include_window=False)

    def show(self, key):
        if self.focus_state is not None:
            self.leave_focus()
        w = self.window
        if self.modern:
            self.pages.setCurrentIndex(1 if key == 'statement' else 0)
            if key == 'statement':
                self.sync_actions()
                return
            if self.preset == 'sublime' and key in ('input', 'output'):
                group = w.tabs.group_for(self.contents[key])
                group.setCurrentWidget(self.contents[key])
                self.sync_actions()
                return
        if self.legacy:
            target = "terminal" if key == "compile" else "statement" if key == "results" else key
            dock = w.panels[target]
            if key == "results":
                w.problem_widget.tabs.setCurrentWidget(w.problem_widget.results_page)
        elif key in ("statement", "debug"):
            dock = w.panels[key]
            if key == "statement" and w.width() < 1160:
                w.files_dock.hide()
                w.panels["debug"].hide()
        else:
            dock = self.run_dock
            page = {"input": self.io, "output": self.io, "compile": self.compilation,
                    "results": w.problem_widget.results_page, "terminal": self.contents["terminal"]}[key]
            self.run_tabs.setCurrentWidget(page)
        was_hidden = dock.isHidden()
        dock.show()
        dock.raise_()
        if not self.legacy and was_hidden and dock is self.run_dock:
            height = max(240, min(420, round(w.height() * .35)))
            w.resizeDocks([dock], [height], Qt.Orientation.Vertical)
        if not self.legacy and key == "statement" and not dock.isFloating():
            w.resizeDocks([dock], [370], Qt.Orientation.Horizontal)
        self.sync_actions()

    def toggle(self, key, checked):
        if self.modern and key == 'statement':
            self.pages.setCurrentIndex(1 if checked else 0)
            return
        if self.preset == 'sublime' and key in ('input', 'output'):
            if checked: self.show(key)
            return
        if checked:
            self.show(key)
        elif self.legacy:
            self.window.panels["statement" if key == "results" else "terminal" if key == "compile" else key].hide()
        elif key in ("statement", "debug"):
            self.window.panels[key].hide()
        else:
            self.run_dock.hide()

    def sync_actions(self, *_):
        if not self.view_actions or self._changing:
            return
        for key, action in self.view_actions.items():
            if self.modern and key == 'statement':
                checked = self.pages.currentIndex() == 1
            elif self.preset == 'sublime' and key in ('input', 'output'):
                group = self.window.tabs.group_for(self.contents[key])
                checked = self.pages.currentIndex() == 0 and group is not None and group.currentWidget() is self.contents[key]
            elif self.legacy:
                target = "statement" if key == "results" else "terminal" if key == "compile" else key
                checked = not self.window.panels[target].isHidden()
            elif key in ("statement", "debug"):
                checked = not self.window.panels[key].isHidden()
            else:
                page = {"input": self.io, "output": self.io, "compile": self.compilation,
                        "results": self.window.problem_widget.results_page, "terminal": self.contents["terminal"]}[key]
                checked = not self.run_dock.isHidden() and self.run_tabs.currentWidget() is page
            action.setChecked(checked)

    def toggle_focus(self, enabled):
        if not enabled:
            self.leave_focus()
            return
        if self.modern:
            self.pages.setCurrentIndex(0)
        self.focus_state = self.window.saveState(self.VERSION)
        for dock in [self.window.files_dock, self.run_dock, *self.window.panels.values()]:
            dock.hide()
        self.window.panel_bar.hide()
        if self.modern:
            self.window.tabs.focus_region(True)
        self.window.editor.setFocus()

    def leave_focus(self):
        if self.focus_state is not None:
            self.window.restoreState(self.focus_state, self.VERSION)
            self.window.tabs.focus_region(False)
            self.focus_state = None
            self.window.panel_bar.setVisible(self.legacy)
        if hasattr(self, "focus_action"):
            self.focus_action.setChecked(False)

    def reset(self):
        name = self.preset or "legacy"
        self.leave_focus()
        self.states.pop(name, None)
        self.window.tabs.saved.pop(name if self.modern else 'single', None)
        self.preset = None
        self.set_preset(name, remember=False)

    def restore(self, settings):
        self.states = {}
        try:
            saved = json.loads(settings.value('workspace/document-layouts', '{}'))
            if isinstance(saved, dict):
                self.window.tabs.saved = {k: v for k, v in saved.items() if k in ('sublime', 'free') and isinstance(v, dict)}
        except (ValueError, TypeError):
            pass
        old = settings.value("window/state", QByteArray())
        if old and not settings.contains("workspace/legacy-v2-backup"):
            settings.setValue("workspace/legacy-v2-backup", old)
        self.legacy_state = settings.value("workspace/legacy-v2-backup", QByteArray())
        for key in self.PRESETS:
            value = settings.value("workspace/" + key + "/state", QByteArray())
            if isinstance(value, QByteArray) and value:
                self.states[key] = value
        fresh = not settings.contains('workspace/mode') and not settings.contains('window/state')
        self.docked_preset = settings.value("workspace/docked_preset", "free" if fresh else "code")
        if self.docked_preset not in ("code", "solve", "author", "sublime", "free"):
            self.docked_preset = "code"
        name = self.docked_preset if settings.value("workspace/mode", "docked" if fresh else "floating") == "docked" else "legacy"
        self.preset = None
        self.set_preset(name, remember=False)
        if name == "legacy" and name not in self.states:
            state = settings.value("workspace/legacy-v2-backup", QByteArray())
            if state:
                self.window.restoreState(state, 2)
        if self.legacy:
            self.window.files_dock.hide()

    def save(self, settings):
        self.pages.setCurrentIndex(0)
        self.leave_focus()
        self.remember()
        settings.setValue("workspace/version", self.VERSION)
        settings.setValue("workspace/preset", self.preset)
        settings.setValue("workspace/mode", "floating" if self.legacy else "docked")
        settings.setValue("workspace/docked_preset", self.docked_preset)
        self.window.tabs.saved[self.window.tabs.mode] = self.window.tabs.snapshot()
        settings.setValue('workspace/document-layouts', json.dumps({k: v for k, v in self.window.tabs.saved.items() if k in ('sublime', 'free')}))
        for key, value in self.states.items():
            settings.setValue("workspace/" + key + "/state", value)
