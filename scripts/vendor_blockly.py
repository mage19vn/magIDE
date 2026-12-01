"""Verify bundled Blockly, or vendor a pinned npm archive without installing Node dependencies."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile

ROOT=Path(__file__).resolve().parents[1]
TARGET=ROOT/'apps/desktop/assets/blockly/vendor'
VERSION='13.5.0'


def verify():
    manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('version')!=VERSION:raise ValueError('Phiên bản Blockly không khớp '+VERSION)
    for name,digest in manifest['files'].items():
        path=(TARGET/name).resolve()
        if not path.is_relative_to(TARGET.resolve())or not path.is_file()or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Tài nguyên Blockly thiếu/sai hash: '+name)
    print('Blockly '+VERSION+' offline: '+str(len(manifest['files']))+' files verified')


def vendor(archive):
    TARGET.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive)as tar:
        package=json.load(tar.extractfile('package/package.json'))
        if package['name']!='blockly'or package['version']!=VERSION:raise ValueError('Cần gói npm blockly@'+VERSION)
        for member in tar.getmembers():
            rel=member.name.removeprefix('package/')
            if rel in('blockly_compressed.js','blocks_compressed.js','msg/vi.js','msg/en.js','LICENSE')or rel.startswith('media/'):
                path=(TARGET/rel).resolve()
                if not member.isfile()or not path.is_relative_to(TARGET.resolve()):continue
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(tar.extractfile(member).read())
        files={str(p.relative_to(TARGET)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in TARGET.rglob('*')if p.is_file()and p.name!='manifest.json'}
        (TARGET/'manifest.json').write_text(json.dumps(dict(package='blockly',version=VERSION,license=package['license'],tarball_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),files=files),indent=2),encoding='utf-8')
    verify()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--archive',type=Path);args=parser.parse_args()
    if args.archive:vendor(args.archive)
    else:verify()
