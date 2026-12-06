"""MGJ conversion delegated to the Rust core; JSON remains compatible."""
from pathlib import Path
import os
import subprocess

MAX_JSON = 16 * 1024 * 1024
MAX_MGJ = MAX_JSON * 32 + 128


def convert(data, *, encode, core_path):
    limit = MAX_JSON if encode else MAX_MGJ
    if len(data) > limit:
        raise ValueError("Problem package exceeds size limit")
    try:
        result = subprocess.run([str(core_path), "--mgj-encode" if encode else "--mgj-decode"], input=data,
                                capture_output=True, timeout=60,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"MGJ core: {error}") from error
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip() or "MGJ conversion failed")
    return result.stdout


def unpack(data, core_path, *, required=False):
    if required or data.startswith((b"MGJ1\n", b"MGJ2|")):
        return convert(data, encode=False, core_path=core_path)
    if len(data) > MAX_JSON:
        raise ValueError("Problem JSON exceeds 16 MiB")
    return data


def pack(data, path, core_path):
    return convert(data, encode=True, core_path=core_path) if Path(path).suffix.lower() == ".mgj" else data
