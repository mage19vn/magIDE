"""One scoped dispatcher for all AI workers; staging precedes every test commit."""
from ..ui_config import ui_caption
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import uuid

from PySide6.QtCore import QObject, QTimer, Signal

from .bridge import apply_source, content_revision, digest, generator_settings
from ..author_model import MAX_JSON, ProblemDraft
from ..problem_editor import ProblemEditor


def schema(name, description, properties=None, required=()):
    return dict(name=name, description=description, parameters=dict(type="object", properties=properties or {}, required=list(required), additionalProperties=False))


STR = dict(type="string")
OBJECT = dict(type="object")
TOOLS = [
    schema("read_context", "Read only the user-selected document snapshot and its current authorized hash."),
    schema("read_public_problem", "Read public statement/examples; never private tests or reference source."),
    schema("read_results", "Read real results for this agent task, never invent an execution result."),
    schema("read_generator_schema", "Read NoCode recipes, exact Blockly block schema and a working example. Public schema only; no private data."),
    schema("propose_patch", "Propose complete source for the attached document; user reviews diff before applying.", {"source": STR, "base_hash": STR}, ("source", "base_hash")),
    schema("run_code", "Run the scoped current code snapshot with Rust Core; return real stdout/stderr/status. No shell.", {"input": STR}),
    schema("propose_reference", "Teacher only: propose reference source for review; reference source stays local by default.", {"source": STR, "language": dict(type="string", enum=["python", "cpp"])}, ("source", "language")),
    schema("propose_generator", "Teacher: validate a NoCode recipe, generator file, or Blockly workspace, without changing the draft. Returns proposal_id. NoCode config has recipe/parameters/seed/count/strategy; file config has language/source/seed/count; Blockly config has workspace/seed/count.", {"kind": dict(type="string", enum=["nocode", "file", "blockly"]), "config": OBJECT}, ("kind", "config")),
    schema("preview_tests", "Teacher: stage the proposed batch through validator and local reference using Core. Does not commit. Returns batch_id and verified counts, no private inputs/answers sent.", {"proposal_id": STR}, ("proposal_id",)),
    schema("commit_tests", "Teacher: request one review of the complete verified batch, then transactionally add it to the unchanged draft. Never partial commit.", {"batch_id": STR}, ("batch_id",)),
]
READ_ONLY = {"read_context", "read_public_problem", "read_results", "read_generator_schema"}


class ToolDispatcher(QObject):
    review_pending = Signal(object)
    activity = Signal(str)

    def __init__(self, gam):
        super().__init__(gam)
        self.gam = gam
        self.window = gam.window
        self.snapshots = {}
        self.pending = {}
        self.cache = {}
        self.call_signatures = {}
        self.inflight = set()
        self.proposals = {}
        self.batches = {}
        self.results = {}
        self.core_job = None
        self.core_owner = None
        self.core_callback = None
        self.outputs = {"stdout": bytearray(), "stderr": bytearray()}
        self.core_request = None

    def bind(self, run_id, snapshot):
        self.snapshots[run_id] = snapshot

    def available(self, run, branch):
        if not run.get("allow_tools") or not branch["profile"].get("tools"):
            return []
        primary = run["mode"] == "single" or (run["mode"] == "roles" and branch["role"] in ("write", "answer"))
        names = set(READ_ONLY)
        if primary:
            names |= {"propose_patch"}
            if run["context"].get("role") == "teacher":
                names |= {"propose_reference", "propose_generator", "preview_tests", "commit_tests"}
            else: names |= {"run_code"}
        return [deepcopy(t) for t in TOOLS if t["name"] in names]

    def current(self, run, *, teacher=False):
        snapshot = self.snapshots.get(run["id"])
        if not snapshot: raise ValueError("Snapshot của lượt này không còn sống; gửi lượt mới.")
        owner, target = snapshot.owner(), snapshot.target()
        try:
            if not owner or not target or self.window.tabs.indexOf(owner) < 0:
                raise ValueError("Tài liệu gốc đã đóng.")
            if digest(target.toPlainText()) != snapshot.hash or content_revision(owner, target) != snapshot.revision:
                raise ValueError("Tài liệu đã đổi ngoài Agent; gửi lại ngữ cảnh mới.")
            if teacher and (not isinstance(owner, ProblemEditor) or owner.revision != snapshot.owner_revision):
                raise ValueError("Bản soạn đã đổi hoặc không phải tab giáo viên.")
        except RuntimeError:
            raise ValueError("Tài liệu gốc không còn tồn tại.") from None
        return snapshot, owner, target

    def validate(self, call):
        definition = next((t for t in TOOLS if t["name"] == call.get("name")), None)
        arguments = call.get("arguments")
        if not definition or not isinstance(arguments, dict): raise ValueError("Tên hoặc JSON công cụ không hợp lệ.")
        spec = definition["parameters"]
        if set(arguments) - set(spec["properties"]) or set(spec["required"]) - set(arguments):
            raise ValueError("Công cụ có tham số thiếu hoặc ngoài schema.")
        for key, value in arguments.items():
            rule = spec["properties"][key]
            if rule["type"] == "string" and (not isinstance(value, str) or len(value.encode("utf-8")) > 192 * 1024 or "\x00" in value):
                raise ValueError("Tham số văn bản không hợp lệ hoặc quá lớn.")
            if rule["type"] == "object" and not isinstance(value, dict): raise ValueError("Config phải là JSON object.")
            if "enum" in rule and value not in rule["enum"]: raise ValueError("Giá trị công cụ chưa hỗ trợ.")
        return arguments

    def dispatch(self, run, branch, call, callback):
        key = (run.get("lineage", run["id"]), branch["id"], branch["profile"]["id"], call["id"])
        signature = digest(json.dumps(dict(name=call.get("name"), arguments=call.get("arguments")), ensure_ascii=False, sort_keys=True))
        if key in self.call_signatures and self.call_signatures[key] != signature:
            callback(dict(ok=False, error="Provider dùng lại call_id cho thao tác khác; chưa thực thi.")); return
        self.call_signatures[key] = signature
        if key in self.cache:
            QTimer.singleShot(0, self, lambda: callback(deepcopy(self.cache[key])))
            return
        def done(value):
            self.inflight.discard(key)
            self.cache[key] = deepcopy(value)
            callback(value)
        if key in self.inflight:
            callback(dict(ok=False, error="Tool call đang xử lý; không chạy lặp.")); return
        self.inflight.add(key)
        try:
            arguments = self.validate(call)
            if call["name"] not in {t["name"] for t in self.available(run, branch)}:
                raise ValueError("Vai trò này chỉ có quyền đọc hoặc chưa được bật công cụ.")
            self.activity.emit("Gam · " + call["name"])
            name = call["name"]
            if name == "read_context":
                context = deepcopy(run["context"])
                if "document" in context:
                    snapshot, _, target = self.current(run)
                    if context["document"]["scope"] == "full": context["document"]["source"] = target.toPlainText()
                    context["document"]["hash"] = snapshot.hash
                done(dict(ok=True, context=context))
            elif name == "read_public_problem": done(dict(ok=True, problem=run["context"].get("problem")))
            elif name == "read_results": done(dict(ok=True, results=self.results.get(run["id"], [])))
            elif name == "read_generator_schema":
                from ..generation_model import RECIPES, defaults
                from ..blockly.catalog import BLOCKS
                from ..blockly.model import example
                done(dict(ok=True, recipes=[dict(id=r[0], name=r[1]) for r in RECIPES if r[0] != "custom"],
                          parameters=defaults(), blockly_catalog=BLOCKS, blockly_example=example("permutation"),
                          note="Workspace dùng chính type/fields/inputs/next/variables trong ví dụ; compiler kiểm tra trước khi chạy. Cũng có thể yêu cầu kind=blockly với config recipe/parameters để chuyển NoCode."))
            elif name == "propose_patch":
                snapshot, _, _ = self.current(run)
                if "document" not in run["context"] or snapshot.scope != "full" or arguments["base_hash"] != snapshot.hash:
                    raise ValueError("Chỉ sửa toàn bộ tài liệu đã đính kèm đúng hash.")
                if arguments["source"].replace("\r\n", "\n") == snapshot.source:
                    done(dict(ok=True, unchanged=True, document_hash=snapshot.hash))
                else: self.ask_review(run, "patch", arguments, done)
            elif name == "propose_reference":
                self.current(run, teacher=True)
                self.ask_review(run, "reference", arguments, done)
            elif name == "run_code": self.run_code(run, arguments, done)
            elif name == "propose_generator": self.prepare_generator(run, arguments, done)
            elif name == "preview_tests": self.stage_tests(run, arguments, done)
            elif name == "commit_tests":
                self.current(run, teacher=True)
                batch = self.batches.get(arguments["batch_id"])
                if not batch or batch["run_id"] != run["id"]: raise ValueError("Lô không thuộc lượt này hoặc đã hết hạn.")
                self.ask_review(run, "commit", arguments, done)
        except (ValueError, OSError, TypeError, KeyError, RuntimeError) as error:
            done(dict(ok=False, error=str(error)[:1000]))

    def ask_review(self, run, kind, arguments, callback):
        identity = uuid.uuid4().hex
        item = dict(id=identity, run_id=run["id"], kind=kind, arguments=arguments, callback=callback)
        self.pending[identity] = item
        self.review_pending.emit(item)

    def resolve_review(self, identity, approved):
        item = self.pending.pop(identity, None)
        if not item: return
        callback = item["callback"]
        run = self.gam.engine.run
        try:
            if not run or not self.gam.engine.busy or run["id"] != item["run_id"]:
                raise ValueError("Lượt đã dừng; không áp dụng thay đổi.")
            if not approved:
                callback(dict(ok=False, declined=True, error="Người dùng bỏ qua đề xuất; chưa thay đổi tài liệu.")); return
            snapshot, owner, target = self.current(run, teacher=item["kind"] != "patch")
            if item["kind"] == "patch":
                apply_source(self.window, snapshot, item["arguments"]["source"])
            elif item["kind"] == "reference":
                owner.draft.set_reference(item["arguments"]["language"], item["arguments"]["source"])
                owner.mark_modified()
            elif item["kind"] == "generator":
                proposed = self.proposals.get(item["arguments"]["proposal_id"])
                if not proposed or proposed["run_id"] != run["id"]:
                    raise ValueError("Cấu hình sinh đã hết hạn.")
                proposed["execution_approved"] = True
            else:
                batch = self.batches[item["arguments"]["batch_id"]]
                if batch.get("committed"):
                    callback(dict(ok=True, already_committed=True, count=len(batch["tests"]))); return
                if owner.revision != batch["revision"] or self.reference_hash(owner) != batch["reference_hash"]:
                    raise ValueError("Bản soạn hoặc lời giải mẫu đã thay đổi; không commit lô cũ.")
                candidate = ProblemDraft(deepcopy(owner.draft.payload))
                candidate.add_tests(batch["tests"], auto_samples=False)
                candidate.payload["generator_settings"] = deepcopy(batch["settings"])
                candidate.payload["batch_number"] += 1
                if not all(candidate.ready(t) for t in batch["tests"]): raise ValueError("Lô có Output chưa được kiểm chứng.")
                candidate.serialize()
                owner.draft = candidate; owner.mark_modified()
                if owner.test_manager: owner.test_manager.refresh()
                batch["committed"] = True
            source = target.toPlainText()
            updated = replace(snapshot, source=source, hash=digest(source), revision=content_revision(owner, target), owner_revision=getattr(owner, "revision", 0))
            self.snapshots[run["id"]] = updated
            self.gam.run_snapshots[run["id"]] = updated
            if "document" in run["context"]:
                run["context"]["document"].update(hash=updated.hash, source=source)
            callback(dict(ok=True, applied=True, document_hash=updated.hash,
                          count=len(batch["tests"]) if item["kind"] == "commit" else None))
        except (ValueError, OSError, RuntimeError, KeyError) as error:
            callback(dict(ok=False, error=str(error)[:1000]))

    @staticmethod
    def reference_hash(owner):
        return digest(json.dumps(owner.draft.reference(), ensure_ascii=False, sort_keys=True))

    def prepare_generator(self, run, arguments, done):
        _, owner, _ = self.current(run, teacher=True)
        kind, config = arguments["kind"], arguments["config"]
        if kind == "nocode":
            settings = generator_settings(config, owner.draft.payload["generator_settings"])
            request = dict(mode="nocode", config=deepcopy(settings["nocode"]))
        else:
            from ..math_input import bounded_math
            seed = bounded_math(str(config.get("seed", 2027)), 0, 2**64 - 1)
            count = bounded_math(str(config.get("count", 10)), 1, 500)
            settings = deepcopy(owner.draft.payload["generator_settings"])
            if kind == "file":
                if config.get("language") not in ("cpp", "python") or not isinstance(config.get("source"), str) or len(config["source"].encode()) > 192 * 1024:
                    raise ValueError("File sinh cần code Python/C++ tối đa 192 KiB.")
                generator = dict(language=config["language"], source=config["source"])
                request = dict(mode="file", file_mode="stdout", generator=generator, count=count, seed=seed)
                settings["file"].update(generator, count=count, seed=seed, path="", name="Gam", file_mode="stdout")
                settings["active_mode"] = "file"
            else:
                from ..blockly.compiler import compile_workspace
                from ..blockly.codec import pack, unpack
                from ..generation_model import coverage
                if "workspace" not in config and "recipe" in config:
                    from ..blockly.model import from_nocode
                    converted = generator_settings(config, settings)["nocode"]
                    workspace = from_nocode(converted["fields"], converted.get("budgets", {}))
                    groups = converted["groups"]
                else:
                    workspace = pack(config.get("workspace"))
                    groups = coverage([], config.get("strategy", "balanced"), count)
                compiled = compile_workspace(workspace)
                from ..blockly.model import defaults
                block_settings = defaults()
                block_settings.update(workspace=workspace, seed=seed, seed_expression=str(seed), total_count=count,
                                      strategy=config.get("strategy", "balanced"), groups=groups)
                settings["blockly"] = block_settings; settings["active_mode"] = "blockly"
                request = dict(mode="blockly", config=dict(engine="blockly-v1", runtime_version="magide-blockly-1", program_hash=compiled.program_hash, seed=seed, total_count=count, distribution="uniform", trace=False,
                               groups=groups),
                               generator=dict(language="python", source=compiled.source))
        count = sum(g["count"] for g in request["config"]["groups"]) if "config" in request else request["count"]
        if len(owner.draft.tests) + count > 500: raise ValueError("Lô mới làm tổng số test vượt 500.")
        identity = uuid.uuid4().hex
        needs_review = kind == "file"
        if kind == "blockly":
            from ..blockly.codec import unpack
            needs_review = '"mag_python"' in json.dumps(unpack(workspace))
        self.proposals[identity] = dict(run_id=run["id"], request=request, settings=settings, kind=kind, execution_approved=not needs_review)
        done(dict(ok=True, proposal_id=identity, kind=kind, count=count,
                  note="Cấu hình hợp lệ cục bộ; chưa sinh/chạy reference/commit."))

    def stage_tests(self, run, arguments, done):
        snapshot, owner, _ = self.current(run, teacher=True)
        proposed = self.proposals.get(arguments["proposal_id"])
        if not proposed or proposed["run_id"] != run["id"]: raise ValueError("Không tìm thấy cấu hình của lượt này.")
        if not proposed["execution_approved"]:
            def approved(result):
                if result.get("ok"):
                    try: self.stage_tests(run, arguments, done)
                    except (ValueError, OSError, TypeError, KeyError, RuntimeError) as error: done(dict(ok=False, error=str(error)[:1000]))
                else: done(result)
            self.ask_review(run, "generator", arguments, approved)
            return
        reference = owner.draft.reference()
        if not reference["source"].strip(): raise ValueError("Bản soạn chưa có lời giải mẫu; dùng propose_reference để đề xuất cho người dùng review.")
        request = deepcopy(proposed["request"])
        request.update(reference=reference, io=deepcopy(owner.draft.document["io"]),
                       batch_id=f"b{owner.draft.payload['batch_number'] + 1:04}", wall_ms=3000)
        validator = owner.draft.payload["generator_settings"].get("validator", {})
        if validator.get("enabled"):
            if not validator.get("source", "").strip(): raise ValueError("Validator đã bật nhưng chưa có mã nguồn.")
            request["validator"] = {k: validator[k] for k in ("language", "source")}
        revision = owner.revision; reference_hash = self.reference_hash(owner)
        def complete(result, outputs):
            if result.get("status") != "ok":
                done(dict(ok=False, status=result.get("status"), error="Core/validator/reference không hoàn tất; chưa commit. Xem log cục bộ.") ); return
            try:
                if owner.revision != revision or self.reference_hash(owner) != reference_hash:
                    raise ValueError("Bản soạn/reference đổi trong lúc sinh; không dùng lô cũ.")
                path = Path(result["artifact_file"])
                if str(path.resolve()) != str(Path(request["artifact_file"]).resolve()) or path.stat().st_size > MAX_JSON:
                    raise ValueError("Artifact không thuộc phiên hoặc quá lớn.")
                tests = json.loads(path.read_text(encoding="utf-8"))["tests"]
                expected = sum(g["count"] for g in request["config"]["groups"]) if "config" in request else request["count"]
                if len(tests) != expected: raise ValueError("Số test staging thiếu so với lô được giao; không commit một phần.")
                candidate = ProblemDraft(deepcopy(owner.draft.payload)); candidate.add_tests(tests, auto_samples=False)
                if not tests or not all(candidate.ready(t) for t in tests): raise ValueError("Reference chưa kiểm chứng đủ Output.")
                identity = uuid.uuid4().hex
                self.batches[identity] = dict(run_id=run["id"], tests=tests, revision=revision,
                                              reference_hash=reference_hash, settings=proposed["settings"], committed=False,
                                              validator="passed" if request.get("validator") else "not_configured")
                value = dict(ok=True, batch_id=identity, count=len(tests), validated=True, reference="passed", committed=False,
                             validator="passed" if request.get("validator") else "not_configured",
                             note="Input/answer giữ cục bộ; người dùng sẽ xem cả lô trước khi commit.")
                self.results.setdefault(run["id"], []).append(value)
                done(value)
            except (ValueError, OSError, KeyError, TypeError) as error: done(dict(ok=False, error=str(error)[:1000]))
        self.launch_job(run, owner, request, "author", complete)

    def run_code(self, run, arguments, done):
        snapshot, owner, target = self.current(run)
        if isinstance(owner, ProblemEditor) or snapshot.scope != "full" or "document" not in run["context"]:
            raise ValueError("Chỉ chạy code được đính kèm toàn bộ trong lượt này.")
        request = dict(language=owner.language, source=target.toPlainText(), input=arguments.get("input", run["context"].get("input", "")),
                       wall_ms=int(self.window.wall_time.value() * 1000), debug=False, breakpoints=[],
                       result_dir=self.window.session_outputs.name)
        if len(request["input"].encode()) > 1024 * 1024: raise ValueError("Input vượt 1 MiB.")
        fingerprint = digest(json.dumps(dict(source=snapshot.hash, input=request["input"], language=owner.language, wall_ms=request["wall_ms"]), sort_keys=True))
        previous = next((v for v in self.results.get(run["id"], []) if v.get("fingerprint") == fingerprint and v.get("status") not in ("cancelled", "system_error")), None)
        if previous:
            done(dict(previous, cached=True)); return
        def complete(result, outputs):
            value = {k: result[k] for k in ("status", "exit_code", "elapsed_ms", "compile_ms", "message") if k in result}
            value.update(ok=result.get("status") == "ok", source_hash=snapshot.hash, fingerprint=fingerprint,
                         stdout=outputs["stdout"], stderr=outputs["stderr"])
            self.results.setdefault(run["id"], []).append(value)
            self.gam.last_execution = deepcopy(value)
            done(value)
        self.launch_job(run, owner, request, "run", complete)

    def launch_job(self, run, owner, request, method, callback):
        waited = [0]
        def attempt():
            if not self.gam.engine.busy or self.gam.engine.run["id"] != run["id"]:
                callback(dict(status="cancelled"), dict(stdout="", stderr="")); return
            if self.window.core.active_job or self.window.core.pending_problem:
                waited[0] += 1
                if waited[0] > 150:
                    callback(dict(status="system_error", message="Core đang bận"), dict(stdout="", stderr="")); return
                self.activity.emit("Gam đang đợi job hiện tại hoàn tất…")
                QTimer.singleShot(200, self, attempt); return
            try:
                self.current(run, teacher=method == "author")
                params = request
                params["tools"] = deepcopy(self.window.tools)
                if method == "author": params["artifact_file"] = str(Path(self.window.session_outputs.name) / ("gam-" + uuid.uuid4().hex + ".json"))
                self.core_owner = owner; self.core_callback = callback; self.core_request = params
                self.outputs = dict(stdout=bytearray(), stderr=bytearray())
                self.core_job = self.window.core.start_job(params, method=method)
                if isinstance(owner, ProblemEditor): owner.set_busy(True)
                self.window.last_result_base = None
                self.activity.emit("Gam · Core đang " + ("kiểm chứng lô test" if method == "author" else "chạy code"))
            except (ValueError, RuntimeError) as error:
                self.core_job = None; self.core_callback = None
                callback(dict(status="system_error", message=str(error)), dict(stdout="", stderr=""))
        attempt()

    def handle_core(self, event, result):
        if not self.core_job: return False
        if event == "output":
            stream = result.get("stream", "stdout")
            if stream in self.outputs:
                remaining = 32000 - len(self.outputs[stream]); self.outputs[stream].extend(bytes(result.get("bytes", []))[:max(0, remaining)])
        elif event == "author_progress":
            self.activity.emit(f"Gam · kiểm chứng {result.get('completed', 0)}/{result.get('total', '?')} test")
        elif event == "finished":
            owner, callback = self.core_owner, self.core_callback
            self.core_job = self.core_owner = self.core_callback = None
            if isinstance(owner, ProblemEditor): owner.set_busy(False)
            outputs = {k: bytes(v).decode("utf-8", "replace") for k, v in self.outputs.items()}
            if self.core_request.get("source"):
                self.window.output.setPlainText(outputs["stdout"])
                self.window.result_label.setText(ui_caption(self.window.result_label, "Gam · Core thực: " + result.get("status", "?")))
            elif result.get("diagnostic") and isinstance(owner, ProblemEditor):
                owner.log.setPlainText(result["diagnostic"]); owner.log.show()
            if callback: callback(result, outputs)
        return True

    def cancel(self, run_id):
        active = self.gam.engine.run
        lineage = active.get("lineage", run_id) if active and active["id"] == run_id else run_id
        self.inflight = {k for k in self.inflight if k[0] != lineage}
        for identity, item in list(self.pending.items()):
            if item["run_id"] == run_id: self.pending.pop(identity, None)
        if self.core_job and self.window.core.active_job == self.core_job:
            self.window.core.cancel()

    def finish(self, run_id):
        # Staging is task-local. Retry resumes completed tool history instead of regenerating committed batches.
        self.proposals = {k: v for k, v in self.proposals.items() if v["run_id"] != run_id}
        self.batches = {k: v for k, v in self.batches.items() if v["run_id"] != run_id}
        keep_ids = list(self.snapshots)[-8:]
        self.snapshots = {k: v for k, v in self.snapshots.items() if k in keep_ids}
        self.results = {k: v for k, v in self.results.items() if k in keep_ids}
        # Keep a bounded cache for the most recent task lineages to deduplicate native retries.
        lineages = list(dict.fromkeys(key[0] for key in self.cache))[-8:]
        self.cache = {k: v for k, v in self.cache.items() if k[0] in lineages}
        self.call_signatures = {k: v for k, v in self.call_signatures.items() if k[0] in lineages}
