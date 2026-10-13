# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

block_cipher = None

RAIZ = Path(SPECPATH).resolve()

# Recursos: ícones/opcionais (não existem agora, mas estrutura preparada)
added_files = []

a = Analysis(
    ['src\\gestao_estoque\\main.py'],
    pathex=[str(RAIZ / 'src')],
    binaries=[],
    datas=added_files,
    hiddenimports=[
        'matplotlib.backends.backend_qtagg',
        'openpyxl',
        'pandas',
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='GestaoEstoque',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # modo janela
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='GestaoEstoque',
)
