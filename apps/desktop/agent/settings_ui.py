"""Native connection, team and pet preferences with no automatic API calls."""
from ..ui_config import ui_caption, ui_text, ui_value
from copy import deepcopy
import json
from pathlib import Path
import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton,
    QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget, QMenu,
)

from .profiles import PRESETS, GROQ_MODEL, GROQ_MODELS, is_groq, validate_profile
from .network import Transport


from ..window_controls import AppDialog as QDialog


def note(text):
    label = QLabel(ui_text(text))
    label.setWordWrap(True)
    label.setObjectName("readerCaption")
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def button(text, callback, layout):
    widget = QPushButton(ui_text(text))
    widget.clicked.connect(callback)
    layout.addWidget(widget)
    return widget


def read_groups(settings):
    try:
        data = json.loads(settings.value("gam/groups", "[]"))
        if isinstance(data, list):
            return [g for g in data if isinstance(g, dict) and isinstance(g.get("id"), str)
                    and isinstance(g.get("name"), str) and isinstance(g.get("members"), list)]
    except (ValueError, TypeError):
        pass
    return []


class ProfileDialog(QDialog):
    def __init__(self, store, profile=None, parent=None):
        super().__init__(parent)
        self.store = store
        self.original = deepcopy(profile or {})
        self.request = None
        self.models_request=None;self.models_signature=None
        self.transport = Transport(self)
        self.saved = None
        self.setWindowTitle(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('agent.settings_ui.ProfileDialog.__init__.resize.1.0'), ui_value('agent.settings_ui.ProfileDialog.__init__.resize.1.1'))
        root = QVBoxLayout(self)
        root.setContentsMargins(ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.1.0'), ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.1.1'), ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.1.2'), ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.1.3'))
        root.setSpacing(ui_value('agent.settings_ui.ProfileDialog.__init__.setSpacing.1.0'))
        root.addWidget(note("Dùng khóa API của bạn hoặc server local. Thêm model không cần cài lại MagIDE."))
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        form_page = QWidget(); form = QFormLayout(form_page)
        scroll.setWidget(form_page)
        form.setVerticalSpacing(ui_value('agent.settings_ui.ProfileDialog.__init__.setVerticalSpacing.1.0'))
        root.addWidget(scroll, 1)
        self.name = QLineEdit(self.original.get("name", ""))
        self.name.setMaxLength(80)
        self.preset = QComboBox()
        for identity, (label, _) in PRESETS.items():
            self.preset.addItem(label, identity)
        self.endpoint = QLineEdit(self.original.get("endpoint", PRESETS["openai"][1]))
        self.endpoint.setPlaceholderText(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.setPlaceholderText.1.0')))
        self.model = QLineEdit(self.original.get("model", ""))
        self.model.setPlaceholderText(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.setPlaceholderText.2.0')))
        self.models_button=QPushButton(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QPushButton.1.0')));self.models_button.clicked.connect(self.load_models)
        model_row=QWidget();model_layout=QHBoxLayout(model_row);model_layout.setContentsMargins(ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.2.0'),ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.2.1'),ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.2.2'),ui_value('agent.settings_ui.ProfileDialog.__init__.setContentsMargins.2.3'))
        model_layout.addWidget(self.model,1);model_layout.addWidget(self.models_button)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(ui_text("Đã lưu khóa · để trống để giữ" if self.original.get("credential_ref") else "API key · local có thể để trống"))
        self.clear_key = QCheckBox(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QCheckBox.1.0')))
        self.clear_key.setVisible(bool(self.original.get("credential_ref")))
        self.enabled = QCheckBox(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QCheckBox.2.0')))
        self.enabled.setChecked(self.original.get("enabled", True))
        self.stream = QCheckBox(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QCheckBox.3.0')))
        self.stream.setChecked(self.original.get("stream", True))
        self.tools = QCheckBox(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QCheckBox.4.0')))
        self.tools.setChecked(self.original.get("tools", True))
        self.timeout = QSpinBox(); self.timeout.setRange(5, 600); self.timeout.setSuffix(" giây")
        self.timeout.setValue(self.original.get("timeout", 90))
        self.tokens = QSpinBox(); self.tokens.setRange(64, 32768); self.tokens.setValue(self.original.get("max_tokens", 4096))
        self.token_parameter = QComboBox()
        self.token_parameter.addItems(["max_completion_tokens", "max_tokens"])
        self.token_parameter.setCurrentText(self.original.get("token_parameter", "max_completion_tokens"))
        for label, widget in [("Tên AI", self.name), ("Kiểu kết nối", self.preset), ("Endpoint gốc", self.endpoint),
                              ("Model", model_row), ("Khóa API", self.key), ("", self.clear_key),
                              ("Timeout mỗi request", self.timeout), ("Giới hạn token đầu ra", self.tokens),
                              ("Tên tham số giới hạn · API tương thích", self.token_parameter),
                              ("", self.stream), ("", self.tools), ("", self.enabled)]:
            form.addRow(ui_text(label), ui_text(widget))
        adapter = self.original.get("adapter")
        self.preset.setCurrentIndex(self.preset.findData(adapter if adapter in ("ollama", "responses", "anthropic") else "groq" if is_groq(self.original) else "custom" if self.original else "groq"))
        self.last_preset=self.preset.currentData()
        self.preset.currentIndexChanged.connect(self.use_preset)
        from PySide6.QtWidgets import QCompleter
        self.model.setCompleter(QCompleter(GROQ_MODELS,self.model))
        if not self.original:self.use_preset()
        self.groq_help=note("Groq: nhập API key ở đây hoặc đặt GROQ_API_KEY. GPT-OSS 120B dùng mặc định cho Agent; có thể chọn 20B để ưu tiên tốc độ. Không có khóa dùng chung đi kèm app.")
        root.addWidget(self.groq_help)
        docs=QPushButton(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QPushButton.2.0')))
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        docs.clicked.connect(lambda:QDesktopServices.openUrl(QUrl("https://console.groq.com/keys")));root.addWidget(docs)
        root.addWidget(note("Có Chat Completions, Responses, Claude Messages và Ollama. Bật native tool khi model hỗ trợ; bước kiểm tra sẽ yêu cầu một tool vô hại. Đổi endpoint cần nhập lại khóa."))
        root.addWidget(note("Khóa lưu qua Credential Manager hoặc mã hóa DPAPI. Nếu cả hai không dùng được, app báo rõ khóa chỉ giữ trong phiên."))
        self.message = note("Chưa kiểm tra kết nối. Lưu cấu hình không tự gửi dữ liệu.")
        root.addWidget(self.message)
        self.target_hint=note("");root.addWidget(self.target_hint)
        self.endpoint.textChanged.connect(self.update_target);self.model.textChanged.connect(self.update_target)
        self.update_target()
        self.test_button = QPushButton(ui_text(ui_value('agent.settings_ui.ProfileDialog.__init__.QPushButton.3.0')))
        self.test_button.clicked.connect(self.test)
        root.addWidget(self.test_button)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(ui_value('agent.settings_ui.ProfileDialog.__init__.setText.1.0'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(ui_value('agent.settings_ui.ProfileDialog.__init__.setText.2.0'))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self.finished.connect(self.cancel_test)

    def use_preset(self):
        identity = self.preset.currentData()
        if identity != "custom":
            self.endpoint.setText(ui_caption(self.endpoint, PRESETS[identity][1]))
        self.token_parameter.setCurrentText("max_completion_tokens" if identity in ("openai","groq") else "max_tokens")
        if identity=="groq":
            if not self.name.text():self.name.setText(ui_caption(self.name, ui_value('agent.settings_ui.ProfileDialog.use_preset.setText.2.0')))
            if not self.model.text() or self.last_preset!="groq":self.model.setText(ui_caption(self.model, GROQ_MODEL))
            self.tokens.setValue(max(8192,self.tokens.value()))
        self.last_preset=identity

    def update_target(self):
        try:
            from .protocol import encode
            profile=self.values(for_models=True);endpoint,_,_=encode(profile,[])
            self.target_hint.setText(ui_caption(self.target_hint, "URL yêu cầu: "+endpoint if is_groq(profile) else ""))
            self.models_button.setEnabled(is_groq(profile))
        except ValueError as error:
            self.target_hint.setText(ui_caption(self.target_hint, str(error)));self.models_button.setEnabled(False)

    def load_models(self):
        if self.models_request:
            request=self.models_request;self.models_request=None;request.cancel();return
        try:
            profile=self.values(for_models=True);key=self.secret(profile)
            if not is_groq(profile):raise ValueError("Chọn preset Groq để lấy danh sách model.")
            if not key:raise ValueError("Nhập Groq API key hoặc đặt GROQ_API_KEY trước khi lấy danh sách model.")
            if self.request:self.cancel_test()
            self.models_signature=(profile["endpoint"],key)
            self.models_request=self.transport.models(profile,key)
            self.models_request.completed.connect(self.models_loaded);self.models_request.failed.connect(self.models_failed)
            self.models_button.setText(ui_caption(self.models_button, ui_value('agent.settings_ui.ProfileDialog.load_models.setText.1.0')))
            self.message.setText(ui_caption(self.message, ui_value('agent.settings_ui.ProfileDialog.load_models.setText.2.0')))
        except (ValueError,OSError) as error:self.message.setText(ui_caption(self.message, str(error)))

    def models_loaded(self,models):
        self.models_request=None;self.models_button.setText(ui_caption(self.models_button, ui_value('agent.settings_ui.ProfileDialog.models_loaded.setText.1.0')))
        try:
            profile=self.values(for_models=True)
            if self.models_signature!=(profile["endpoint"],self.secret(profile)):raise ValueError("Cấu hình đã đổi; lấy lại danh sách model nhé.")
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)));return
        self.models_menu=QMenu(ui_text(self))
        self.models_menu.setMaximumHeight(ui_value('agent.settings_ui.ProfileDialog.models_loaded.setMaximumHeight.1.0'))
        for model in models:self.models_menu.addAction(ui_text(model),ui_text(lambda checked=False,m=model:self.model.setText(ui_caption(self.model, m))))
        self.models_menu.popup(self.models_button.mapToGlobal(self.models_button.rect().bottomLeft()))
        self.message.setText(ui_caption(self.message, f"Đã nhận {len(models)} model từ Groq. Chọn model chat bạn muốn rồi Kiểm tra kết nối."))

    def models_failed(self,message):
        self.models_request=None;self.models_button.setText(ui_caption(self.models_button, ui_value('agent.settings_ui.ProfileDialog.models_failed.setText.1.0')));self.message.setText(ui_caption(self.message, message))

    def values(self, *, for_models=False):
        reference = self.original.get("credential_ref", "") if self.endpoint.text().strip().rstrip("/") == self.original.get("endpoint") else ""
        return validate_profile(dict(id=self.original.get("id", ""), name=self.name.text(),
                                     adapter=self.preset.currentData() if self.preset.currentData() in ("ollama", "responses", "anthropic") else "openai",
                                     endpoint=self.endpoint.text(), model=self.model.text() or (GROQ_MODEL if for_models else ""),
                                     credential_ref=reference,
                                     timeout=self.timeout.value(), max_tokens=self.tokens.value(),
                                     token_parameter=self.token_parameter.currentText(),
                                     tools=self.tools.isChecked(),
                                     stream=self.stream.isChecked(), enabled=self.enabled.isChecked()))

    def secret(self, profile):
        if self.clear_key.isChecked():
            return ""
        if self.key.text():
            return self.key.text().strip()
        if profile["endpoint"] == self.original.get("endpoint"):
            return self.store.key_for(profile)
        if is_groq(profile):return self.store.key_for(dict(profile,credential_ref=""))
        return ""

    def test(self):
        if self.request:
            self.cancel_test()
            return
        try:
            if self.models_request:self.cancel_test()
            profile = self.values()
            if is_groq(profile) and not self.secret(profile):raise ValueError("Nhập Groq API key hoặc đặt GROQ_API_KEY trước khi kiểm tra.")
            profile["max_tokens"] = 512
            profile["timeout"] = min(profile["timeout"], 30)
            probe = [dict(name="magide_probe", description="Harmless connection capability probe; call with no arguments.", parameters=dict(type="object", properties={}, required=[], additionalProperties=False))] if profile["tools"] else []
            self.request = self.transport.start(profile, self.secret(profile), [dict(role="user", content="Call magide_probe with no arguments." if probe else "Reply only OK.")], tools=probe)
            current = self.request
            def success(_text, usage):
                capability = " · native tool đã xác nhận" if current.tool_calls and current.tool_calls[0]["name"] == "magide_probe" else " · model không gọi tool trong probe" if probe else ""
                self.test_done("Kết nối chat/stream thành công" + capability + (" · Usage: " + json.dumps(usage) if usage else ""))
            self.request.completed.connect(success)
            self.request.failed.connect(self.test_done)
            self.test_button.setText(ui_caption(self.test_button, ui_value('agent.settings_ui.ProfileDialog.test.setText.1.0')))
            self.message.setText(ui_caption(self.message, ui_value('agent.settings_ui.ProfileDialog.test.setText.2.0')))
        except (ValueError, OSError) as error:
            self.message.setText(ui_caption(self.message, str(error)))

    def test_done(self, message):
        self.message.setText(ui_caption(self.message, message))
        self.request = None
        self.test_button.setText(ui_caption(self.test_button, ui_value('agent.settings_ui.ProfileDialog.test_done.setText.2.0')))

    def cancel_test(self, *_):
        request, self.request = self.request, None
        if request:
            request.cancel()
        models,self.models_request=self.models_request,None
        if models:models.cancel()

    def accept(self):
        try:
            profile = self.values()
            secret = "" if self.clear_key.isChecked() else self.key.text().strip() if self.key.text() else None
            self.saved = self.store.save(profile, secret)
        except (ValueError, OSError) as error:
            self.message.setText(ui_caption(self.message, str(error)))
            return
        super().accept()


class GamSettingsDialog(QDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent or controller.window)
        self.controller = controller
        self.store = controller.store
        self.groups = read_groups(self.store.settings)
        self.loading = False
        self.setWindowTitle(ui_text(ui_value('agent.settings_ui.GamSettingsDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('agent.settings_ui.GamSettingsDialog.__init__.resize.1.0'), ui_value('agent.settings_ui.GamSettingsDialog.__init__.resize.1.1'))
        self.setMinimumSize(ui_value('agent.settings_ui.GamSettingsDialog.__init__.setMinimumSize.1.0'), ui_value('agent.settings_ui.GamSettingsDialog.__init__.setMinimumSize.1.1'))
        root = QVBoxLayout(self)
        root.setContentsMargins(ui_value('agent.settings_ui.GamSettingsDialog.__init__.setContentsMargins.1.0'), ui_value('agent.settings_ui.GamSettingsDialog.__init__.setContentsMargins.1.1'), ui_value('agent.settings_ui.GamSettingsDialog.__init__.setContentsMargins.1.2'), ui_value('agent.settings_ui.GamSettingsDialog.__init__.setContentsMargins.1.3'))
        self.pages = QTabWidget()
        root.addWidget(self.pages, 1)
        self.connections_page()
        self.groups_page()
        self.pet_page()
        self.message = note("Các thay đổi AI/nhóm được lưu bằng nút tương ứng. Khóa không nằm trong cấu hình export.")
        root.addWidget(self.message)
        row = QHBoxLayout(); row.addStretch()
        button("Đóng", self.accept, row)
        root.addLayout(row)
        self.refresh_profiles()
        self.refresh_groups()

    def connections_page(self):
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setSpacing(ui_value('agent.settings_ui.GamSettingsDialog.connections_page.setSpacing.1.0'))
        layout.addWidget(note("Thêm nhiều model của cùng nhà cung cấp hoặc nhiều dịch vụ. Chỉ các AI được chọn trong chat/nhóm mới nhận ngữ cảnh."))
        self.profiles_list = QListWidget()
        self.profiles_list.itemDoubleClicked.connect(lambda _: self.edit_profile())
        layout.addWidget(self.profiles_list, 1)
        row = QHBoxLayout()
        for text, callback in [("Thêm AI", self.add_profile), ("Sửa", self.edit_profile), ("Nhân bản", self.duplicate_profile),
                               ("Bật / tắt", self.toggle_profile), ("Xóa", self.remove_profile)]:
            button(text, callback, row)
        layout.addLayout(row)
        row = QHBoxLayout()
        button("Nhập cấu hình…", self.import_profiles, row)
        button("Xuất cấu hình không khóa…", self.export_profiles, row)
        row.addStretch()
        layout.addLayout(row)
        advanced_toggle = QPushButton(ui_text(ui_value('agent.settings_ui.GamSettingsDialog.connections_page.QPushButton.1.0'))); advanced_toggle.setCheckable(True)
        layout.addWidget(advanced_toggle)
        advanced = QWidget(); advanced_form = QFormLayout(advanced); advanced.hide()
        for key, label, default, low, high in [("max_tool_turns", "Số công cụ tối đa mỗi AI", 8, 1, 24),
                                                ("max_requests", "Trần request cả tác vụ", 12, 1, 64),
                                                ("task_timeout", "Timeout tác vụ một AI (giây)", 300, 15, 900)]:
            field = QSpinBox(); field.setRange(low, high); field.setValue(int(self.controller.pref(key, default)))
            field.valueChanged.connect(lambda value, k=key: self.controller.set_pref(k, value)); advanced_form.addRow(ui_text(label), ui_text(field))
        advanced_toggle.toggled.connect(advanced.setVisible); layout.addWidget(advanced)
        self.pages.addTab(ui_text(page), ui_text(ui_value('agent.settings_ui.GamSettingsDialog.connections_page.addTab.1.1')))

    def refresh_profiles(self):
        self.profiles_list.clear()
        for profile in self.store.profiles:
            self.profiles_list.addItem(f"{'●' if profile['enabled'] else '○'}  {profile['name']}    ·    {profile['model']}\n     {profile['adapter']} · {profile['endpoint']}")
        self.rebuild_members()

    def selected_profile(self):
        index = self.profiles_list.currentRow()
        return self.store.profiles[index] if 0 <= index < len(self.store.profiles) else None

    def add_profile(self):
        dialog=ProfileDialog(self.store,parent=self)
        if dialog.exec():
            self.refresh_profiles()
            self.controller.refresh_choices()
            if dialog.saved:self.controller.chat.choice.setCurrentIndex(self.controller.chat.choice.findData("ai:"+dialog.saved["id"]))
            if self.store.secrets.notice: self.message.setText(ui_caption(self.message, self.store.secrets.notice))

    def edit_profile(self):
        profile = self.selected_profile()
        if profile and ProfileDialog(self.store, profile, self).exec():
            self.refresh_profiles()
            self.controller.refresh_choices()
            if self.store.secrets.notice: self.message.setText(ui_caption(self.message, self.store.secrets.notice))

    def duplicate_profile(self):
        profile = self.selected_profile()
        if profile:
            value = dict(profile, id=uuid.uuid4().hex, name=profile["name"] + " · bản sao")
            if ProfileDialog(self.store, value, self).exec():
                self.refresh_profiles()
                self.controller.refresh_choices()

    def toggle_profile(self):
        profile = self.selected_profile()
        if profile:
            self.store.save(dict(profile, enabled=not profile["enabled"]))
            self.refresh_profiles()
            self.controller.refresh_choices()

    def remove_profile(self):
        profile = self.selected_profile()
        if profile and QMessageBox.question(self, "Xóa kết nối", "Xóa cấu hình " + profile["name"] + "? Lịch sử hội thoại vẫn được giữ.") == QMessageBox.StandardButton.Yes:
            self.store.remove(profile["id"])
            self.refresh_profiles()
            self.controller.refresh_choices()

    def import_profiles(self):
        path, _ = QFileDialog.getOpenFileName(self, "Nhập AI", "", "JSON (*.json)")
        if path:
            try:
                if Path(path).stat().st_size > 1024 * 1024:
                    raise ValueError("File cấu hình vượt 1 MiB.")
                self.store.import_data(json.loads(Path(path).read_text(encoding="utf-8-sig")))
                self.refresh_profiles(); self.controller.refresh_choices()
                self.message.setText(ui_caption(self.message, ui_value('agent.settings_ui.GamSettingsDialog.import_profiles.setText.1.0')))
            except (ValueError, TypeError, OSError) as error:
                self.message.setText(ui_caption(self.message, str(error)))

    def export_profiles(self):
        path, _ = QFileDialog.getSaveFileName(self, "Xuất cấu hình AI không khóa", "magide-ai.json", "JSON (*.json)")
        if path:
            try:
                from ..problem_ui import atomic_write
                atomic_write(path, json.dumps(self.store.export_data(), ensure_ascii=False, indent=2).encode("utf-8"))
            except OSError as error:
                self.message.setText(ui_caption(self.message, str(error)))

    def groups_page(self):
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setSpacing(ui_value('agent.settings_ui.GamSettingsDialog.groups_page.setSpacing.1.0'))
        top = QHBoxLayout(); self.group_choice = QComboBox()
        self.group_choice.currentIndexChanged.connect(self.load_group)
        top.addWidget(self.group_choice, 1)
        button("Nhóm mới", self.new_group, top)
        button("Xóa nhóm", self.delete_group, top)
        layout.addLayout(top)
        form = QFormLayout(); form.setVerticalSpacing(ui_value('agent.settings_ui.GamSettingsDialog.groups_page.setVerticalSpacing.1.0'))
        self.group_name = QLineEdit()
        self.mode = QComboBox()
        self.mode.addItem("Hỏi nhiều AI rồi tổng hợp", "compare")
        self.mode.addItem("Phân vai theo thứ tự bên dưới", "roles")
        self.synthesis = QComboBox()
        self.parallel = QSpinBox(); self.parallel.setRange(1, 4); self.parallel.setValue(2)
        self.total_timeout = QSpinBox(); self.total_timeout.setRange(15, 900); self.total_timeout.setValue(300); self.total_timeout.setSuffix(" giây")
        self.max_requests = QSpinBox(); self.max_requests.setRange(1, 64); self.max_requests.setValue(12)
        self.max_tool_turns = QSpinBox(); self.max_tool_turns.setRange(1, 24); self.max_tool_turns.setValue(8)
        for label, field in [("Tên nhóm", self.group_name), ("Chế độ", self.mode), ("AI tổng hợp", self.synthesis),
                             ("Request đồng thời tối đa", self.parallel), ("Trần request gồm cả thử lại/tổng hợp", self.max_requests),
                             ("Số công cụ tối đa mỗi AI", self.max_tool_turns), ("Timeout toàn lượt", self.total_timeout)]:
            form.addRow(ui_text(label), ui_text(field))
        layout.addLayout(form)
        layout.addWidget(note("Chọn AI và vai trò. Chế độ phân vai chạy từ trên xuống; mỗi AI nhận kết quả bước trước. Tổng hợp nhận các phản hồi hoàn tất. Quyền dữ liệu vẫn theo các mục bạn đính kèm ở chat."))
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        self.members_host = QWidget(); self.members_layout = QVBoxLayout(self.members_host)
        scroll.setWidget(self.members_host); layout.addWidget(scroll, 1)
        self.member_rows = []
        row = QHBoxLayout()
        button("Lưu nhóm", self.save_group, row)
        button("Mẫu Code", lambda: self.template_group(False), row)
        button("Mẫu Giáo viên", lambda: self.template_group(True), row)
        row.addStretch(); layout.addLayout(row)
        self.pages.addTab(ui_text(page), ui_text(ui_value('agent.settings_ui.GamSettingsDialog.groups_page.addTab.1.1')))

    def rebuild_members(self, group=None):
        if not hasattr(self, "members_layout"):
            return
        while self.members_layout.count():
            item = self.members_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        selected = {m[0]: m[1] for m in (group or {}).get("members", []) if isinstance(m, list) and len(m) == 2}
        self.member_rows = []
        self.synthesis.clear(); self.synthesis.addItem("Chỉ so sánh · không gọi tổng hợp", "")
        ordered = sorted(self.store.profiles, key=lambda p: list(selected).index(p["id"]) if p["id"] in selected else len(selected))
        for profile in ordered:
            widget = QWidget(); row = QHBoxLayout(widget); row.setContentsMargins(ui_value('agent.settings_ui.GamSettingsDialog.rebuild_members.setContentsMargins.1.0'), ui_value('agent.settings_ui.GamSettingsDialog.rebuild_members.setContentsMargins.1.1'), ui_value('agent.settings_ui.GamSettingsDialog.rebuild_members.setContentsMargins.1.2'), ui_value('agent.settings_ui.GamSettingsDialog.rebuild_members.setContentsMargins.1.3'))
            check = QCheckBox(ui_text(profile["name"] + (" · đang tắt" if not profile["enabled"] else "")))
            check.setChecked(profile["id"] in selected)
            role = QComboBox()
            for text, key in [("Trả lời độc lập", "answer"), ("Lập hướng / rà yêu cầu", "plan"), ("Viết code / soạn đề", "write"), ("Phản biện / rà biên", "review")]:
                role.addItem(text, key)
            role.setCurrentIndex(max(0, role.findData(selected.get(profile["id"], "answer"))))
            row.addWidget(check, 1); row.addWidget(role)
            self.members_layout.addWidget(widget)
            self.member_rows.append((profile["id"], check, role))
            self.synthesis.addItem(profile["name"], profile["id"])
        self.members_layout.addStretch()
        self.synthesis.setCurrentIndex(max(0, self.synthesis.findData((group or {}).get("synthesizer", ""))))

    def refresh_groups(self):
        self.group_choice.blockSignals(True)
        self.group_choice.clear(); self.group_choice.addItem("Tạo nhóm mới", "")
        for group in self.groups: self.group_choice.addItem(group["name"], group["id"])
        self.group_choice.blockSignals(False)
        self.load_group()

    def load_group(self):
        group = next((g for g in self.groups if g["id"] == self.group_choice.currentData()), {})
        self.group_name.setText(ui_caption(self.group_name, group.get("name", "")))
        self.mode.setCurrentIndex(max(0, self.mode.findData(group.get("mode", "compare"))))
        self.parallel.setValue(group.get("parallel", 2)); self.total_timeout.setValue(group.get("timeout", 300))
        self.max_requests.setValue(group.get("max_requests", 12))
        self.max_tool_turns.setValue(group.get("max_tool_turns", 8))
        self.rebuild_members(group)

    def new_group(self):
        self.group_choice.setCurrentIndex(0)
        self.load_group()
        self.group_name.setFocus()

    def save_group(self):
        members = [[identity, role.currentData()] for identity, check, role in self.member_rows if check.isChecked()]
        if not self.group_name.text().strip() or not members:
            self.message.setText(ui_caption(self.message, ui_value('agent.settings_ui.GamSettingsDialog.save_group.setText.2.0'))); return
        group = dict(id=self.group_choice.currentData() or uuid.uuid4().hex, name=self.group_name.text().strip(),
                     members=members, mode=self.mode.currentData(), synthesizer=self.synthesis.currentData(),
                     parallel=self.parallel.value(), timeout=self.total_timeout.value(), max_requests=self.max_requests.value(),
                     max_tool_turns=self.max_tool_turns.value())
        self.groups = [g for g in self.groups if g["id"] != group["id"]] + [group]
        self.persist_groups(); self.refresh_groups()
        self.group_choice.setCurrentIndex(self.group_choice.findData(group["id"]))
        self.message.setText(ui_caption(self.message, ui_value('agent.settings_ui.GamSettingsDialog.save_group.setText.1.0')))

    def delete_group(self):
        identity = self.group_choice.currentData()
        if identity:
            self.groups = [g for g in self.groups if g["id"] != identity]
            self.persist_groups(); self.refresh_groups()

    def persist_groups(self):
        self.store.settings.setValue("gam/groups", json.dumps(self.groups, ensure_ascii=False))
        self.store.settings.sync()
        self.controller.refresh_choices()

    def template_group(self, teacher):
        self.new_group()
        self.group_name.setText(ui_caption(self.group_name, "Giáo viên · soạn đề & rà biên" if teacher else "Code · viết & phản biện"))
        self.mode.setCurrentIndex(self.mode.findData("roles"))
        for index, (_, check, role) in enumerate(self.member_rows):
            check.setChecked(index < 2)
            role.setCurrentIndex(role.findData("write" if index == 0 else "review"))
        if self.synthesis.count() > 1: self.synthesis.setCurrentIndex(1)

    def pet_page(self):
        page = QWidget(); layout = QVBoxLayout(page); layout.setSpacing(ui_value('agent.settings_ui.GamSettingsDialog.pet_page.setSpacing.1.0'))
        layout.addWidget(note("Gam là pet desktop độc lập. Kéo thân để di chuyển, bấm để mở chat. Thu nhóm Công cụ không ảnh hưởng Gam."))
        from .widgets import SKINS
        skins = QComboBox()
        for key, label in SKINS.items(): skins.addItem(label, key)
        skins.setCurrentIndex(max(0, skins.findData(self.store.settings.value("gam/skin", "pixel"))))
        skins.currentIndexChanged.connect(lambda: self.controller.set_pref("skin", skins.currentData()))
        skin_form = QFormLayout(); skin_form.addRow(ui_text(ui_value('agent.settings_ui.GamSettingsDialog.pet_page.addRow.1.0')), ui_text(skins)); layout.addLayout(skin_form)
        layout.addWidget(note("Cả ba kiểu có animation riêng. Mây bay quanh bò ở cả lúc nghỉ và làm việc; Giảm chuyển động giữ mây đứng yên."))
        for key, label, default in [("visible", "Hiện Gam", True), ("always_on_top", "Luôn nổi trên cửa sổ khác", True),
                                     ("show_minimized", "Vẫn hiện khi thu nhỏ MagIDE", True),
                                     ("reduced_motion", "Giảm chuyển động", False),
                                     ("save_history", "Lưu hội thoại cục bộ trên máy này", True)]:
            check = QCheckBox(ui_text(label)); check.setChecked(self.controller.pref(key, default))
            check.toggled.connect(lambda value, k=key: self.controller.set_pref(k, value))
            layout.addWidget(check)
        self.stationary_check=QCheckBox(ui_text(ui_value('agent.settings_ui.GamSettingsDialog.pet_page.QCheckBox.1.0')))
        self.stationary_check.setChecked(not self.controller.pref("wander",True))
        self.stationary_check.toggled.connect(lambda checked:self.controller.set_pref("wander",not checked))
        self.controller.stationary_changed.connect(self.sync_stationary)
        layout.addWidget(self.stationary_check)
        layout.addWidget(note("Khi đi: Gam ở cạnh dưới, cụng hai cạnh bên, leo khoảng 1/2–2/3 màn hình rồi trượt xuống và nảy nhẹ. Khi đang leo/rơi mà chọn đứng yên, Gam xuống đất trước."))
        speed=QSpinBox();speed.setRange(20,180);speed.setValue(int(self.controller.pref("speed",62)));speed.setSuffix(" px/giây")
        speed.valueChanged.connect(lambda value:self.controller.set_pref("speed",value))
        speed_form=QFormLayout();speed_form.addRow(ui_text(ui_value('agent.settings_ui.GamSettingsDialog.pet_page.addRow.2.0')),ui_text(speed));layout.addLayout(speed_form)
        form = QFormLayout(); size = QSpinBox(); size.setRange(64, 160); size.setValue(int(self.store.settings.value("gam/size", 120))); size.setSuffix(" px")
        size.valueChanged.connect(lambda value: self.controller.set_pref("size", value))
        form.addRow(ui_text(ui_value('agent.settings_ui.GamSettingsDialog.pet_page.addRow.3.0')), ui_text(size)); layout.addLayout(form)
        button("Đưa Gam về màn hình chính", self.controller.reset_position, layout)
        button("Xóa lịch sử hội thoại đã lưu", self.controller.clear_history, layout)
        layout.addStretch()
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(page)
        self.pages.addTab(ui_text(scroll), ui_text(ui_value('agent.settings_ui.GamSettingsDialog.pet_page.addTab.1.1')))

    def sync_stationary(self,checked):
        previous=self.stationary_check.blockSignals(True)
        self.stationary_check.setChecked(checked);self.stationary_check.blockSignals(previous)
