"""
Autoteste do aplicativo: `AcessiLab.exe --verificar`.

Para que serve: provar, num computador qualquer, que o pacote funciona sozinho
-- sem Python, sem Node, sem Playwright instalados. E o teste que importa,
porque o aplicativo pode funcionar na maquina de quem o montou so porque ela
ja tem tudo.

Sem janela nenhuma. Analisa de verdade, pelo mesmo caminho que a tela usa
(POST /analisar e depois /analisar/status), tres coisas:

  1. um arquivo .html deste computador     (o caso do estudante iniciante)
  2. o mesmo arquivo servido em localhost   (o caso do Live Server)
  3. um site publico                        (precisa de internet; so avisa)

A pagina de teste tem uma imagem sem texto alternativo de proposito: se a
analise nao encontrar a regra `image-alt`, alguma coisa esta errada.

O resultado vai para o registro (acessilab.log) e para uma caixa de mensagem.
"""

import functools
import http.server
import json
import tempfile
import threading
import time
import urllib.request
from pathlib import Path


PAGINA_DE_TESTE = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>Pagina de teste do AcessiLab</title></head>
<body>
  <main>
    <h1>Pagina de teste</h1>
    <img src="foto.png">
  </main>
</body>
</html>
"""


def _pedir(endereco: str, corpo=None, tempo_s: float = 10):
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    pedido = urllib.request.Request(
        endereco,
        data=dados,
        headers={"Content-Type": "application/json"} if dados else {},
        method="POST" if dados else "GET",
    )
    with urllib.request.urlopen(pedido, timeout=tempo_s) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def analisar(base: str, url: str, limite_s: float = 150) -> dict:
    """Faz o que a tela faz: pede a analise e pergunta ate terminar."""
    ticket = _pedir(base + "/analisar", {"url": url})["ticket_id"]
    fim = time.monotonic() + limite_s

    while time.monotonic() < fim:
        status = _pedir(f"{base}/analisar/status/{ticket}")
        if status["estado"] == "SUCCESS":
            return status["resultado"]
        if status["estado"] == "FAILURE":
            return {"status": "erro", "mensagem": status.get("mensagem", "falha")}
        time.sleep(0.5)

    return {"status": "erro", "mensagem": f"passou de {limite_s:.0f}s"}


def _servir_pasta(pasta: Path):
    """Um servidor de site local, como o Live Server do VS Code faz."""
    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_args):
            pass

    servidor = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Silencioso, directory=str(pasta))
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def _resumo(resultado: dict) -> str:
    if resultado.get("status") != "sucesso":
        return f"FALHOU: {resultado.get('mensagem')}"

    regras = sorted({erro["id"] for erro in resultado.get("erros", [])})
    return f"ok, {resultado['total_erros']} problema(s): {', '.join(regras) or 'nenhum'}"


def verificar(base: str) -> tuple:
    """Devolve (passou, texto do relatorio)."""
    linhas = []
    passou = True

    saude = _pedir(base + "/health")
    linhas.append(f"Saude: {saude['status']} (ambiente: {saude['ambiente']})")
    if saude.get("ambiente") != "aplicativo":
        passou = False

    with tempfile.TemporaryDirectory(prefix="acessilab-teste-") as pasta:
        pasta = Path(pasta)
        (pasta / "index.html").write_text(PAGINA_DE_TESTE, encoding="utf-8")

        # 1. Arquivo do computador, colado do jeito que o Explorer mostra.
        resultado = analisar(base, str(pasta / "index.html"))
        achou = any(e["id"] == "image-alt" for e in resultado.get("erros", []))
        linhas.append(f"Arquivo .html local: {_resumo(resultado)}")
        passou = passou and achou

        # 2. O mesmo arquivo em localhost.
        servidor = _servir_pasta(pasta)
        try:
            endereco = f"http://localhost:{servidor.server_address[1]}/"
            resultado = analisar(base, endereco)
            achou = any(e["id"] == "image-alt" for e in resultado.get("erros", []))
            linhas.append(f"Site em localhost: {_resumo(resultado)}")
            passou = passou and achou
        finally:
            servidor.shutdown()

    # 3. Site publico. Sem internet nao e defeito do pacote: so avisa.
    # Usa w3.org/WAI em vez de example.com porque alguns provedores domesticos
    # nao resolvem dominios de exemplo.
    resultado = analisar(base, "https://www.w3.org/WAI/")
    linhas.append(f"Site publico (precisa de internet): {_resumo(resultado)}")

    linhas.insert(0, "AUTOTESTE: PASSOU" if passou else "AUTOTESTE: FALHOU")
    return passou, "\n".join(linhas)
