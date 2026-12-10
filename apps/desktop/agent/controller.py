"""Gam lifetime, opt-in context, durable local chat and reviewable editor actions."""
from ..ui_config import ui_caption, ui_text, ui_value
from copy import deepcopy
import html
import json
from pathlib import Path
import time
import uuid

from PySide6.QtCore import QEvent, QObject, QPoint, QSettings, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QListWidget, QMessageBox,
    QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from .bridge import ReviewDialog, apply_source, build_context, generator_settings, proposal
from .engine import AgentEngine
from .profiles import ProfileStore, SecretStore, is_groq
from .settings_ui import GamSettingsDialog, ProfileDialog, read_groups
from .widgets import ChatWindow, PetWindow, clamp_position, message_html
from .tools import ToolDispatcher
from ..problem_editor import ProblemEditor
from ..problem_ui import atomic_write
from ..theme_tokens import events


from ..window_controls import AppDialog as QDialog


class GamController(QObject):
    stationary_changed=Signal(bool)
    def __init__(self, window, *, settings=None, memory=False):
        super().__init__(window)
        self.window = window
        self.store = ProfileStore(settings, SecretStore(memory=memory),environ={} if memory else None)
        self.store.ensure_default()
        self.dispatcher = ToolDispatcher(self)
        self.engine = AgentEngine(self.store, self, dispatcher=self.dispatcher)
        self.pet = PetWindow()
        self.chat = ChatWindow()
        self.closed = False
        self.started = False
        self.sessions = []
        self.session = self.empty_session()
        self.snapshot = None
        self.run_snapshots = {}
        self.last_execution = None
        self.owned_job = None
        self.output_capture = []
        self.follow_offset = None
        self.pending_render = False
        self.memory = memory
        self.history_path = None if memory else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "gam" / "sessions.json"
        self.load_history()
        self.restore_position()
        self.pet.clicked.connect(self.toggle_chat)
        self.pet.moved.connect(self.pet_moved)
        self.pet.preferences_requested.connect(self.configure)
        self.pet.hide_requested.connect(lambda: self.set_pref("visible", False))
        self.pet.reset_requested.connect(self.reset_position)
        self.pet.stationary_changed.connect(lambda checked:self.set_pref("wander",not checked))
        self.chat.sent.connect(self.send)
        self.chat.settings_requested.connect(self.configure)
        self.chat.connect_requested.connect(self.connect_ai)
        self.chat.stop_requested.connect(self.stop)
        self.chat.new_session.connect(self.new_session)
        self.chat.history_requested.connect(self.show_history)
        self.chat.context_requested.connect(self.preview_context)
        self.chat.review_requested.connect(self.review_final)
        self.chat.branches_requested.connect(self.show_branches)
        self.chat.run_requested.connect(self.run_code)
        self.chat.hidden.connect(self.chat_hidden)
        self.chat.header.dragged.connect(self.chat_dragged)
        self.chat.choice.currentIndexChanged.connect(self.choice_changed)
        for key,check in self.chat.contexts.items():
            check.setChecked(self.pref("context_"+key,key in ("document","problem")))
            check.toggled.connect(lambda checked,k=key:self.store.settings.setValue("gam/context_"+k,checked))
        for key,check in [("include_history",self.chat.include_history),("allow_tools",self.chat.allow_tools)]:
            check.setChecked(self.pref(key,True))
            check.toggled.connect(lambda checked,k=key:self.store.settings.setValue("gam/"+k,checked))
        self.engine.changed.connect(self.engine_changed)
        self.engine.finished.connect(self.engine_finished)
        self.dispatcher.review_pending.connect(self.tool_review_pending)
        self.dispatcher.activity.connect(self.notify)
        window.core.job_event.connect(self.core_event)
        window.installEventFilter(self)
        app = QApplication.instance()
        app.screenRemoved.connect(self.recover_placement)
        app.screenAdded.connect(self.recover_placement)
        for screen in app.screens():
            screen.availableGeometryChanged.connect(self.recover_placement)
            screen.logicalDotsPerInchChanged.connect(self.recover_placement)
        events.changed.connect(self.theme_changed)
        self.refresh_choices()
        self.apply_preferences()

    @staticmethod
    def empty_session():
        return dict(id=uuid.uuid4().hex, title="Hội thoại mới", updated=time.time(), entries=[])

    def pref(self, key, default):
        value = self.store.settings.value("gam/" + key, default)
        if isinstance(default, bool):
            return value is True or str(value).lower() == "true"
        return value

    def set_pref(self, key, value):
        self.store.settings.setValue("gam/" + key, value)
        self.store.settings.sync()
        if key == "save_history" and not value:
            self.delete_history_file()
        self.apply_preferences()
        if key == "save_history" and value:
            self.save_history()

    def apply_preferences(self):
        if self.closed: return
        size = max(64, min(160, int(self.pref("size", 120))))
        self.pet.resize(size, size)
        skin = self.pref("skin", "pixel")
        if self.pet.skin != skin:
            self.pet.load_skin(skin)
        if self.pet.frames:self.chat.avatar.setPixmap(self.pet.frames[0].scaled(30,30,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.pet.walk_enabled = self.pref("wander", True)
        self.pet.speed=max(20,min(180,int(self.pref("speed",62))))
        self.pet.motion.paused=not self.pet.walk_enabled
        self.stationary_changed.emit(not self.pet.walk_enabled)
        self.pet.reduced_motion = self.pref("reduced_motion", False)
        self.chat.reduced_motion=self.pet.reduced_motion
        self.pet.timer.setInterval(800 if self.pet.reduced_motion else 40)
        self.pet.render_frame()
        for widget in (self.pet, self.chat):
            was_visible = widget.isVisible()
            flags = widget.windowFlags()
            has_top = bool(flags & Qt.WindowType.WindowStaysOnTopHint)
            top = self.pref("always_on_top", True)
            if has_top != top:
                widget.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, top)
                if was_visible: widget.show()
        if self.started and not self.closed:
            visible = self.pref("visible", True) and (not self.window.isMinimized() or self.pref("show_minimized", True))
            self.pet.setVisible(visible)
            if not visible: self.chat.hide()
        self.pet.chat_open = self.chat.isVisible()

    def eventFilter(self, watched, event):
        if watched is self.window:
            if event.type() == QEvent.Type.Show and not self.started:
                QTimer.singleShot(0, self, self.start)
            elif event.type() == QEvent.Type.WindowStateChange:
                QTimer.singleShot(0, self, self.apply_preferences)
        return False

    def start(self):
        if self.closed:
            return
        self.started = True
        self.apply_preferences()

    def show(self):
        self.set_pref("visible", True)
        self.started = True
        self.apply_preferences()
        self.recover_placement()

    def toggle_chat(self):
        if self.chat.isVisible():
            self.chat.hide()
        else:
            self.show_chat()

    def show_chat(self):
        if self.closed:
            return
        self.show()
        self.pet.chat_open = True
        self.pet.badge = False
        self.position_chat()
        self.chat.show()
        self.chat.raise_(); self.chat.activateWindow(); self.chat.input.setFocus()
        self.render()

    def chat_hidden(self):
        self.pet.chat_open = False

    def restore_position(self):
        try:
            x, y = self.pref("x", None), self.pref("y", None)
            if x is not None and y is not None:
                self.pet.move(clamp_position(QPoint(int(x), int(y)), self.pet.size()))
            else:
                self.reset_position()
            width = max(340, min(900, int(self.pref("chat_width", 410))))
            height = max(360, min(900, int(self.pref("chat_height", 570))))
            self.chat.resize(width, height)
            dx, dy = self.pref("chat_dx", None), self.pref("chat_dy", None)
            if dx is not None and dy is not None:
                self.follow_offset = QPoint(int(dx), int(dy))
        except (ValueError, TypeError):
            self.reset_position()

    def reset_position(self):
        screen = QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.pet.move(area.right() - self.pet.width() - 30, area.bottom() - self.pet.height() - 15)
            self.pet.sync_position()
        self.follow_offset = None
        self.position_chat()

    def position_chat(self):
        if self.chat.isMaximized() or self.chat.isMinimized():
            return
        screen = QApplication.screenAt(self.pet.geometry().center()) or self.pet.screen()
        area = screen.availableGeometry()
        # Adapt to short screens without losing the composer outside availableGeometry.
        self.chat.setMinimumSize(min(340, area.width()), min(360, area.height()))
        self.chat.resize(min(self.chat.width(), area.width()), min(self.chat.height(), area.height()))
        if self.follow_offset is not None:
            position = self.pet.pos() + self.follow_offset
        else:
            left = self.pet.x() + self.pet.width() - self.chat.width()
            top = self.pet.y() - self.chat.height() + 12
            if top < area.top():
                top = self.pet.y() + self.pet.height() - 12
            position = QPoint(left, top)
        self.chat.move(clamp_position(position, self.chat.size(), screen))

    def pet_moved(self):
        if self.chat.isVisible(): self.position_chat()

    def chat_dragged(self):
        self.follow_offset = self.chat.pos() - self.pet.pos()

    def recover_placement(self, *_):
        if self.closed: return
        self.pet.move(clamp_position(self.pet.pos(), self.pet.size()))
        self.pet.sync_position()
        self.position_chat()

    def configure(self, parent=None):
        if isinstance(parent, bool): parent = None
        GamSettingsDialog(self, parent or (self.chat if self.chat.isVisible() else self.window)).exec()

    def connect_ai(self):
        value=self.chat.choice.currentData() or ""
        profile=self.store.find(value[3:]) if value.startswith("ai:") else None
        if profile is None:self.configure();return
        dialog=ProfileDialog(self.store,profile,self.chat)
        if dialog.exec():
            self.refresh_choices();self.render()
            if self.store.secrets.notice:self.notify(self.store.secrets.notice)

    def refresh_choices(self):
        choice = self.chat.choice
        selected = choice.currentData() or self.pref("choice", "")
        choice.blockSignals(True); choice.clear()
        for profile in self.store.profiles:
            if profile["enabled"]:
                choice.addItem("AI · " + profile["name"], "ai:" + profile["id"])
        for group in read_groups(self.store.settings):
            choice.addItem("Nhóm · " + group["name"], "group:" + group["id"])
        choice.setCurrentIndex(max(0, choice.findData(selected)))
        choice.blockSignals(False)
        self.choice_changed()

    def choice_changed(self, *_):
        value = self.chat.choice.currentData() or ""
        self.store.settings.setValue("gam/choice", value)
        if value.startswith("ai:"):
            profile = self.store.find(value[3:])
            self.chat.mode_label.setText(ui_caption(self.chat.mode_label, "Một AI · " + profile["model"] if profile else "Cấu hình AI không còn tồn tại"))
        elif value.startswith("group:"):
            group = next((g for g in read_groups(self.store.settings) if "group:" + g["id"] == value), None)
            if group:
                summary = self.store.find(group.get("synthesizer"))
                label = "Phân vai" if group.get("mode") == "roles" else "Nhiều AI"
                self.chat.mode_label.setText(ui_caption(self.chat.mode_label, f"{label} · {len(group['members'])} thành viên · " + ("tổng hợp: " + summary["name"] if summary else "chỉ so sánh")))
        else:
            self.chat.mode_label.setText(ui_caption(self.chat.mode_label, ui_value('agent.controller.GamController.choice_changed.setText.3.0')))
        selected=self.store.find(value[3:]) if value.startswith("ai:") else None
        missing=bool(selected and is_groq(selected) and not self.store.key_for(selected))
        self.chat.connect_button.setVisible(missing)
        if missing:self.chat.mode_label.setText(ui_caption(self.chat.mode_label, ui_value('agent.controller.GamController.choice_changed.setText.2.0')))

    def current_context(self):
        return build_context(self.window, {key: check.isChecked() for key, check in self.chat.contexts.items()})

    def preview_context(self):
        try:
            context, _ = self.current_context()
        except ValueError as error:
            self.notify(str(error)); return
        dialog = QDialog(self.chat); dialog.setWindowTitle(ui_text(ui_value('agent.controller.GamController.preview_context.setWindowTitle.1.0'))); dialog.resize(ui_value('agent.controller.GamController.preview_context.resize.1.0'), ui_value('agent.controller.GamController.preview_context.resize.1.1'))
        layout = QVBoxLayout(dialog)
        label = QLabel(ui_text("Người nhận: " + self.chat.choice.currentText() + ". Nhóm tổng hợp sẽ chia sẻ phản hồi giữa các thành viên theo chế độ đã chọn."))
        label.setWordWrap(True); layout.addWidget(label)
        view = QPlainTextEdit(); view.setReadOnly(True); view.setPlainText(json.dumps(context, ensure_ascii=False, indent=2))
        if self.chat.include_history.isChecked():
            history = [dict(role=e["role"], content=e["text"]) for e in self.session["entries"][-4:] if e.get("role") in ("user", "assistant")]
            view.appendPlainText("\nLịch sử sẽ gửi:\n" + json.dumps(history, ensure_ascii=False, indent=2))
        layout.addWidget(view, 1)
        close = QPushButton(ui_text(ui_value('agent.controller.GamController.preview_context.QPushButton.1.0'))); close.clicked.connect(dialog.accept); layout.addWidget(close)
        dialog.exec()

    def send(self):
        if self.engine.busy:
            self.notify("Lượt hiện tại đang chạy; bạn có thể dừng riêng từng AI hoặc Dừng tất cả."); return
        prompt = self.chat.input.toPlainText().strip()
        if not prompt: return
        try:
            value = self.chat.choice.currentData() or ""
            context, snapshot = self.current_context()
            history = []
            if self.chat.include_history.isChecked():
                for entry in [item for item in self.session["entries"] if item.get("role") in ("user","assistant")][-8:]:
                    if entry.get("role") in ("user", "assistant"):
                        history.append(dict(role=entry["role"], content=entry["text"]))
            if value.startswith("ai:"):
                run = self.engine.start(prompt, context, [(value[3:], "answer")], history=history,
                                        allow_tools=self.chat.allow_tools.isChecked(), max_tool_turns=int(self.pref("max_tool_turns", 8)),
                                        max_requests=int(self.pref("max_requests", 12)), timeout=int(self.pref("task_timeout", 300)))
            else:
                group = next((g for g in read_groups(self.store.settings) if "group:" + g["id"] == value), None)
                if not group: raise ValueError("Thêm AI hoặc chọn một nhóm trước khi gửi.")
                run = self.engine.start(prompt, context, group["members"], mode=group.get("mode", "compare"),
                                        synthesizer=group.get("synthesizer"), parallel=group.get("parallel", 2),
                                        timeout=group.get("timeout", 300), history=history, max_requests=group.get("max_requests", 12),
                                        max_tool_turns=group.get("max_tool_turns", 8),allow_tools=self.chat.allow_tools.isChecked())
            self.snapshot = snapshot
            self.run_snapshots[run["id"]] = snapshot
            self.dispatcher.bind(run["id"], snapshot)
            if not self.session["entries"]: self.session["title"] = prompt[:70]
            self.session["entries"].append(dict(role="user", text=prompt))
            self.chat.input.clear()
            self.chat.messages.follow_tail=True
            self.chat.progress.setText(ui_caption(self.chat.progress, ui_value('agent.controller.GamController.send.setText.1.0')))
            self.render()
        except (ValueError, OSError, TypeError) as error:
            self.notify(str(error))

    def engine_changed(self, run):
        if self.closed: return
        self.chat.send_button.setEnabled(not self.engine.busy)
        self.chat.stop_button.setEnabled(self.engine.busy or self.owned_job is not None)
        self.chat.stop_button.setVisible(self.engine.busy or self.owned_job is not None)
        self.pet.state = "working" if self.engine.busy else "error" if run["status"] in ("error", "cancelled") else "done"
        branches = run["branches"]
        done = sum(b["status"] == "done" for b in branches)
        failed = sum(b["status"] in ("error", "cancelled", "skipped") for b in branches)
        stage=" · chờ bạn duyệt" if self.dispatcher.pending else " · đang dùng công cụ" if any(b["status"]=="tool_running" for b in branches) else " · đang nhận phản hồi" if self.engine.busy else ""
        self.chat.progress.setText(ui_caption(self.chat.progress, f"{done}/{len(branches)} hoàn tất" + (f" · {failed} lỗi/dừng" if failed else "") +stage))
        self.chat.progress.setToolTip(ui_text(f"Request: {run['request_count']}/{run['max_requests']} · Công cụ tối đa: {run['max_tool_turns']} mỗi nhánh"))
        reviewable=bool(self.dispatcher.pending) or (not self.engine.busy and any(b["status"]=="done" and "```magide-" in b["text"] for b in branches))
        self.chat.review_button.setEnabled(reviewable);self.chat.review_button.setVisible(reviewable)
        details=len(branches)>1 or bool(failed)
        self.chat.details_button.setVisible(details);self.chat.task_actions.setVisible(reviewable or details)
        if not self.pending_render:
            self.pending_render = True
            QTimer.singleShot(60, self, self.render)

    def engine_finished(self, run):
        self.chat.review_button.setText(ui_caption(self.chat.review_button, ui_value('agent.controller.GamController.engine_finished.setText.1.0')))
        branch = next((b for b in run["branches"] if b["id"] == run["final"]), None)
        if branch:
            self.session["entries"].append(dict(role="assistant", text=branch["text"], ai=branch["profile"]["name"],
                                               model=branch["profile"]["model"], run_id=run["id"]))
        else:
            completed = sum(b["status"] == "done" for b in run["branches"])
            errors=[b["profile"]["name"]+": "+b["error"] for b in run["branches"] if b["error"]]
            text=f"Có {completed} phản hồi hoàn tất. Mở Từng AI để đọc hoặc thử lại." if completed else "Chưa nhận được phản hồi hoàn tất."
            if errors:text+="\n"+"\n".join(errors[:3])
            self.session["entries"].append(dict(role="system",text=text))
        # History contains no endpoint credentials and no live editor weak references.
        safe_run = deepcopy(run)
        safe_run.pop("context", None); safe_run.pop("history", None)
        for item in safe_run["branches"]:
            item.pop("messages", None)
            for tool in item.get("tool_log", []):
                if tool["name"] in ("read_context", "read_public_problem", "read_generator_schema"):
                    tool["result"] = dict(ok=tool.get("result", {}).get("ok", False), note="Snapshot/schema không lưu lại trong log công cụ.")
            item["profile"] = {key: item["profile"][key] for key in ("id", "name", "model", "adapter")}
        if safe_run.get("synthesizer"):
            safe_run["synthesizer"] = {key: safe_run["synthesizer"][key] for key in ("id", "name", "model")}
        self.session["entries"].append(dict(role="run", data=safe_run))
        self.dispatcher.finish(run["id"])
        self.run_snapshots={key:self.run_snapshots[key] for key in list(self.run_snapshots)[-8:]}
        self.save_history()
        if not self.chat.isVisible(): self.pet.badge = True
        self.render()
        QTimer.singleShot(4000, self, self.reset_idle)

    def reset_idle(self):
        if not self.closed and not self.engine.busy and not self.owned_job:
            self.pet.state = "idle"

    def render(self):
        self.pending_render = False
        if self.closed: return
        parts = []
        for index,entry in enumerate(self.session["entries"][-60:]):
            if entry["role"] in ("user", "assistant", "system"):
                who = "Bạn" if entry["role"] == "user" else "Gam · " + entry.get("ai", "Kết quả công cụ")
                parts.append(dict(id="entry:"+self.session["id"]+":"+str(max(0,len(self.session["entries"])-60)+index),who=who,text=entry["text"],user=entry["role"]=="user"))
            elif entry["role"] == "run":
                parts.extend(self.tool_cards(entry["data"]))
        if self.engine.busy and self.engine.run:
            for branch in self.engine.run["branches"]:
                if branch["status"] == "running" and branch["text"]:
                    parts.append(dict(id="stream:"+branch["id"],who="Đang nhận · "+branch["profile"]["name"],text=branch["text"][-24000:]))
            parts.extend(self.tool_cards(self.engine.run))
        if not parts:
            parts.append(dict(id="welcome",who="Gam",text="Mình cùng bạn viết code, tìm lỗi, soạn đề và sinh test.\n\nBạn muốn làm gì trước?"))
        self.chat.set_transcript(parts)

    @staticmethod
    def tool_cards(run):
        cards = []
        for branch in run.get("branches", []):
            for tool in branch.get("tool_log", []):
                result = tool.get("result", {})
                if tool["name"] in ("read_context", "read_public_problem", "read_results", "read_generator_schema") or tool["status"] == "running": continue
                if tool["name"] == "run_code":
                    text = "Trạng thái: " + result.get("status", "chưa chạy") + " · snapshot " + result.get("source_hash", "")[:10]
                    if result.get("stdout"): text += "\nstdout: " + result["stdout"][:1000]
                    if result.get("stderr"): text += "\nstderr: " + result["stderr"][:1000]
                elif tool["name"] == "preview_tests" and result.get("ok"):
                    text = f"{result['count']} test đã chạy reference. Validator: " + ("đã qua" if result.get("validator") == "passed" else "chưa cấu hình") + ". Chưa lưu vào bản soạn."
                elif tool["name"] == "commit_tests" and result.get("applied"):
                    text = f"Đã thêm {result['count']} test vào bản soạn sau khi duyệt."
                elif tool["name"] == "propose_patch" and result.get("applied"):
                    text = "Đã áp dụng bản sửa sau khi duyệt · snapshot " + result.get("document_hash", "")[:10]
                elif result.get("ok"):
                    text = "Hoàn tất " + tool["name"] + (" · không có thay đổi" if result.get("unchanged") else "")
                else:
                    text = "Chưa thực hiện: " + result.get("error", "đã hủy hoặc lỗi")
                cards.append(dict(id="tool:"+run["id"]+":"+branch["id"]+":"+tool["call_id"],who="Công cụ · "+branch["profile"]["name"],text=text))
        return cards

    def theme_changed(self, *_):
        self.render()

    def final_branch(self):
        run = self.engine.run
        if not run: return None
        return next((b for b in run["branches"] if b["id"] == run["final"] and b["status"] == "done"), None)

    def review_final(self):
        if self.dispatcher.pending:
            self.review_tool_request()
            return
        branch = self.final_branch()
        if not branch:
            self.show_branches(); return
        self.review(branch)

    def tool_review_pending(self, item):
        self.chat.review_button.setText(ui_caption(self.chat.review_button, ui_value('agent.controller.GamController.tool_review_pending.setText.1.0')))
        self.chat.review_button.setEnabled(True)
        self.chat.review_button.show();self.chat.task_actions.show()
        self.notify("Gam đang chờ bạn xem và duyệt " + {"patch": "bản sửa", "reference": "lời giải mẫu", "commit": "lô test", "generator": "mã file sinh"}[item["kind"]] + ". Bấm Duyệt yêu cầu.")
        self.pet.badge = not self.chat.isVisible()

    def review_tool_request(self):
        from dataclasses import replace
        item = next(iter(self.dispatcher.pending.values()), None)
        if not item: return
        try:
            run = self.engine.run
            snapshot, owner, _ = self.dispatcher.current(run, teacher=item["kind"] != "patch")
            if item["kind"] == "patch":
                dialog = ReviewDialog(snapshot, item["arguments"]["source"], self.chat)
            elif item["kind"] == "reference":
                before = owner.draft.reference()["source"]
                dialog = ReviewDialog(replace(snapshot, source=before, name="Lời giải mẫu"), item["arguments"]["source"], self.chat)
            elif item["kind"] == "generator":
                proposed = self.dispatcher.proposals[item["arguments"]["proposal_id"]]
                dialog = QDialog(self.chat); dialog.setWindowTitle(ui_text(ui_value('agent.controller.GamController.review_tool_request.setWindowTitle.1.0'))); dialog.resize(ui_value('agent.controller.GamController.review_tool_request.resize.1.0'), ui_value('agent.controller.GamController.review_tool_request.resize.1.1'))
                layout = QVBoxLayout(dialog); label = QLabel(ui_text(ui_value('agent.controller.GamController.review_tool_request.QLabel.1.0')))
                label.setWordWrap(True); layout.addWidget(label)
                view = QPlainTextEdit(); view.setReadOnly(True); view.setPlainText(proposed["request"]["generator"]["source"]); layout.addWidget(view, 1)
                row = QHBoxLayout(); yes = QPushButton(ui_text(ui_value('agent.controller.GamController.review_tool_request.QPushButton.1.0'))); yes.clicked.connect(dialog.accept); row.addWidget(yes)
                no = QPushButton(ui_text(ui_value('agent.controller.GamController.review_tool_request.QPushButton.2.0'))); no.clicked.connect(dialog.reject); row.addWidget(no); layout.addLayout(row)
            else:
                batch = self.dispatcher.batches[item["arguments"]["batch_id"]]
                dialog = QDialog(self.chat); dialog.setWindowTitle(ui_text(ui_value('agent.controller.GamController.review_tool_request.setWindowTitle.2.0'))); dialog.resize(ui_value('agent.controller.GamController.review_tool_request.resize.2.0'), ui_value('agent.controller.GamController.review_tool_request.resize.2.1'))
                layout = QVBoxLayout(dialog)
                validation = "đã qua" if batch.get("validator") == "passed" else "chưa cấu hình"
                label = QLabel(ui_text(f"{len(batch['tests'])} test đã chạy lời giải mẫu. Validator: {validation}. Giữ nguyên các test mẫu; lô mới là private. Preview dài được thu gọn ở 4.000 ký tự mỗi Input/Output."))
                label.setWordWrap(True); layout.addWidget(label)
                view = QPlainTextEdit(); view.setReadOnly(True)
                preview = "\n\n".join("TEST " + t["id"] + "\nInput:\n" + t["input"][:4000] + "\nOutput:\n" + t["answer"][:4000] for t in batch["tests"])
                view.setPlainText(preview[:2 * 1024 * 1024]); layout.addWidget(view, 1)
                row = QHBoxLayout(); yes = QPushButton(ui_text(ui_value('agent.controller.GamController.review_tool_request.QPushButton.3.0'))); yes.clicked.connect(dialog.accept); row.addWidget(yes)
                no = QPushButton(ui_text(ui_value('agent.controller.GamController.review_tool_request.QPushButton.4.0'))); no.clicked.connect(dialog.reject); row.addWidget(no); layout.addLayout(row)
            approved = bool(dialog.exec())
            self.dispatcher.resolve_review(item["id"], approved)
            self.chat.review_button.setText(ui_caption(self.chat.review_button, ui_value('agent.controller.GamController.review_tool_request.setText.1.0')))
        except (ValueError, RuntimeError, KeyError) as error:
            self.dispatcher.resolve_review(item["id"], False)
            self.notify(str(error))

    def review(self, branch):
        if self.engine.busy or branch["status"] != "done":
            self.notify("Đợi phản hồi hoàn tất trước khi xem bản sửa."); return
        try:
            kind, value = proposal(branch["text"])
            run = self.engine.run
            snapshot = self.run_snapshots.get(run["id"]) if run else None
            if not snapshot: raise ValueError("Phiên đã lưu không có tài liệu sống để áp dụng. Gửi một lượt mới với ngữ cảnh hiện tại.")
            if kind == "magide-generator":
                self.review_generator(snapshot, value)
                return
            if kind == "magide-edit" and "document" not in run.get("context", {}):
                raise ValueError("Chưa đính kèm tài liệu trong lượt này; không áp dụng thay đổi.")
            if ReviewDialog(snapshot, value["source"], self.chat, new_file=kind == "magide-file").exec():
                if kind == "magide-file":
                    self.window.new_document()
                    self.window.editor.set_language(value["language"])
                    self.window.editor.setPlainText(value["source"])
                    self.window.schedule_autosave()
                    self.notify("Đã tạo tab file sinh. Chưa chạy; lưu tệp rồi chọn trong Sinh test → Dùng file sinh để kiểm chứng qua pipeline hiện có.")
                else:
                    apply_source(self.window, snapshot, value["source"])
                    self.notify("Đã áp dụng bản sửa. Một lần Undo hoàn tác; chưa tự chạy/chấm.")
        except (ValueError, RuntimeError) as error:
            self.notify(str(error))

    def review_generator(self, snapshot, value):
        from dataclasses import replace
        from ..generation_ui import GenerationDialog
        owner = snapshot.owner()
        if not isinstance(owner, ProblemEditor) or self.window.tabs.indexOf(owner) < 0:
            raise ValueError("Mở tab soạn đề và gửi ngữ cảnh từ tab đó để cấu hình bộ sinh.")
        if owner.busy or owner.revision != snapshot.owner_revision:
            raise ValueError("Bản soạn đã thay đổi hoặc đang bận. Gửi lại yêu cầu với bản hiện tại.")
        proposed = generator_settings(value, owner.draft.payload["generator_settings"])
        source = json.dumps(proposed["nocode"], ensure_ascii=False, indent=2)
        before = json.dumps(owner.draft.payload["generator_settings"]["nocode"], ensure_ascii=False, indent=2)
        review = ReviewDialog(replace(snapshot, source=before, name="Cấu hình NoCode"), source, self.chat)
        review.setWindowTitle(ui_text(ui_value('agent.controller.GamController.review_generator.setWindowTitle.1.0')))
        if not review.exec(): return
        if owner.busy or owner.revision != snapshot.owner_revision:
            raise ValueError("Bản soạn đã đổi trong lúc review; chưa thay cấu hình.")
        dialog = GenerationDialog(proposed, owner.preferences, owner)
        owner.generation_dialog = dialog
        dialog.requested.connect(owner.begin_job)
        dialog.reference_requested.connect(owner.show_reference)
        dialog.settings_saved.connect(owner.remember_settings)
        dialog.cancel_requested.connect(owner.cancel_requested)
        self.window.tabs.setCurrentWidget(owner)
        dialog.exec()

    def show_branches(self):
        run = self.engine.run
        if not run:
            self.notify("Chưa có lượt AI; gửi một tin nhắn để bắt đầu."); return
        dialog = QDialog(self.chat); dialog.setWindowTitle(ui_text(ui_value('agent.controller.GamController.show_branches.setWindowTitle.1.0'))); dialog.resize(ui_value('agent.controller.GamController.show_branches.resize.1.0'), ui_value('agent.controller.GamController.show_branches.resize.1.1'))
        layout = QVBoxLayout(dialog); tabs = QTabWidget(); layout.addWidget(tabs, 1)
        views = []
        for branch in run["branches"]:
            page = QWidget(); page_layout = QVBoxLayout(page)
            info = QLabel(); info.setWordWrap(True); info.setTextFormat(Qt.TextFormat.PlainText); page_layout.addWidget(info)
            view = QPlainTextEdit(); view.setReadOnly(True); page_layout.addWidget(view, 1)
            row = QHBoxLayout()
            stop = QPushButton(ui_text(ui_value('agent.controller.GamController.show_branches.QPushButton.2.0'))); stop.clicked.connect(lambda _=False, b=branch: self.engine.cancel_branch(b["id"])); row.addWidget(stop)
            retry = QPushButton(ui_text(ui_value('agent.controller.GamController.show_branches.QPushButton.3.0'))); retry.clicked.connect(lambda _=False, b=branch: self.retry_branch(b["id"], dialog)); row.addWidget(retry)
            review = QPushButton(ui_text(ui_value('agent.controller.GamController.show_branches.QPushButton.4.0'))); review.clicked.connect(lambda _=False, b=branch: self.review(b)); row.addWidget(review)
            row.addStretch(); page_layout.addLayout(row)
            tabs.addTab(ui_text(page), ui_text(branch["profile"]["name"] + (" · tổng hợp" if branch["role"] == "synthesize" else "")))
            views.append((branch, view, info, stop, review, retry))
        def refresh():
            for branch, view, info, stop, review, retry in views:
                text = branch["text"] + ("\n\n" + branch["error"] if branch["error"] else "")
                if text != view.toPlainText():
                    bar = view.verticalScrollBar(); old = bar.value(); bottom = bar.maximum() - old < 30
                    view.setPlainText(text); bar.setValue(bar.maximum() if bottom else old)
                info.setText(ui_caption(info, f"{branch['profile']['name']} · {branch['profile']['model']} · {branch['role']} · {branch['status']}\nUsage: " + (json.dumps(branch["usage"]) if branch["usage"] else "Không được cung cấp")))
                stop.setEnabled(branch["status"] in ("running", "queued", "tool_running"))
                if branch.get("tool_log"):
                    info.setText(ui_caption(info, info.text() + "\nCông cụ: " + " → ".join(t["name"] + " (" + t["status"] + ")" for t in branch["tool_log"])))
                review.setEnabled(not self.engine.busy and branch["status"] == "done")
                retry.setEnabled(not self.engine.busy and "context" in run)
        timer = QTimer(dialog); timer.setInterval(150); timer.timeout.connect(refresh); timer.start(); refresh()
        close = QPushButton(ui_text(ui_value('agent.controller.GamController.show_branches.QPushButton.1.0'))); close.clicked.connect(dialog.accept); layout.addWidget(close)
        dialog.exec()

    def retry_branch(self, identifier, dialog):
        try:
            previous = self.engine.run
            snapshot = self.run_snapshots.get(previous["id"])
            run = self.engine.retry(identifier)
            if snapshot: self.run_snapshots[run["id"]] = snapshot
            dialog.accept()
        except ValueError as error:
            self.notify(str(error))

    def notify(self, message):
        if self.closed: return
        self.chat.progress.setText(ui_caption(self.chat.progress, message))
        self.chat.progress.setToolTip(ui_text(message))

    def new_session(self):
        if self.engine.busy or self.owned_job:
            self.notify("Dừng lượt đang chạy trước khi tạo hội thoại mới."); return
        self.save_history()
        self.session = self.empty_session()
        self.engine.run = None; self.snapshot = None; self.run_snapshots.clear()
        self.chat.review_button.setEnabled(False)
        self.render(); self.notify("Hội thoại mới · lịch sử cũ không tự gửi tới AI.")

    def load_history(self):
        if not self.history_path or not self.pref("save_history", True): return
        try:
            if self.history_path.stat().st_size > 12 * 1024 * 1024: return
            value = json.loads(self.history_path.read_text(encoding="utf-8"))
            if isinstance(value, dict) and value.get("version") == 1 and isinstance(value.get("sessions"), list):
                for session in value["sessions"][-30:]:
                    if not isinstance(session, dict) or not isinstance(session.get("entries"), list) or not isinstance(session.get("title"), str) or not isinstance(session.get("id"), str):
                        continue
                    entries = []
                    for entry in session["entries"]:
                        if not isinstance(entry, dict): continue
                        if entry.get("role") in ("user", "assistant", "system") and isinstance(entry.get("text"), str):
                            entries.append({k: v for k, v in entry.items() if k in ("role", "text", "ai", "model", "run_id") and isinstance(v, str)})
                        elif entry.get("role") == "run":
                            data = entry.get("data")
                            if not isinstance(data, dict) or not isinstance(data.get("branches"), list): continue
                            valid = all(isinstance(b, dict) and isinstance(b.get("profile"), dict)
                                        and all(isinstance(b.get(k), str) for k in ("id", "text", "status", "role", "error"))
                                        and all(isinstance(b["profile"].get(k), str) for k in ("id", "name", "model"))
                                        and isinstance(b.get("usage"), dict) for b in data["branches"])
                            if valid: entries.append(entry)
                    self.sessions.append(dict(id=session["id"], title=session["title"][:100], entries=entries))
        except (ValueError, OSError, TypeError):
            pass

    def save_history(self):
        if not self.session["entries"]: return
        self.session["updated"] = time.time()
        self.sessions = [s for s in self.sessions if s.get("id") != self.session["id"]] + [deepcopy(self.session)]
        self.sessions = self.sessions[-30:]
        if not self.history_path or not self.pref("save_history", True): return
        try:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            data = json.dumps(dict(version=1, sessions=self.sessions), ensure_ascii=False).encode("utf-8")
            while len(data) > 12 * 1024 * 1024 and len(self.sessions) > 1:
                self.sessions.pop(0)
                data = json.dumps(dict(version=1, sessions=self.sessions), ensure_ascii=False).encode("utf-8")
            if len(data) > 12 * 1024 * 1024:
                self.notify("Hội thoại quá lớn để lưu tự động. Nội dung hiện tại vẫn còn trong phiên."); return
            atomic_write(self.history_path, data)
        except OSError:
            self.notify("Không lưu được lịch sử Gam; nội dung hiện tại vẫn còn trong phiên.")

    def delete_history_file(self):
        if self.history_path:
            try: self.history_path.unlink(missing_ok=True)
            except OSError: self.notify("Không xóa được file lịch sử hội thoại.")

    def clear_history(self):
        self.sessions.clear()
        self.delete_history_file()
        self.notify("Đã xóa lịch sử trên đĩa; hội thoại đang mở vẫn còn cho tới khi tạo phiên mới.")

    def show_history(self):
        if self.engine.busy:
            self.notify("Dừng lượt đang chạy trước khi chuyển hội thoại."); return
        dialog = QDialog(self.chat); dialog.setWindowTitle(ui_text(ui_value('agent.controller.GamController.show_history.setWindowTitle.1.0'))); dialog.resize(ui_value('agent.controller.GamController.show_history.resize.1.0'), ui_value('agent.controller.GamController.show_history.resize.1.1'))
        layout = QVBoxLayout(dialog); listing = QListWidget(); layout.addWidget(listing, 1)
        values = list(reversed(self.sessions))
        for session in values: listing.addItem(session["title"])
        buttons = QHBoxLayout(); open_button = QPushButton(ui_text(ui_value('agent.controller.GamController.show_history.QPushButton.1.0'))); buttons.addWidget(open_button)
        close = QPushButton(ui_text(ui_value('agent.controller.GamController.show_history.QPushButton.2.0'))); close.clicked.connect(dialog.reject); buttons.addWidget(close); layout.addLayout(buttons)
        def choose():
            index = listing.currentRow()
            if index < 0: return
            self.save_history(); self.session = deepcopy(values[index])
            saved = next((e["data"] for e in reversed(self.session["entries"]) if e.get("role") == "run"), None)
            self.engine.run = saved
            self.snapshot = None; self.run_snapshots.clear(); self.render(); dialog.accept()
        open_button.clicked.connect(choose); listing.itemDoubleClicked.connect(lambda _: choose())
        dialog.exec()

    def run_code(self):
        if self.owned_job or self.window.core.active_job or self.window.core.pending_problem:
            self.notify("Core đang bận. Không giành job chạy/debug/sinh test hiện tại."); return
        if isinstance(self.window.editor, ProblemEditor):
            self.window.editor.show_generation(); return
        self.window.run_code()
        if self.window.core.active_job:
            self.owned_job = self.window.core.active_job
            self.output_capture.clear()
            self.pet.state = "working"; self.chat.stop_button.setEnabled(True);self.chat.stop_button.show()
            self.notify("Đang chạy bằng Core thật. Không gửi kết quả tới AI cho tới khi bạn chọn đính kèm.")

    def core_event(self, event, result):
        if self.closed or not self.owned_job: return
        if event == "output" and sum(len(s) for s in self.output_capture) < 16000:
            self.output_capture.append(bytes(result.get("bytes", [])).decode("utf-8", "replace")[:4000])
        elif event == "finished":
            self.last_execution = {key: result[key] for key in ("status", "exit_code", "elapsed_ms", "total_ms", "message") if key in result}
            self.last_execution["output_preview"] = "".join(self.output_capture)[:16000]
            self.last_execution["source_hash"] = getattr(self.window, "job_hash", "")
            self.session["entries"].append(dict(role="system", text="Kết quả Core thực:\n" + json.dumps(self.last_execution, ensure_ascii=False, indent=2)))
            self.owned_job = None
            self.chat.stop_button.setEnabled(self.engine.busy)
            self.chat.stop_button.setVisible(self.engine.busy)
            self.pet.state = "done" if result.get("status") == "ok" else "error"
            self.save_history(); self.render()

    def stop(self):
        self.engine.stop()
        if self.owned_job and self.window.core.active_job == self.owned_job:
            self.window.core.cancel()

    def shutdown(self):
        if self.closed: return
        self.closed = True
        self.stop(); self.save_history()
        settings = self.store.settings
        for key, value in dict(x=self.pet.x(), y=self.pet.y(), chat_width=self.chat.width(), chat_height=self.chat.height()).items():
            settings.setValue("gam/" + key, value)
        if self.follow_offset is not None:
            settings.setValue("gam/chat_dx", self.follow_offset.x()); settings.setValue("gam/chat_dy", self.follow_offset.y())
        settings.sync()
        self.pet.timer.stop(); self.pet.hide(); self.chat.hide()
        self.pet.deleteLater(); self.chat.deleteLater()
