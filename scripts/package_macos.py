"""Sign inside-out, verify the relocated bundle, then create an optional notarized DMG."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop.version import APP_VERSION


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def macho(path):
    with path.open('rb') as stream:
        return stream.read(4) in (b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe', b'\xca\xfe\xba\xbe',
                                  b'\xfe\xed\xfa\xcf', b'\xbe\xba\xfe\xca', b'\xca\xfe\xba\xbf')


def sign_bundle(app, identity):
    # Use the entitlements shipped by the exact pinned Qt WebEngine wheel.
    entitlements = next(app.rglob('QtWebEngineProcess.entitlements'), None)
    if entitlements is None:
        raise RuntimeError('Missing QtWebEngineProcess.entitlements; refuse to guess helper permissions.')
    permissions = plistlib.loads(entitlements.read_bytes())
    if not isinstance(permissions, dict):
        raise RuntimeError('Invalid Qt helper entitlements')
    candidates = [p for p in app.rglob('*') if not p.is_symlink() and p.is_file() and macho(p)]
    if not candidates:
        raise RuntimeError('No Mach-O executables in bundle')
    for path in candidates:
        run('lipo', '-verify_arch', 'arm64', path)
    containers = [p for p in app.rglob('*') if not p.is_symlink() and p.is_dir()
                  and p.suffix in ('.framework', '.app')]
    for path in sorted(candidates + containers, key=lambda p: len(p.parts), reverse=True) + [app]:
        args = ['codesign', '--force', '--sign', identity]
        if identity != '-':
            args += ['--timestamp', '--options', 'runtime']
        if path.name in ('QtWebEngineProcess', 'QtWebEngineProcess.app'):
            args += ['--entitlements', entitlements]
        run(*args, path)
    run('codesign', '--verify', '--deep', '--strict', '--verbose=2', app)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=ROOT / 'dist/macos/MagIDE.app')
    parser.add_argument('--identity', default='-', help='Developer ID identity; default ad-hoc internal preview')
    parser.add_argument('--notary-profile', help='Existing notarytool keychain profile; secrets never enter this script')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist/macos')
    options = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('Signing and hdiutil require macOS.')
    if options.notary_profile and options.identity == '-':
        parser.error('Notarization requires a Developer ID identity.')
    app = options.app.resolve()
    if app.name != 'MagIDE.app' or not (app / 'Contents/MacOS/MagIDE').is_file():
        parser.error('Expected a complete MagIDE.app bundle.')
    sign_bundle(app, options.identity)
    # Tests run AFTER signing and from a different path, checking signature remains valid.
    run(sys.executable, ROOT / 'scripts/verify_macos_bundle.py', '--app', app)
    output = options.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    dmg = output / f'MagIDE-{APP_VERSION}-macos-arm64.dmg'
    if dmg.exists():
        parser.error(f'Output already exists: {dmg}; choose a fresh --output directory.')
    with tempfile.TemporaryDirectory(prefix='MagIDE DMG ') as folder:
        stage = Path(folder)
        run('ditto', app, stage / 'MagIDE.app')
        (stage / 'Applications').symlink_to('/Applications', target_is_directory=True)
        shutil.copyfile(ROOT / 'docs/macos-release.md', stage / 'README.md')
        run('hdiutil', 'create', '-volname', f'MagIDE {APP_VERSION}', '-srcfolder', stage,
            '-format', 'UDZO', '-ov', dmg)
    if options.identity != '-':
        run('codesign', '--force', '--sign', options.identity, '--timestamp', dmg)
    if options.notary_profile:
        result = run('xcrun', 'notarytool', 'submit', dmg, '--keychain-profile', options.notary_profile,
                     '--wait', '--output-format', 'json', capture_output=True, text=True)
        report = json.loads(result.stdout)
        (output / 'notarization.json').write_text(json.dumps(report, indent=2))
        if report.get('status') != 'Accepted':
            raise RuntimeError('Notarization was not Accepted; do not distribute this DMG.')
        run('xcrun', 'stapler', 'staple', dmg)
        run('xcrun', 'stapler', 'validate', dmg)
        run('spctl', '--assess', '--type', 'open', '--context', 'context:primary-signature', dmg)
    with dmg.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    (output / (dmg.name + '.sha256')).write_text(f'{digest}  {dmg.name}\n')
    (output / 'release-status.json').write_text(json.dumps(dict(
        version=APP_VERSION, architecture='arm64', minimum_macos='15.1',
        signed=options.identity != '-', notarized=bool(options.notary_profile),
        channel='internal-preview', sha256=digest), indent=2))
    print(dmg)


if __name__ == '__main__':
    main()
