"""Package with absolute resource paths (spec files live under build/, not the repository root)."""
from pathlib import Path
import importlib.metadata
import os
import shutil
import subprocess
import sys
import argparse

ROOT=Path(__file__).resolve().parents[1]
DATA=[('apps/desktop/theme.qss','apps/desktop'),('apps/desktop/ui','apps/desktop/ui'),('apps/desktop/assets','apps/desktop/assets'),
      ('apps/desktop/debug_worker.py','apps/desktop'),('apps/desktop/blockly/runtime.py','apps/desktop/blockly'),
      ('build/embedded-python','python'),('examples/contests','examples/contests'),('examples/problems','examples/problems'),('examples/author','examples/author'),
      ('build/licenses','licenses'),('THIRD_PARTY_NOTICES.md','.'),('docs/blockly.md','docs'),('docs/screenshots','docs/screenshots'),
      ('docs/reports/M3.6.md','docs/reports'),('docs/features/M3.6-blockly.md','docs/features'),
      ('docs/online.md','docs'),('docs/reports/M4.1.md','docs/reports'),('docs/features/M4-online-submission.md','docs/features'),
      ('docs/workbench.md','docs'),('docs/reports/M4.2.md','docs/reports'),('docs/reports/M4.3.md','docs/reports'),('docs/reports/M4.4.md','docs/reports'),('docs/reports/M4.5.md','docs/reports'),('docs/reports/M4.6.md','docs/reports'),('docs/features/AG1-agent.md','docs/features'),('docs/features/M4.2-uiux-workbench.md','docs/features')]
DATA += [('docs/popup-controls.md','docs'),('docs/ui-config.md','docs'),('config/ui.example.json','config')]
DATA += [('docs/submission-progress.md','docs'),('config/ui.theme.example.json','config'),
         ('config/ui.sublime.example.json','config')]
DATA += [('docs/mgj.md','docs'),('docs/terminal.md','docs'),('docs/bundled-contests.md','docs'),('docs/contests.md','docs')]
DATA += [('docs/settings.md', 'docs'), ('docs/reports/workspace-and-contest-performance.md', 'docs/reports')]
DATA += [('scripts/authorize_teacher.ps1', 'scripts'), ('docs/exam-lan.md', 'docs')]
DATA += [('docs/thi-lan.pdf', 'docs'), ('docs/thi-lan-hoc-sinh.pdf', 'docs'),
         ('docs/thi-lan-giao-vien.pdf', 'docs')]
DATA += [('docs/gam.md', 'docs'), ('docs/reports/M4.7.md', 'docs/reports'),
         ('docs/reports/M4.8.md', 'docs/reports'),
         ('docs/reports/M4.8.1.md', 'docs/reports'),
         ('docs/design/gam/preview.html', 'docs/design/gam'), ('docs/design/gam/PROMPTS.md', 'docs/design/gam')]

if __name__=='__main__':
    if sys.platform != 'win32' or sys.maxsize <= 2**32:
        raise SystemExit('MagIDE Windows releases require 64-bit Python on Windows.')
    # Check curated assets before spending time building the portable application.
    sys.path.insert(0,str(ROOT))
    from apps.desktop.contest_library import read_catalog
    _, catalog_errors = read_catalog(ROOT/'examples/contests')
    if catalog_errors:
        raise SystemExit('Invalid bundled contests: ' + ' | '.join(catalog_errors))
    os.environ.setdefault('PYINSTALLER_CONFIG_DIR', str(ROOT/'build/pyinstaller-cache'))
    parser=argparse.ArgumentParser(description='Build the MagIDE portable app')
    parser.add_argument('--dist-root',type=Path,default=ROOT/'dist')
    options=parser.parse_args()
    # A separate executable can wait for the UI to exit without locking Qt or its Python DLL.
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onefile', '--windowed',
                    '--name', 'MagIDEUpdater', '--distpath', str(ROOT/'build/updater'),
                    '--workpath', str(ROOT/'build/updater-work'), '--specpath', str(ROOT/'build'),
                    str(ROOT/'scripts/update_helper.py')], cwd=ROOT, check=True)
    for package in('PySide6-Essentials','PySide6-Addons','PySide6-WebEngine','shiboken6','pywinpty','pyte','wcwidth','cryptography','cffi','pycparser'):
        distribution=importlib.metadata.distribution(package)
        for item in distribution.files or[]:
            if '/licenses/'in str(item).replace('\\','/') or Path(item).name.upper().startswith(('LICENSE','COPYING','NOTICE')):
                target=ROOT/'build/licenses'/package/Path(item).name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(distribution.locate_file(item),target)
    args=[sys.executable,'-m','PyInstaller','--noconfirm','--windowed','--onedir','--name','MagIDE',
          '--icon',str(ROOT/'apps/desktop/assets/branding/magide-icon.ico'),
          '--specpath',str(ROOT/'build'),'--distpath',str(options.dist_root.resolve()),'--workpath',str(ROOT/'build/pyinstaller'),
          '--paths',str(ROOT),'--additional-hooks-dir',str(ROOT/'installer/hooks'),
          '--collect-all','winpty','--collect-all','wcwidth']
    for source,target in DATA:args+=['--add-data',str(ROOT/source)+os.pathsep+target]
    args+=['--add-binary',str(ROOT/'build/updater/MagIDEUpdater.exe')+os.pathsep+'.']
    args+=['--add-binary',str(ROOT/'target/release/magide-core.exe')+os.pathsep+'.',str(ROOT/'run.py')]
    raise SystemExit(subprocess.call(args,cwd=ROOT))
