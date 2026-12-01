# Bundled components

MagIDE's portable build includes the components below. The packaging script copies
the license files provided by the installed distributions into `_internal/licenses`.

| Component | Version in this build | Included notice |
| --- | --- | --- |
| Blockly | 13.5.0 | `apps/desktop/assets/blockly/vendor/LICENSE`, package manifest with hashes |
| CPython | 3.12.10 | `python/LICENSE.txt` in the portable runtime |
| PySide6 Essentials / Addons | 6.12.0 | License files from their installed package metadata |
| PySide6 WebEngine | 6.12.0.140 | License files from its installed package metadata |
| Shiboken6 | 6.12.0 | License files from its installed package metadata |

Qt libraries, plugins, WebEngine helper, locales and resources are collected by
PyInstaller's Qt hooks. The runtime uses the versions recorded by those packages.
The Blockly vendor manifest also records the original npm archive SHA256.
No Node/npm runtime is bundled or required by MagIDE.
