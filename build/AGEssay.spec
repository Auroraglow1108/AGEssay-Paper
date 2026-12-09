from pathlib import Path
import ssl

root = Path(SPECPATH).resolve().parent
assets = [(str(root / 'assets'), 'assets'), (str(root / 'icons'), 'icons')]
# Some Python builds require this trust-policy file beside the frozen ssl module.
trust_policy = Path(ssl.__file__).with_name('codex-rejected-cas.pem')
if trust_policy.is_file():
    assets.append((str(trust_policy), '.'))
a = Analysis(
    [str(root / 'source' / 'app.py')],
    pathex=[str(root / 'source')],
    binaries=[],
    datas=assets,
    excludes=['PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtNetwork'],
    noarchive=False,
)
a.binaries = [entry for entry in a.binaries if entry[0].lower() not in {'icuuc.dll', 'icudt78.dll'}]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='AGEssay',
    debug=False, strip=False, upx=False, console=False,
    icon=[str(root / 'icons' / 'AGEssay.ico')],
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='AGEssay')
