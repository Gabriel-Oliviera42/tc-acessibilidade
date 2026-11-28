# -*- mode: python ; coding: utf-8 -*-
#
# Receita do PyInstaller para o AcessiLab para Windows.
#
# Nao rode o PyInstaller direto: use desktop\montar_aplicativo.ps1, que antes
# prepara a tela (npm run build) e o navegador de analise, e depois confere o
# resultado.
#
# O QUE VAI DENTRO
#   - o Python e as bibliotecas do backend, na versao do requirements.txt
#   - o codigo do backend (so os modulos .py, nunca o backend\.env)
#   - a tela montada (frontend\dist), em site\
#   - o Chromium das analises, em navegadores\
#
# "onedir" (uma pasta) e nao "onefile" (um .exe so) de proposito: o onefile se
# descompacta inteiro numa pasta temporaria toda vez que abre -- uns 300 MB a
# cada clique -- e e o formato que mais leva antivirus a desconfiar.

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

VERSAO = (1, 0, 0, 0)

RAIZ = Path(SPECPATH).resolve().parent
BACKEND = RAIZ / "backend"
DESKTOP = RAIZ / "desktop"
SITE = RAIZ / "frontend" / "dist"
NAVEGADORES = DESKTOP / "build" / "navegadores"

# So o Chromium sem janela, que e o que a analise usa. O ffmpeg (gravar video)
# e o winldd que o Playwright baixa junto nao servem para nada aqui.
chromium = sorted(NAVEGADORES.glob("chromium_headless_shell-*"))
if not chromium:
    raise SystemExit(
        "Chromium nao encontrado em desktop\\build\\navegadores. "
        "Rode desktop\\montar_aplicativo.ps1, que baixa ele antes."
    )

if not (SITE / "index.html").exists():
    raise SystemExit("frontend\\dist nao existe. Rode `npm run build` em frontend\\.")


def sem_testes(nome):
    # As partes de teste do Celery puxariam o pytest para dentro do pacote.
    return ".contrib" not in nome and ".testing" not in nome


modulos_escondidos = (
    # O uvicorn escolhe protocolo e laco de eventos pelo nome, em texto.
    collect_submodules("uvicorn")
    # O Celery tambem: "cache+memory://" vira um import feito em tempo de execucao.
    + collect_submodules("celery", filter=sem_testes)
    + collect_submodules("kombu", filter=sem_testes)
    + ["autoteste"]
)

a = Analysis(
    [str(DESKTOP / "acessilab.py")],
    pathex=[str(BACKEND), str(DESKTOP)],
    binaries=[],
    datas=[
        (str(SITE), "site"),
        (str(chromium[-1]), f"navegadores/{chromium[-1].name}"),
        # O axe.min.js, que e quem de fato procura os problemas na pagina.
        *collect_data_files("axe_playwright_python"),
    ],
    hiddenimports=modulos_escondidos,
    excludes=["pytest", "IPython", "matplotlib", "numpy", "pandas"],
    noarchive=False,
)

pyz = PYZ(a.pure)

versao = VSVersionInfo(
    ffi=FixedFileInfo(filevers=VERSAO, prodvers=VERSAO),
    kids=[
        StringFileInfo([
            StringTable("041604B0", [
                StringStruct("CompanyName", "Gabriel Lourenco de Oliveira - UNIFENAS"),
                StringStruct("FileDescription", "AcessiLab - analise de acessibilidade de sites"),
                StringStruct("FileVersion", ".".join(map(str, VERSAO))),
                StringStruct("ProductName", "AcessiLab"),
                StringStruct("ProductVersion", ".".join(map(str, VERSAO[:3]))),
                StringStruct("OriginalFilename", "AcessiLab.exe"),
                StringStruct("LegalCopyright", "Trabalho de Conclusao de Curso - Ciencia da Computacao"),
            ])
        ]),
        VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
    ],
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AcessiLab",
    icon=str(DESKTOP / "icone.ico"),
    version=versao,
    # Programa de janela: sem a tela preta do terminal atras.
    console=False,
    # UPX encolhe o .exe, mas e outro motivo classico de alarme falso de antivirus.
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="AcessiLab",
    upx=False,
)
