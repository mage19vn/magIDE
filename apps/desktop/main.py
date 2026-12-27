from .ui_config import apply_ui, initialize_ui, ui_config
import argparse
import os
from pathlib import Path
import sys
import traceback
import json

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication

from .theme import apply_theme
from .version import APP_VERSION

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_core_path():
    name = "magide-core.exe" if sys.platform == "win32" else "magide-core"
    if os.environ.get("MAGIDE_CORE_PATH"):
        return Path(os.environ["MAGIDE_CORE_PATH"]).resolve()
    candidates = [PROJECT_ROOT / "target" / "debug" / name, PROJECT_ROOT / "target" / "release" / name]
    if sys.platform == 'darwin':
        candidates += [PROJECT_ROOT / 'target/aarch64-apple-darwin' / mode / name
                       for mode in ('debug', 'release')]
    if getattr(sys, "frozen", False):
        candidates.insert(0, Path(sys._MEIPASS) / name)
    return next((path for path in candidates if path.is_file()), candidates[0])


def main(argv=None):
    if sys.platform == 'darwin':
        # Child interpreters must never create __pycache__ in the signed runtime.
        os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    parser = argparse.ArgumentParser(description="MagIDE M3 — PySide6 + Rust")
    parser.add_argument("--core", type=Path, help="Path to magide-core executable")
    parser.add_argument('--ui-config', type=Path, help='Use a user UI JSON file (stylesheet: same name with .qss)')
    parser.add_argument('--export-ui-config', type=Path, help='Export the default UI configuration and exit')
    parser.add_argument("--ui-smoke", action="store_true", help="Test UI without requiring Rust")
    parser.add_argument("--smoke-test", action="store_true", help="Test UI plus real Rust hello/ping")
    parser.add_argument('--release-smoke',action='store_true',help='Verify bundled contest, MGJ2, empty folder and real terminal')
    parser.add_argument('--blockly-smoke',action='store_true',help='Test offline Blockly canvas and real generator/reference pipeline')
    parser.add_argument('--online-smoke',action='store_true',help='Test the online page and source clipboard')
    parser.add_argument('--online-fixture-url',help='Loopback-only online smoke fixture URL')
    parser.add_argument('--gam-smoke', action='store_true', help='Check Gam sprites, orbiting cloud and optional multi-AI fixture')
    parser.add_argument('--gam-brain-smoke', action='store_true', help='Isolated native agent/Core/teacher fixture integration')
    parser.add_argument('--gam-fixture-url', help='Loopback-only Gam AI fixture URL')
    parser.add_argument('--smoke-report',type=Path,help='Write a JSON smoke report, including in windowed portable builds')
    args = parser.parse_args(argv)
    if args.export_ui_config:
        ui_config().export(args.export_ui_config)
        args.export_ui_config.with_suffix('.qss').write_text(ui_config().stylesheet(), encoding='utf-8')
        args.export_ui_config.with_suffix('.blockly.css').write_text((Path(__file__).parent/'assets/blockly/workspace.css').read_text(encoding='utf-8'),encoding='utf-8')
        return 0
    testing = args.release_smoke or args.ui_smoke or args.smoke_test or args.blockly_smoke or args.online_smoke or args.gam_smoke or args.gam_brain_smoke
    app = QApplication([sys.argv[0]])
    app.setOrganizationName("Mage")
    app.setApplicationName("MagIDE-PySide6")
    app.setApplicationVersion(APP_VERSION)
    app.setApplicationDisplayName('MagIDE')
    app.setStyle("Fusion")
    if testing and args.ui_config is None and not os.environ.get('MAGIDE_UI_CONFIG'):
        apply_ui(app)
    else:
        initialize_ui(app, args.ui_config)
    from .branding import app_icon
    app.setWindowIcon(app_icon())
    selected_theme = ui_config().data['appearance']['theme']
    apply_theme(app, selected_theme or (QSettings("Mage", "MagIDE-PySide6").value("appearance/theme", "dark") if not testing else "dark"))
    core_path = (args.core or default_core_path()).resolve()
    if not testing:
        from .exam_entry import resume_exam
        if resume_exam(app, core_path):
            return app.exec()
    if testing:
        from .main_window import MainWindow
        window = MainWindow(core_path, test_mode=True)
    else:
        from .startup import launch_window
        window = launch_window(app, core_path)
    app.aboutToQuit.connect(window.shutdown_autosave)
    if ui_config().errors:
        window.statusBar().showMessage('UI config: ' + '; '.join(ui_config().errors), 15000)
    def finish_blockly(success,data):
        if args.smoke_report:args.smoke_report.write_text(json.dumps(dict(status='ok'if success else'failed',version=APP_VERSION,**data),ensure_ascii=False,indent=2),encoding='utf-8')
        window.close();app.exit(0 if success else 1)

    def smoke():
        try:
            from .smoke import check_ui
            feature_checks = check_ui(window)
            print("PASS: PySide6 editor/save/open, docked workbench/runner/legacy/restore" + (", Rust hello/ping" if args.smoke_test else " (UI only)"), flush=True)
            from .theme_tokens import theme_name
            finish_blockly(True, {'core': bool(args.smoke_test), 'ui': {
                'theme': theme_name(), 'font_size': app.font().pointSize(),
                'input_title': window.panels['input'].titleBarWidget().title.text(),
                'config_errors': list(ui_config().errors),
                'feature_checks': feature_checks,
            }})
        except Exception:
            traceback.print_exc()
            finish_blockly(False, {'error': traceback.format_exc()})

    if testing:
        QTimer.singleShot(60000 if args.release_smoke else 120000 if args.gam_brain_smoke else 35000 if args.online_smoke or args.gam_smoke else 30000 if args.blockly_smoke else 10000, app, lambda: finish_blockly(False,{'error':'Smoke test timed out'})if args.release_smoke or args.blockly_smoke or args.online_smoke or args.gam_smoke or args.gam_brain_smoke else(print("FAIL: smoke test timed out", flush=True), app.exit(1)))
        if args.release_smoke:
            from .release_smoke import start
            window.core.became_ready.connect(lambda:start(window,finish_blockly))
        elif args.gam_brain_smoke:
            from .agent.smoke import start_brain
            window.core.became_ready.connect(lambda: start_brain(window, finish_blockly, args.gam_fixture_url))
        elif args.gam_smoke:
            from .agent.smoke import start
            window.core.became_ready.connect(lambda: start(window, finish_blockly, args.gam_fixture_url))
        elif args.online_smoke:
            from .online.smoke import start
            QTimer.singleShot(0,window,lambda:start(window,finish_blockly,args.online_fixture_url))
        elif args.blockly_smoke:
            from .blockly.smoke import start
            window.core.became_ready.connect(lambda:start(window,finish_blockly))
        elif args.smoke_test:
            window.core.became_ready.connect(window.core.ping)
            window.core.pong.connect(smoke)
        else:
            QTimer.singleShot(50, window, smoke)
    if testing:
        window.show()
    return app.exec()

