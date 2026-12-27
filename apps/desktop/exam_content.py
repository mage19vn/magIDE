"""Load an exam, disclose only public fields and grade a teacher-selected submission."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess

from .contest_library import library_root
from .contest_package import load_contest, read_problem
from .core_client import MAX_FRAME
from .exam_net import MAX_RESPONSE_BYTES
from .package_io import unpack


def sample_path() -> Path:
    return library_root() / "exam-demo.mgc"


def prepare(path, core):
    path = Path(path)
    if path.suffix.lower() == ".mgc":
        contest = load_contest(path, core)
        title, seconds, items = contest.title, contest.duration_minutes * 60, contest.problems
    else:
        item = read_problem(path, core)
        title, seconds, items = item.info["title"], 3600, [item]
    problems, packages = [], {}
    for item in items:
        doc = json.loads(unpack(item.package, core, required=True))
        if doc["kind"] != "judge":
            raise ValueError(f"{doc['id']} chỉ có đề bài. Hãy chọn gói chấm có bộ test.")
        # Never pass the source document, even with solutions removed: extra keys may be private.
        public = {key: doc[key] for key in ("id", "title", "statement_md", "languages")}
        public["limits"] = {k: doc["limits"][k] for k in ("wall_ms", "memory_mib", "output_bytes")}
        public["tests"] = [{k: test[k] for k in ("id", "input", "answer", "visibility")}
                           for test in doc["tests"] if test["visibility"] == "sample"]
        problems.append(public)
        packages[doc["id"]] = item.package
    if len(json.dumps({"problems": problems}, ensure_ascii=False).encode()) > MAX_RESPONSE_BYTES:
        raise ValueError("Đề và ví dụ vượt dung lượng truyền LAN. Hãy chia nhỏ bộ đề.")
    return title, seconds or 3600, problems, packages


def _request(process, method, params):
    """Consume streamed Rust events on the grading worker, never the Qt GUI thread."""
    request = dict(protocol_version=1, request_id=method, method=method, params=params)
    frame = json.dumps(request, ensure_ascii=False).encode() + b"\n"
    if len(frame) > MAX_FRAME or process.write(frame) != len(frame):
        raise ValueError("Không gửi được yêu cầu chấm tới Rust core.")
    while True:
        if not process.canReadLine():
            if process.bytesAvailable() > MAX_FRAME or not process.waitForReadyRead(90000):
                raise ValueError("Rust core không phản hồi khi chấm.")
            continue
        response = json.loads(bytes(process.readLine(MAX_FRAME + 1)))
        if response.get("request_id") != method:
            raise ValueError("Rust core trả sai mã yêu cầu.")
        result = response.get("result", {})
        if response["event"] == "failed":
            raise ValueError(result.get("message", "Rust core từ chối yêu cầu chấm."))
        if response["event"] == "finished":
            return result


def judge(package: bytes, core, language, source, tools):
    with TemporaryDirectory(prefix="magide-exam-judge-") as folder:
        path = Path(folder) / "problem.mgj"
        path.write_bytes(package)
        process = QProcess()
        process.start(str(Path(core).resolve()), [])
        if not process.waitForStarted(5000):
            raise ValueError(f"Không khởi động được Rust core. {process.errorString()}")
        try:
            problem = _request(process, "problem_load", {"path": str(path)})["problem"]
            params = dict(problem_path=str(path), package_hash=problem["package_hash"],
                          language=language, source=source, tools=tools)
            result = _request(process, "judge", params)
        finally:
            process.closeWriteChannel()
            if not process.waitForFinished(2000):
                process.kill()
                process.waitForFinished(2000)
    if result.get("status") != "completed" or not result.get("total"):
        raise ValueError(result.get("message") or "Chấm chưa hoàn tất. Chưa ghi điểm.")
    return round(100 * result["passed"] / result["total"], 2), result["verdict"]
