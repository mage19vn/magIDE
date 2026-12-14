"""Snapshot tracked source plus reviewed changes without changing inaccessible workspace files."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
UNTRACKED_PREFIXES = ('apps/', 'scripts/', 'docs/', 'config/', 'installer/', '.github/')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True)
    options = parser.parse_args()
    output = options.output.resolve()
    if not output.is_relative_to(ROOT / 'build'):
        parser.error('Source snapshot must be created inside this workspace build directory.')
    output.mkdir(parents=True, exist_ok=False)
    archive = subprocess.check_output(['git', 'archive', '--format=tar', 'HEAD'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(output, filter='data')
    changes = subprocess.check_output(['git', 'ls-files', '--modified', '--others', '--exclude-standard', '-z'], cwd=ROOT)
    tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0'))
    overlaid, preserved, excluded = [], [], []
    for name in dict.fromkeys(changes.decode().split('\0')):
        if not name:
            continue
        if name not in tracked and not name.startswith(UNTRACKED_PREFIXES) and name != 'requirements-macos-build.txt':
            excluded.append(name)
            continue
        source = ROOT / name
        try:
            accessible = source.is_file()
            if accessible:
                target = output / name
                if not target.resolve().is_relative_to(output):
                    raise ValueError(f'Snapshot path escapes output: {name}')
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                overlaid.append(name)
            elif name in tracked:
                preserved.append(name)
        except (PermissionError, FileNotFoundError):
            preserved.append(name)
    options.archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(options.archive, 'x', zipfile.ZIP_DEFLATED) as archive:
        for path in output.rglob('*'):
            if path.is_file():
                archive.write(path, path.relative_to(output).as_posix())
    report = dict(base_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                  overlaid=overlaid, preserved_from_git=preserved, excluded_untracked=excluded)
    report['archive_sha256'] = hashlib.sha256(options.archive.read_bytes()).hexdigest()
    options.archive.with_suffix('.zip.sha256').write_text(f'{report["archive_sha256"]}  {options.archive.name}\n')
    options.archive.with_suffix('.inputs.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(dict(snapshot=str(output), archive=str(options.archive),
                          preserved_from_git=preserved, excluded_untracked=excluded), indent=2))


if __name__ == '__main__':
    main()
