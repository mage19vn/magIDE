"""Run MagIDE directly: python run.py (or dev.cmd run for the local venv)."""
import sys

try:
    from apps.desktop.main import main
except ModuleNotFoundError as error:
    if error.name and error.name.startswith("PySide6"):
        raise SystemExit(
            "PySide6 is missing for this Python interpreter.\n"
            "Run: python -m pip install -r requirements.txt\n"
            "Or on Windows: dev.cmd setup, then dev.cmd run"
        ) from None
    raise

if __name__ == "__main__":
    sys.exit(main())
