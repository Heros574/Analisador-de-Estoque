# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

block_cipher = None

RAIZ = Path(SPECPATH).resolve()
ICONE = RAIZ / 'installer' / 'app.ico'
# Metadados de versão (filevers/prodvers e FileVersion/ProductVersion) do
# executável. O conteúdo é gerado por scripts/gerar_version_info.py a partir da
# versão canônica em src/gestao_estoque/versao.py; scripts/build_instalador.ps1
# regenera este arquivo antes de chamar o PyInstaller.
VERSAO_INFO = RAIZ / 'installer' / 'version_info.txt'

# Recursos embutidos no pacote: planilha de seed para a primeira execução
# em máquinas que não têm o repositório (cai em sys._MEIPASS no .exe).
# O nome do arquivo NÃO é fixado aqui: qualquer .xlsm de data/samples (inclusive
# em subpastas) é embutido, e o bootstrap procura pelo nome declarado em
# src/gestao_estoque/config.py (EXCEL_PADRAO_NOMES).
added_files = [
    (str(p.relative_to(RAIZ)).replace(os.sep, '/'), 'data/samples')
    for p in sorted((RAIZ / 'data' / 'samples').rglob('*.xlsm'))
] + [
    # Logotipo da marca (lido por gestao_estoque.ui.recursos).
    ('src/gestao_estoque/ui/assets',
     'gestao_estoque/ui/assets'),
    # Bundle estático do front-end React (gerado por `npm run build` em frontend/).
    ('src/gestao_estoque/ui/web',
     'gestao_estoque/ui/web'),
]

a = Analysis(
    ['src\\gestao_estoque\\main.py'],
    pathex=[str(RAIZ / 'src')],
    binaries=[],
    datas=added_files,
    hiddenimports=[
        'matplotlib.backends.backend_qtagg',
        'openpyxl',
        'xlrd',
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtWebChannel',
        'PySide6.QtWebEngineWidgets',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pandas'],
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
    icon=str(ICONE) if ICONE.exists() else None,
    version=str(VERSAO_INFO) if VERSAO_INFO.exists() else None,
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
