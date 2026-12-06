"""Resolve external tools without requiring a compiler entry in the user's PATH."""
import os
from pathlib import Path
import shutil
import sys


def compiler_bins():
    app = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    bases = [app, Path(getattr(sys, "_MEIPASS", app))]
    for base in bases:
        for relative in ("toolchains/mingw64/bin", "mingw64/bin", "mingw/bin"):
            yield base / relative
    if sys.platform == "win32":
        drives = dict.fromkeys([os.environ.get("SystemDrive", "C:"), app.drive])
        for drive in drives:
            if not drive:
                continue
            for relative in ("msys64/ucrt64/bin", "msys64/mingw64/bin", "mingw64/bin", "MinGW/bin", "GCC/mingw64/bin", "Program Files/CodeBlocks/MinGW/bin"):
                yield Path(drive + "/") / relative


def resolve_tools(tools):
    result = {}
    bins = list(compiler_bins())
    for key, default in (("cpp", "g++"), ("python", "python"), ("gdb", "gdb")):
        value = str(tools.get(key) or default).strip().strip('"') or default
        found = shutil.which(value)
        if found:
            value = str(Path(found).resolve())
        elif value == default and key in ("cpp", "gdb"):
            candidates = list(bins)
            if key == "gdb" and result.get("cpp"):
                candidates.insert(0, Path(result["cpp"]).parent)
            for directory in candidates:
                candidate = directory / (default + (".exe" if sys.platform == "win32" else ""))
                if candidate.is_file():
                    value = str(candidate.resolve())
                    break
        result[key] = value
    return result
