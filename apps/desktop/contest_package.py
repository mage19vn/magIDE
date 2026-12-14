"""MGC1: checksummed DEFLATE archive of an MGJ manifest and intact MGJ files."""
from dataclasses import dataclass
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile
import zlib

from .package_io import MAX_MGJ, convert, unpack
from .submission_progress import problem_key
from .problem_inspector import ProblemInspector

MAGIC = b"MGC1\n"
MAX_FILE = 128 * 1024 * 1024
MAX_EXPANDED = 256 * 1024 * 1024
MAX_PROBLEMS = 500
MAX_MANIFEST = 4 * 1024 * 1024


@dataclass
class ContestProblem:
    package: bytes
    info: dict


@dataclass
class ContestPackage:
    title: str
    description: str
    duration_minutes: int
    problems: list


def _text(value, name, limit, empty=False):
    if not isinstance(value, str) or len(value.encode("utf-8")) > limit or (not empty and not value.strip()):
        raise ValueError(f"{name}: thiếu nội dung hoặc vượt giới hạn.")
    return value


def _metadata(title, description, duration):
    _text(title, "Tên bộ đề", 512)
    _text(description, "Mô tả", 16384, True)
    if type(duration) is not int or not 0 <= duration <= 10080:
        raise ValueError("Thời lượng phải từ 0 đến 10080 phút.")


def read_problem(path, core, *, inspector=None):
    path = Path(path)
    if path.suffix.lower() not in (".mgj", ".json"):
        raise ValueError("Chọn gói đề .mgj hoặc .json đã xuất.")
    with path.open("rb") as file:
        data = file.read(min(MAX_MGJ, MAX_EXPANDED) + 1)
    if inspector is not None and path.suffix.lower() == '.mgj':
        return ContestProblem(data, inspector.inspect(data))
    return problem_from_bytes(data, core, encoded=path.suffix.lower() == ".mgj")


def problem_from_bytes(data, core, *, encoded=True):
    if len(data) > MAX_EXPANDED:
        raise ValueError("Gói đề vượt giới hạn bộ đề 256 MiB.")
    decoded = unpack(data, core, required=encoded)
    # Use exactly the judge's schema checks rather than maintaining a second schema.
    try:
        checked = subprocess.run([str(core), "--problem-validate"], input=decoded,
                                 capture_output=True, timeout=60,
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"Không kiểm tra được đề: {error}") from error
    if checked.returncode:
        raise ValueError(checked.stderr.decode("utf-8", "replace").strip() or "Gói đề không hợp lệ.")
    document = json.loads(decoded)
    if not encoded:
        data = convert(decoded, encode=True, core_path=core)
    info = {key: document[key] for key in ("id", "title", "kind", "languages", "limits")}
    info["difficulty_stars"] = document.get("difficulty_stars")
    info["tests"] = len(document["tests"])
    info["solutions"] = bool(document.get("solutions"))
    info['progress_key'] = problem_key(document)
    info["audience"] = document.get("audience", "teacher" if info["solutions"] else "student")
    return ContestProblem(data, info)


def _check_problems(problems):
    if not 1 <= len(problems) <= MAX_PROBLEMS:
        raise ValueError("Bộ đề cần từ 1 đến 500 bài.")
    if sum(len(problem.package) for problem in problems) > MAX_EXPANDED - MAX_MANIFEST:
        raise ValueError("Tổng gói đề vượt giới hạn 256 MiB.")
    ids = [problem.info["id"].casefold() for problem in problems]
    if len(set(ids)) != len(ids):
        raise ValueError("Mã bài trong một bộ đề phải khác nhau.")


def encode_contest(contest, core):
    _metadata(contest.title, contest.description, contest.duration_minutes)
    _check_problems(contest.problems)
    entries = []
    for index, problem in enumerate(contest.problems):
        entries.append(dict(file=f"problems/{index:04d}.mgj", id=problem.info["id"],
                            progress_key=problem.info['progress_key'],
                            sha256=hashlib.sha256(problem.package).hexdigest(), size=len(problem.package)))
    manifest = dict(format="magide.contest", schema_version=1, title=contest.title,
                    description=contest.description, duration_minutes=contest.duration_minutes, problems=entries)
    manifest_data = convert(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                            encode=True, core_path=core)
    if len(manifest_data) > MAX_MANIFEST:
        raise ValueError("Thông tin bộ đề quá lớn.")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("manifest.mgj", manifest_data)
        for entry, problem in zip(entries, contest.problems):
            archive.writestr(entry["file"], problem.package)
    payload = output.getvalue()
    data = MAGIC + hashlib.sha256(payload).hexdigest().encode("ascii") + b"\n" + payload
    if len(data) > MAX_FILE:
        raise ValueError("File bộ đề vượt 128 MiB sau nén.")
    return data


def decode_contest(data, core, progress=lambda message: None):
    if len(data) > MAX_FILE or not data.startswith(MAGIC):
        raise ValueError("Không hỗ trợ định dạng bộ đề hoặc file vượt 128 MiB.")
    digest, separator, payload = data[len(MAGIC):].partition(b"\n")
    if not separator or not hmac.compare_digest(digest, hashlib.sha256(payload).hexdigest().encode("ascii")):
        raise ValueError("Bộ đề bị hỏng: SHA-256 không khớp.")
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive, ProblemInspector(core) as inspector:
            members = archive.infolist()
            names = [member.filename for member in members]
            if not 2 <= len(members) <= MAX_PROBLEMS + 1 or len(set(names)) != len(names):
                raise ValueError("Danh sách file bộ đề không hợp lệ.")
            if sum(member.file_size for member in members) > MAX_EXPANDED:
                raise ValueError("Bộ đề vượt 256 MiB khi giải nén.")
            for member in members:
                if (member.flag_bits & 1 or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                        or (member.external_attr >> 16) & 0o170000 == 0o120000
                        or not (member.filename == "manifest.mgj" or re.fullmatch(r"problems/[0-9]{4}\.mgj", member.filename))):
                    raise ValueError("File không hợp lệ trong bộ đề.")
            if "manifest.mgj" not in names or archive.getinfo("manifest.mgj").file_size > MAX_MANIFEST:
                raise ValueError("Thiếu thông tin bộ đề hoặc thông tin quá lớn.")
            manifest = json.loads(unpack(archive.read("manifest.mgj"), core, required=True))
            if not isinstance(manifest, dict) or manifest.get("format") != "magide.contest" or manifest.get("schema_version") != 1:
                raise ValueError("Phiên bản bộ đề chưa được hỗ trợ.")
            title, description, duration = manifest.get("title"), manifest.get("description"), manifest.get("duration_minutes")
            _metadata(title, description, duration)
            entries = manifest.get("problems")
            if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_PROBLEMS:
                raise ValueError("Số lượng bài không hợp lệ.")
            expected = [f"problems/{index:04d}.mgj" for index in range(len(entries))]
            if set(names) != {"manifest.mgj", *expected}:
                raise ValueError("Nội dung bộ đề không khớp danh sách bài.")
            problems = []
            for index, (entry, name) in enumerate(zip(entries, expected)):
                progress(f"Đang kiểm tra bài {index + 1}/{len(entries)}…")
                if not isinstance(entry, dict) or entry.get("file") != name:
                    raise ValueError("Thứ tự file trong bộ đề không hợp lệ.")
                raw = archive.read(name)
                if entry.get("size") != len(raw) or entry.get("sha256") != hashlib.sha256(raw).hexdigest():
                    raise ValueError("Một gói đề bị hỏng hoặc bị thay đổi.")
                problem = ContestProblem(raw, inspector.inspect(raw))
                if entry.get('progress_key', problem.info['progress_key']) != problem.info['progress_key']:
                    raise ValueError('Key tiến độ không khớp gói đề.')
                if entry.get("id") != problem.info["id"]:
                    raise ValueError("Mã bài không khớp gói đề.")
                problems.append(problem)
            _check_problems(problems)
            return ContestPackage(title, description, duration, problems)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, KeyError, UnicodeError, TypeError, RecursionError, EOFError, NotImplementedError) as error:
        raise ValueError(f"Không đọc được bộ đề: {error}") from error


def load_contest(path, core, progress=lambda message: None):
    with Path(path).open("rb") as file:
        data = file.read(MAX_FILE + 1)
    return decode_contest(data, core, progress)
