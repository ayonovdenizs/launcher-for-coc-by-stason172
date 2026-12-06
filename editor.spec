# Build separately: pyinstaller editor.spec --noconfirm
from pathlib import Path
ROOT = Path(SPECPATH)
a = Analysis([str(ROOT / 'config_editor.py')], pathex=[str(ROOT)], binaries=[], datas=[(str(ROOT / "assets/background.jpg"), "assets"),
                                                       (str(ROOT / "assets/icon.ico"), "assets")],
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='Launcher-Config-Editor',
          debug=False, strip=False, upx=True, console=False, icon=str(ROOT / 'assets/icon.ico'))
