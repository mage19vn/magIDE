"""Native arm64 .app build. Runtime provenance is pinned in config/macos-runtime.json."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'build/macos'


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, cwd=ROOT, **kwargs)


def prepare_runtime():
    pin = json.loads((ROOT / 'config/macos-runtime.json').read_text())
    archive = WORK / 'python-runtime.tar.gz'
    if not archive.exists():
        with urllib.request.urlopen(pin['url'], timeout=90) as response, archive.open('wb') as out:
            shutil.copyfileobj(response, out)
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != pin['sha256']:
        raise RuntimeError('Python runtime SHA-256 mismatch; remove build/macos/python-runtime.tar.gz and retry.')
    # Unique directory avoids reusing an extracted runtime modified by another build.
    destination = Path(tempfile.mkdtemp(prefix='runtime-', dir=WORK))
    with tarfile.open(archive) as source:
        source.extractall(destination, filter='data')
    runtime = destination / 'python'
    python = runtime / 'bin/python3'
    run(python, '-I', '-B', '-c',
        'import bdb,ssl,sqlite3,ctypes,platform,sys; '
        f'assert platform.machine()=="arm64"; assert platform.python_version()=="{pin["python"]}"; '
        'print(sys.version)')
    (WORK / 'runtime-provenance.json').write_text(json.dumps(pin, indent=2) + '\n')
    return runtime


def licenses():
    destination = WORK / 'licenses'
    for package in ('PySide6-Essentials', 'PySide6-Addons', 'PySide6-WebEngine',
                    'shiboken6', 'pyte', 'wcwidth', 'PyInstaller'):
        distribution = importlib.metadata.distribution(package)
        for item in distribution.files or []:
            name = str(item).replace('\\', '/')
            if '/licenses/' in name or Path(item).name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE')):
                target = destination / package / str(item).replace('../', '_parent_/')
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(distribution.locate_file(item), target)
    return destination


def make_icon():
    folder = WORK / 'MagIDE.iconset'
    folder.mkdir(exist_ok=True)
    source = ROOT / 'apps/desktop/assets/branding/magide-icon.png'
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            name = f'icon_{size}x{size}' + ('@2x' if scale == 2 else '') + '.png'
            run('sips', '-z', size * scale, size * scale, source, '--out', folder / name,
                stdout=subprocess.DEVNULL)
    icon = WORK / 'MagIDE.icns'
    run('iconutil', '-c', 'icns', folder, '-o', icon)
    return icon


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist-root', type=Path, default=ROOT / 'dist/macos')
    args = parser.parse_args()
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        parser.error('Run on a native Apple Silicon Mac with arm64 Python (no Rosetta).')
    WORK.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT))
    from apps.desktop.version import APP_VERSION
    from scripts.build_portable import DATA
    from apps.desktop.contest_library import read_catalog
    _, errors = read_catalog(ROOT / 'examples/contests')
    if errors:
        raise RuntimeError('Invalid bundled contests: ' + ' | '.join(errors))
    core = ROOT / 'target/aarch64-apple-darwin/release/magide-core'
    run('cargo', 'build', '--release', '--locked', '--target', 'aarch64-apple-darwin')
    runtime = prepare_runtime()
    import PySide6
    qt_entitlements = next(Path(PySide6.__file__).parent.rglob('QtWebEngineProcess.entitlements'), None)
    if qt_entitlements is None:
        raise RuntimeError('The pinned Qt wheel must provide QtWebEngineProcess.entitlements.')
    datas = [(str(ROOT / source), target) for source, target in DATA
             if source not in ('build/embedded-python', 'build/licenses')]
    datas += [(str(licenses()), 'licenses'),
              (str(qt_entitlements), 'licenses/QtWebEngine'),
              (str(ROOT / 'apps/desktop/pty_shell.py'), 'apps/desktop'),
              (str(WORK / 'runtime-provenance.json'), 'licenses'),
              (str(ROOT / 'docs/macos-release.md'), 'docs')]
    # Copy the runtime AFTER PyInstaller: its interpreter and stdlib are a separate
    # relocatable distribution, not GUI extension modules to rewrite or flatten.
    inputs = dict(core=str(core), datas=datas, icon=str(make_icon()), version=APP_VERSION)
    (WORK / 'bundle-inputs.json').write_text(json.dumps(inputs, indent=2))
    os.environ.setdefault('PYINSTALLER_CONFIG_DIR', str(WORK / 'pyinstaller-cache'))
    dist = args.dist_root.resolve()
    run(sys.executable, '-m', 'PyInstaller', '--noconfirm', '--distpath', dist,
        '--workpath', WORK / 'pyinstaller', ROOT / 'installer/macos/MagIDE.spec')
    app = dist / 'MagIDE.app'
    shutil.copytree(runtime, app / 'Contents/Resources/python', symlinks=True)
    # Both PyInstaller's Frameworks _MEIPASS and resource callers see the runtime.
    (app / 'Contents/Frameworks/python').symlink_to('../Resources/python', target_is_directory=True)
    print(f'Built {app}; run scripts/package_macos.py to sign and create the DMG.')


if __name__ == '__main__':
    main()
