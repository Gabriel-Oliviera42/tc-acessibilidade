"""
AcessiLab para Windows -- o programa que a pessoa abre com dois cliques.

O QUE ELE FAZ
-------------
O aplicativo e o mesmo AcessiLab do site, rodando inteiro neste computador:

  1. prepara a configuracao do "modo aplicativo" (ver PLANO_MELHORIAS.md,
     Etapa 8) -- antes de carregar o backend, que le tudo ao ser importado;
  2. liga o backend num endereco que so este computador enxerga
     (127.0.0.1, numa porta livre qualquer);
  3. abre uma janela propria mostrando a tela do AcessiLab;
  4. quando a janela fecha, desliga tudo.

Nada de Redis, Docker, Python ou Node na maquina de quem baixou: tudo que o
programa precisa vai dentro da pasta dele, inclusive o navegador que faz a
analise.

RODAR DO CODIGO-FONTE (para desenvolver)
----------------------------------------
    backend\\.venv\\Scripts\\python.exe desktop\\acessilab.py

Usa a tela ja montada em frontend\\dist (rode `npm run build` antes) e o
Chromium que o Playwright baixou para esta maquina.

EMPACOTAR
---------
    powershell -ExecutionPolicy Bypass -File desktop\\montar_aplicativo.ps1
"""

import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path


NOME = "AcessiLab"

# Para onde vao as perguntas da IA. A chave do Gemini mora la, e nunca aqui.
# E o mesmo endereco publico do site.
URL_SERVIDOR_PADRAO = "http://129.121.43.216:8081"

EMPACOTADO = getattr(sys, "frozen", False)


def pasta_do_programa() -> Path:
    """
    Onde estao os arquivos que vieram com o programa.

    Empacotado pelo PyInstaller, ficam em sys._MEIPASS. Rodando do codigo-fonte,
    a referencia e a raiz do repositorio.
    """
    if EMPACOTADO:
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def pasta_do_usuario() -> Path:
    """
    Onde o programa pode escrever: fotos das paginas, registro, preferencias.

    Nao e a pasta do programa: se ela estiver em "Arquivos de Programas", o
    Windows nao deixa escrever ali sem permissao de administrador.
    """
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    pasta = Path(base) / NOME
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def abrir_registro(dados: Path) -> None:
    """
    Manda as mensagens do programa para um arquivo.

    Empacotado como programa de janela, nao existe terminal: sys.stdout e None,
    e o servidor web quebra na primeira linha que tenta escrever. Alem disso,
    quando alguem disser "nao funcionou", e esse arquivo que diz o porque.
    """
    if not EMPACOTADO:
        return

    registro = dados / "acessilab.log"

    # Sem isto o arquivo cresceria para sempre.
    if registro.exists() and registro.stat().st_size > 5 * 1024 * 1024:
        registro.unlink()

    arquivo = open(registro, "a", encoding="utf-8", buffering=1)
    sys.stdout = arquivo
    sys.stderr = arquivo
    print(f"\n===== {NOME} aberto em {time.strftime('%d/%m/%Y %H:%M:%S')} =====")


def preparar_ambiente(programa: Path, dados: Path) -> None:
    """
    A configuracao do modo aplicativo.

    Precisa acontecer ANTES de importar o backend: o core/config.py le as
    variaveis no momento em que e carregado, uma vez so.
    """
    site = programa / "site" if EMPACOTADO else programa / "frontend" / "dist"

    if not (site / "index.html").exists():
        raise RuntimeError(
            f"A tela do AcessiLab nao foi encontrada em {site}. "
            "Rode `npm run build` dentro de frontend/ antes."
        )

    os.environ.update({
        "MODO_APLICATIVO": "1",
        "EXECUTAR_SEM_FILA": "1",
        "ENVIRONMENT": "aplicativo",
        "PASTA_SITE": str(site),
        "PASTA_CAPTURAS": str(dados / "capturas"),
        # Tela e API no mesmo endereco: nenhum outro site precisa de acesso.
        "CORS_ORIGINS": "",
        # Nada de banco nem de chave de IA neste computador.
        "MONGO_URI": "",
        "GEMINI_API_KEY": "",
        "PYTHONUNBUFFERED": "1",
    })
    os.environ.setdefault("URL_SERVIDOR_ACESSILAB", URL_SERVIDOR_PADRAO)

    if EMPACOTADO:
        # O Chromium que veio dentro do pacote, e nao o de uma instalacao do
        # Playwright que esta maquina nao tem.
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(programa / "navegadores")
    else:
        sys.path.insert(0, str(programa / "backend"))

        # O mesmo Chromium que vai no pacote, se ja foi baixado.
        navegadores = programa / "desktop" / "build" / "navegadores"
        if navegadores.exists():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(navegadores))


def porta_livre() -> int:
    """Pede ao Windows uma porta que ninguem esteja usando."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ligar_backend(porta: int):
    """Liga o backend numa thread e devolve o servidor, para poder desliga-lo."""
    import uvicorn

    import main  # so agora: depende das variaveis de preparar_ambiente()

    config = uvicorn.Config(
        main.app,
        host="127.0.0.1",
        port=porta,
        log_level="info",
        # O backend ja configura o registro dele (core/logging_config.py).
        log_config=None,
    )
    servidor = uvicorn.Server(config)
    threading.Thread(target=servidor.run, name="backend", daemon=True).start()
    return servidor


def esperar_backend(endereco: str, limite_s: float = 30) -> bool:
    """Espera o backend responder. Abrir a janela antes mostraria uma pagina de erro."""
    fim = time.monotonic() + limite_s

    while time.monotonic() < fim:
        try:
            with urllib.request.urlopen(endereco + "/health", timeout=2) as resposta:
                if resposta.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)

    return False


def abrir_janela(endereco: str, dados: Path) -> None:
    """
    A janela do aplicativo, com o motor do Edge que ja vem no Windows.

    So volta quando a pessoa fecha a janela.
    """
    import webview

    webview.create_window(
        NOME,
        endereco,
        width=1320,
        height=880,
        min_size=(900, 620),
    )

    webview.start(
        # Sem isto cada abertura comecaria do zero: o tema escuro e a divisao
        # do painel, que a tela guarda no navegador, seriam esquecidos.
        private_mode=False,
        storage_path=str(dados / "janela"),
    )


def abrir_no_navegador(endereco: str) -> None:
    """
    Plano B, para um Windows sem o motor do Edge (raro, mas existe).

    Abre a tela no navegador padrao e mostra uma janelinha simples: fechar a
    janelinha fecha o AcessiLab. Sem ela, o programa ficaria rodando escondido
    ate o computador desligar.
    """
    import tkinter as tk
    import webbrowser

    webbrowser.open(endereco)

    raiz = tk.Tk()
    raiz.title(NOME)
    raiz.geometry("420x150")
    tk.Label(
        raiz,
        text=(
            "O AcessiLab esta aberto no seu navegador.\n\n"
            f"Endereco: {endereco}\n\n"
            "Feche esta janela para encerrar o AcessiLab."
        ),
        justify="center",
        padx=16,
        pady=16,
    ).pack(expand=True)
    raiz.mainloop()


def _avisar(mensagem: str, icone: int = 0x40) -> None:
    """Uma caixa de mensagem do Windows: sem terminal, print nao aparece para ninguem."""
    print(mensagem)
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, mensagem, NOME, icone)
    except Exception:
        pass


def avisar_erro(mensagem: str) -> None:
    _avisar(mensagem, icone=0x10)


def principal() -> int:
    dados = pasta_do_usuario()
    abrir_registro(dados)

    try:
        programa = pasta_do_programa()
        preparar_ambiente(programa, dados)

        porta = porta_livre()
        endereco = f"http://127.0.0.1:{porta}"
        servidor = ligar_backend(porta)

        if not esperar_backend(endereco):
            avisar_erro(
                "O AcessiLab nao conseguiu iniciar.\n\n"
                f"Os detalhes estao em {dados / 'acessilab.log'}"
            )
            return 1

        print(f"Backend no ar em {endereco}")

        if "--verificar" in sys.argv:
            import autoteste

            passou, relatorio = autoteste.verificar(endereco)
            print(relatorio)
            (dados / "autoteste.txt").write_text(relatorio, encoding="utf-8")
            if "--sem-aviso" not in sys.argv:
                if passou:
                    _avisar(relatorio)
                else:
                    avisar_erro(relatorio)
            servidor.should_exit = True
            return 0 if passou else 1

        try:
            abrir_janela(endereco, dados)
        except Exception:
            print("Nao consegui abrir a janela propria; usando o navegador.")
            traceback.print_exc()
            abrir_no_navegador(endereco)

        print("Janela fechada; desligando.")
        servidor.should_exit = True
        return 0

    except Exception as erro:
        traceback.print_exc()
        avisar_erro(
            f"O AcessiLab encontrou um erro e precisa fechar.\n\n{erro}\n\n"
            f"Os detalhes estao em {dados / 'acessilab.log'}"
        )
        return 1


if __name__ == "__main__":
    codigo = principal()
    sys.stdout.flush()
    # os._exit e nao sys.exit: uma analise que estivesse rodando deixaria a
    # thread dela segurando o processo aberto, sem janela nenhuma na tela.
    os._exit(codigo)
