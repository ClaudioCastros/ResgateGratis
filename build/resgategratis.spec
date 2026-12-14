# -*- mode: python ; coding: utf-8 -*-
# Build:  .venv\Scripts\pyinstaller build\resgategratis.spec --noconfirm --distpath dist --workpath build\tmp
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

RAIZ = Path(SPECPATH).parent
VERSAO = re.search(r'"(.+?)"', (RAIZ / "resgategratis" / "__init__.py").read_text()).group(1)
numeros = tuple(int(n) for n in VERSAO.split(".")) + (0,)

info_versao = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numeros, prodvers=numeros),
    kids=[
        StringFileInfo([StringTable("041604B0", [
            StringStruct("ProductName", "Resgate Grátis"),
            StringStruct("FileDescription", "Resgate Grátis - pega sozinho os jogos grátis da Steam, Epic e GOG"),
            StringStruct("FileVersion", VERSAO),
            StringStruct("ProductVersion", VERSAO),
            StringStruct("OriginalFilename", "ResgateGratis.exe"),
            StringStruct("LegalCopyright", "© ClaudioCastros · github.com/ClaudioCastros/ResgateGratis"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
    ],
)

a = Analysis(
    [str(RAIZ / "build" / "entrada.py")],
    pathex=[str(RAIZ)],
    datas=[(str(RAIZ / "resgategratis" / "recursos"), "resgategratis/recursos")],
    # rich carrega tabelas unicode e estilos de spinner dinamicamente
    hiddenimports=collect_submodules("rich") + collect_submodules("winotify"),
    excludes=["tkinter", "PIL", "pytest", "unittest", "pydoc"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ResgateGratis",
    icon=str(RAIZ / "resgategratis" / "recursos" / "icone.ico"),
    version=info_versao,
    console=True,
    upx=False,  # UPX aumenta os alarmes falsos de antivírus
)
coll = COLLECT(exe, a.binaries, a.datas, name="ResgateGratis", upx=False)
