"""Windows integration: real installer, packaged updater, relaunch and uninstall.

Compiles a separate test AppId from the production script. The payload is the real
bundle; only the identity and relaunch arguments differ. Never publishes assets.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop.version import APP_VERSION
from scripts.build_installer import find_iscc

TEST_APP_ID = "MagIDE-Installer-Smoke-Test_is1"


def check_registration():
    import winreg
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{TEST_APP_ID}"
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ | view):
                return True
        except FileNotFoundError:
            pass
    return False


def run(command, log, *, env=None, timeout=300):
    # Installer and Qt smoke processes must not open interactive windows in CI.
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    with log.open("w", encoding="utf-8") as output:
        subprocess.run([str(item) for item in command], check=True, timeout=timeout,
                       stdout=output, stderr=subprocess.STDOUT, env=env,
                       startupinfo=startup, creationflags=subprocess.CREATE_NO_WINDOW)


def require_report(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("status") != "ok" or data.get("version") != APP_VERSION or data.get("core") is not True:
        raise AssertionError(f"Installed application smoke failed: {data}")


def test_installer(source, output, iscc=None):
    if sys.platform != "win32":
        raise SystemExit("Installer integration requires Windows x64.")
    if check_registration():
        raise SystemExit("A previous MagIDE Installer Smoke Test is installed. Uninstall it before retrying.")
    source, output = source.resolve(), output.resolve()
    for name in ("MagIDE.exe", "_internal/MagIDEUpdater.exe", "_internal/magide-core.exe"):
        if not (source / name).is_file():
            raise SystemExit(f"Incomplete application bundle: {source / name}")
    compiler = find_iscc(iscc)
    if compiler is None:
        raise SystemExit("Inno Setup compiler missing.")
    output.mkdir(parents=True, exist_ok=True)
    # Keep all evidence, including failure logs. Every run owns a fresh directory.
    work = Path(tempfile.mkdtemp(prefix="installer-smoke-", dir=output))
    install = work / "MagIDE install with spaces"
    restart_report = work / "relaunch.json"
    name = f"MagIDE-Setup-{APP_VERSION}-windows-x64.exe"
    report = {"version": APP_VERSION, "work_dir": str(work), "checks": [], "status": "failed"}
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    uninstall = install / "unins000.exe"
    print(f"Installer integration evidence: {work}", flush=True)
    try:
        run([compiler, f"/DAppVersion={APP_VERSION}", f"/DSourceDir={source}",
             f"/DOutputDir={work}", "/DInstallerSmokeTest=1", f"/DSmokeReport={restart_report}",
             ROOT / "installer/MagIDE.iss"], work / "compile.log")
        setup = work / name
        run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/SP-", "/NORESTART",
             "/NOICONS", "/TASKS=", f"/DIR={install}", f"/LOG={work / 'install.log'}"],
            work / "install-process.log", env=env)
        if not check_registration():
            raise AssertionError("Test uninstall entry was not registered.")
        initial_report = work / "initial.json"
        run([install / "MagIDE.exe", "--smoke-test", "--smoke-report", initial_report],
            work / "initial-app.log", env=env, timeout=60)
        require_report(initial_report)
        report["checks"].append("install and real Rust/UI smoke")

        # User documents live outside the install directory and must survive both
        # update and uninstall. Editor recovery itself is tested in test_updates.py.
        documents = work / "user documents"
        documents.mkdir()
        draft = documents / "draft.py"
        draft.write_text("# Bản nháp cần giữ\nprint('preserved')\n", encoding="utf-8")
        original_draft = draft.read_bytes()
        core = install / "_internal/magide-core.exe"
        core.write_bytes(b"replacement required")
        cache = work / "update cache with spaces"
        cache.mkdir()
        cached_setup = cache / name
        shutil.copyfile(setup, cached_setup)
        helper = cache / "MagIDEUpdater.exe"
        shutil.copyfile(source / "_internal/MagIDEUpdater.exe", helper)
        with cached_setup.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        parent = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"],
                                  stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        updater = None
        try:
            updater = subprocess.Popen([str(helper), "--parent-pid", str(parent.pid),
                                        "--installer", str(cached_setup), "--sha256", digest,
                                        "--size", str(cached_setup.stat().st_size)],
                                       cwd=cache, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
            # Wait for evidence that the packaged helper actually reached the
            # parent wait; a slow onefile extraction must not make this pass.
            deadline = time.monotonic() + 45
            helper_log = cache / "updater.log"
            while not helper_log.exists() or "Waiting for MagIDE PID" not in helper_log.read_text(encoding="utf-8"):
                if updater.poll() is not None or time.monotonic() >= deadline:
                    raise AssertionError("Packaged updater did not reach the parent wait.")
                time.sleep(0.1)
            if core.read_bytes() != b"replacement required" or restart_report.exists():
                raise AssertionError("Installer ran before the parent exited.")
            parent.stdin.close()
            if parent.wait(timeout=10) != 0:
                raise AssertionError("Fixture parent failed.")
            if updater.wait(timeout=300) != 0:
                raise AssertionError(f"Packaged updater failed; see {helper_log}")
        finally:
            for process in (parent, updater):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=10)
            if parent.stdin and not parent.stdin.closed:
                parent.stdin.close()
        deadline = time.monotonic() + 60
        while not restart_report.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        require_report(restart_report)
        if cached_setup.exists():
            raise AssertionError("Successful updater did not remove its installer.")
        with core.open("rb") as installed_file, (source / "_internal/magide-core.exe").open("rb") as source_file:
            if hashlib.file_digest(installed_file, "sha256").digest() != hashlib.file_digest(source_file, "sha256").digest():
                raise AssertionError("Upgrade did not restore the bundled Rust core.")
        if draft.read_bytes() != original_draft:
            raise AssertionError("Update changed the user document.")
        report["checks"].append("packaged updater waits, verifies, replaces files and relaunches real app")
    except BaseException as error:
        report["error"] = str(error)
        raise
    finally:
        try:
            if uninstall.is_file():
                run([uninstall, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                     f"/LOG={work / 'uninstall.log'}"], work / "uninstall-process.log", env=env)
                if (install / "MagIDE.exe").exists() or check_registration():
                    raise AssertionError("Uninstall left the app or registration behind.")
                if "original_draft" in locals() and draft.read_bytes() != original_draft:
                    raise AssertionError("Uninstall changed the user document.")
                report["checks"].append("uninstall removes app and preserves user document")
            if "error" not in report:
                report["status"] = "ok"
        except BaseException as error:
            report["cleanup_error"] = str(error)
            raise
        finally:
            (work / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return work


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "dist/MagIDE")
    parser.add_argument("--output", type=Path, default=ROOT / "build")
    parser.add_argument("--iscc", type=Path)
    args = parser.parse_args()
    test_installer(args.source, args.output, args.iscc)
