# Separate macOS bundle; never used by the Windows packaging script.
import json
from pathlib import Path

root = Path(SPECPATH).resolve().parents[1]
config = json.loads((root / 'build/macos/bundle-inputs.json').read_text())
a = Analysis([str(root / 'run.py')], pathex=[str(root)],
             binaries=[(config['core'], '.')], datas=config['datas'],
             hiddenimports=['PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore'],
             hookspath=[str(root / 'installer/hooks')], excludes=['winpty'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='MagIDE',
          debug=False, strip=False, upx=False, console=False,
          target_arch='arm64', argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='MagIDE')
app = BUNDLE(coll, name='MagIDE.app', icon=config['icon'],
             bundle_identifier='vn.mage.magide', version=config['version'],
             info_plist={'CFBundleDisplayName': 'MagIDE',
                         'CFBundleShortVersionString': config['version'],
                         'LSMinimumSystemVersion': '15.1',
                         'NSHighResolutionCapable': True,
                         'NSPrincipalClass': 'NSApplication',
                         'NSHumanReadableCopyright': 'MagIDE contributors'})
