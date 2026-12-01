"""Compile a per-user Inno Setup installer and write a SHA-256 sidecar."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop.version import APP_VERSION


def find_iscc(explicit=None):
    candidates = [explicit, os.environ.get("MAGIDE_ISCC"), shutil.which("ISCC.exe"),
                  ROOT / ".tools" / "inno" / "ISCC.exe"]
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            candidates.extend(Path(base) / f"Inno Setup {version}" / "ISCC.exe" for version in (7, 6))
    return next((Path(path) for path in candidates if path and Path(path).is_file()), None)


def build(source, output, iscc=None):
    compiler = find_iscc(iscc)
    if compiler is None:
        raise SystemExit("Inno Setup compiler missing. Install Inno Setup 6/7, or pass --iscc / set MAGIDE_ISCC.")
    source, output = source.resolve(), output.resolve()
    for relative in ("MagIDE.exe", "_internal/MagIDEUpdater.exe", "_internal/magide-core.exe"):
        if not (source / relative).is_file():
            raise SystemExit(f"Incomplete application bundle: {source / relative}")
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(compiler), f"/DAppVersion={APP_VERSION}", f"/DSourceDir={source}",
                    f"/DOutputDir={output}", str(ROOT / "installer/MagIDE.iss")], check=True)
    installer = output / f"MagIDE-Setup-{APP_VERSION}-windows-x64.exe"
    with installer.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    installer.with_suffix(".exe.sha256").write_text(f"{digest}  {installer.name}\n", encoding="ascii")
    print(f"Installer: {installer}")
    return installer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "dist/MagIDE")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/installer")
    parser.add_argument("--iscc", type=Path)
    options = parser.parse_args()
    build(options.source, options.output, options.iscc)
