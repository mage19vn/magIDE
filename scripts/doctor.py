"""Avoid Python -c quoting differences between PowerShell 5 and 7."""
import sys
import os
import shutil

print(f"Python: {sys.executable}", flush=True)
try:
    from PySide6 import __version__
    from PySide6.QtWidgets import QApplication  # Verify the Widgets binding loads.
except ImportError as error:
    print(f"PySide6 unavailable: {error}", flush=True)
    raise SystemExit("Run dev.cmd setup to install requirements into .venv.") from None
print(f"PySide6: {__version__}", flush=True)
for title, setting, program in [("C++ compiler", "MAGIDE_CPP", "g++"), ("Python runtime", "MAGIDE_RUN_PYTHON", "python"), ("C++ debugger", "MAGIDE_GDB", "gdb")]:
    path = os.environ.get(setting) or shutil.which(program)
    print(f"{title}: {path or 'not found; configure in Chạy > Cấu hình công cụ'}", flush=True)
