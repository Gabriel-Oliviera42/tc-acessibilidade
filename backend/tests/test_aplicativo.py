"""
Testes do modo aplicativo (Etapa 8 do PLANO_MELHORIAS.md).

O aplicativo para Windows faz a analise no computador da propria pessoa, e por
isso pode o que o servidor nao pode: abrir localhost e arquivos .html locais.

Estes testes cuidam dos DOIS lados dessa troca:

  - no aplicativo, o site que o estudante esta construindo PRECISA passar --
    e o motivo de o aplicativo existir;
  - no servidor, tudo continua recusado exatamente como antes. Um descuido
    aqui reabriria a rede da faculdade para qualquer visitante (Etapa 1.1).
"""

import dataclasses
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from core.url_guard import (
    endereco_e_desta_pessoa,
    normalizar_endereco_local,
    validar_url_para_analise,
)
from services import ia_remota


RAIZ_DO_PROJETO = Path(__file__).resolve().parent.parent.parent


def resolvedor_fixo(*enderecos):
    def _resolver(_hostname):
        return list(enderecos)
    return _resolver


PUBLICO = resolvedor_fixo("93.184.216.34")


# ---------------------------------------------------------------------------
# O servidor continua fechado
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url, ip",
    [
        ("http://localhost:5500/", "127.0.0.1"),
        ("http://127.0.0.1:3000/", "127.0.0.1"),
        ("http://[::1]:8080/", "::1"),
        ("http://192.168.0.10:5500/", "192.168.0.10"),
    ],
)
def test_servidor_continua_recusando_o_computador_local(url, ip):
    """
    O modo aplicativo e um parametro desligado por padrao. Quem nao o liga --
    o servidor -- tem de continuar recusando, com a mesma mensagem de codigo.
    """
    resultado = validar_url_para_analise(url, resolver=resolvedor_fixo(ip))

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


def test_servidor_aponta_o_aplicativo_quando_recusa_endereco_local():
    """Recusar sem dizer o que fazer deixa o estudante sem saida."""
    resultado = validar_url_para_analise(
        "http://localhost:5500/", resolver=resolvedor_fixo("127.0.0.1")
    )

    assert "aplicativo" in resultado.mensagem


@pytest.mark.parametrize(
    "url",
    [
        "file:///C:/Users/aluno/site/index.html",
        "C:\\Users\\aluno\\site\\index.html",
        '"C:\\Users\\aluno\\site\\index.html"',
        "C:/Users/aluno/site/index.html",
    ],
)
def test_servidor_recusa_arquivo_local_e_aponta_o_aplicativo(url):
    resultado = validar_url_para_analise(url, resolver=PUBLICO)

    assert resultado.permitido is False
    assert resultado.codigo == "arquivo_local"
    assert "aplicativo" in resultado.mensagem
    # Antes, "C:\..." caia em "precisa comecar com http://", que nao ajuda.
    assert "http://" not in resultado.mensagem


def test_modo_aplicativo_vem_desligado_por_padrao():
    from core.config import settings

    assert settings.modo_aplicativo is False


@pytest.mark.parametrize(
    "arquivo",
    [
        "docker-compose.yml",
        "docker-compose.prod.yml",
        "backend/.env.example",
        "backend/Dockerfile",
    ],
)
def test_nenhum_arquivo_do_servidor_liga_o_modo_aplicativo(arquivo):
    """
    Trava contra o descuido mais perigoso desta etapa: alguem copiar a
    configuracao do aplicativo para o servidor.

    Olha o valor, e nao so o nome: o .env.example precisa citar a variavel
    (todo ajuste e documentado), mas vazia.
    """
    import re

    caminho = RAIZ_DO_PROJETO / arquivo
    if not caminho.exists():
        pytest.skip(f"{arquivo} nao existe nesta copia")

    # Comentario pode citar "MODO_APLICATIVO=1" para explicar o perigo.
    linhas_de_configuracao = [
        linha
        for linha in caminho.read_text(encoding="utf-8").splitlines()
        if not linha.strip().startswith("#")
    ]

    valores = re.findall(
        r"MODO_APLICATIVO[\"']?[ \t]*[=:][ \t]*[\"']?([^\"'\s#]*)",
        "\n".join(linhas_de_configuracao),
    )

    ligados = [v for v in valores if v.lower() in ("1", "true", "yes", "sim", "on")]
    assert not ligados, f"{arquivo} liga o modo aplicativo: {ligados}"


# ---------------------------------------------------------------------------
# No aplicativo, os proprios sites passam
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url, ip",
    [
        ("http://localhost:5500/", "127.0.0.1"),       # Live Server do VS Code
        ("http://127.0.0.1:5173/", "127.0.0.1"),       # Vite
        ("http://localhost:3000/pagina", "127.0.0.1"), # React, Next
        ("http://[::1]:8080/", "::1"),
        ("http://192.168.0.10:5500/", "192.168.0.10"), # outro PC da casa
        ("http://10.0.0.7:8000/", "10.0.0.7"),         # rede da escola
    ],
)
def test_aplicativo_aceita_o_site_que_a_pessoa_esta_construindo(url, ip):
    resultado = validar_url_para_analise(
        url, resolver=resolvedor_fixo(ip), modo_aplicativo=True
    )

    assert resultado.permitido is True, resultado.mensagem


def test_aplicativo_continua_aceitando_sites_publicos():
    resultado = validar_url_para_analise(
        "https://www.w3.org/WAI/", resolver=PUBLICO, modo_aplicativo=True
    )

    assert resultado.permitido is True


@pytest.mark.parametrize(
    "url, ip",
    [
        ("http://169.254.169.254/", "169.254.169.254"),  # metadados de nuvem
        ("http://0.0.0.0:8000/", "0.0.0.0"),
        ("http://224.0.0.1/", "224.0.0.1"),             # multicast
    ],
)
def test_aplicativo_recusa_o_que_nao_e_site_de_ninguem(url, ip):
    resultado = validar_url_para_analise(
        url, resolver=resolvedor_fixo(ip), modo_aplicativo=True
    )

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


def test_aplicativo_ensina_a_trocar_o_0_0_0_0_por_localhost():
    """
    Servidor de desenvolvimento em Python mostra "Running on http://0.0.0.0".
    Quem esta comecando copia isso, e o navegador nao abre.
    """
    resultado = validar_url_para_analise(
        "http://0.0.0.0:8000/", resolver=resolvedor_fixo("0.0.0.0"), modo_aplicativo=True
    )

    assert "localhost" in resultado.mensagem


@pytest.mark.parametrize(
    "ip, esperado",
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("192.168.1.20", True),
        ("10.1.2.3", True),
        ("172.16.0.5", True),
        ("169.254.169.254", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("nao-e-ip", False),
    ],
)
def test_classifica_o_que_e_desta_pessoa(ip, esperado):
    assert endereco_e_desta_pessoa(ip) is esperado


# ---------------------------------------------------------------------------
# Arquivos .html do computador
# ---------------------------------------------------------------------------

@pytest.fixture
def site_local(tmp_path):
    """Uma pasta de site como a de quem esta comecando: index.html e um css."""
    pasta = tmp_path / "meu site"
    pasta.mkdir()
    (pasta / "index.html").write_text("<html><body>oi</body></html>", encoding="utf-8")
    (pasta / "estilo.css").write_text("body {}", encoding="utf-8")
    return pasta


def test_aplicativo_aceita_um_html_que_existe(site_local):
    url = (site_local / "index.html").as_uri()

    resultado = validar_url_para_analise(url, modo_aplicativo=True)

    assert resultado.permitido is True, resultado.mensagem


def test_aplicativo_avisa_quando_o_arquivo_nao_existe(site_local):
    url = (site_local / "nao-existe.html").as_uri()

    resultado = validar_url_para_analise(url, modo_aplicativo=True)

    assert resultado.permitido is False
    assert resultado.codigo == "arquivo_nao_encontrado"


def test_aplicativo_recusa_arquivo_que_nao_e_pagina(site_local):
    url = (site_local / "estilo.css").as_uri()

    resultado = validar_url_para_analise(url, modo_aplicativo=True)

    assert resultado.permitido is False
    assert resultado.codigo == "arquivo_nao_e_pagina"


def test_aplicativo_recusa_pasta_sem_index(tmp_path):
    resultado = validar_url_para_analise(tmp_path.as_uri(), modo_aplicativo=True)

    assert resultado.permitido is False
    assert "index.html" in resultado.mensagem


def test_aplicativo_recusa_arquivo_de_outra_maquina():
    """file://servidor/pasta e um compartilhamento de rede, nao este computador."""
    resultado = validar_url_para_analise(
        "file://servidor-da-escola/sites/index.html", modo_aplicativo=True
    )

    assert resultado.permitido is False


def test_caminho_do_explorer_vira_endereco_de_arquivo(site_local):
    caminho = str(site_local / "index.html")

    assert normalizar_endereco_local(caminho) == (site_local / "index.html").as_uri()


def test_caminho_com_aspas_do_copiar_como_caminho(site_local):
    caminho = '"' + str(site_local / "index.html") + '"'

    assert normalizar_endereco_local(caminho) == (site_local / "index.html").as_uri()


def test_pasta_do_site_vira_o_index_dela(site_local):
    assert normalizar_endereco_local(str(site_local)) == (site_local / "index.html").as_uri()


def test_caminho_com_espacos_e_acentos_funciona_no_aplicativo(tmp_path):
    pasta = tmp_path / "Avaliação de Acessibilidade"
    pasta.mkdir()
    arquivo = pasta / "página inicial.html"
    arquivo.write_text("<html><body>oi</body></html>", encoding="utf-8")

    uri = normalizar_endereco_local(f'"{arquivo}"')
    resultado = validar_url_para_analise(uri, modo_aplicativo=True)

    assert resultado.permitido is True, resultado.mensagem


@pytest.mark.parametrize(
    "texto",
    ["https://exemplo.com", "http://localhost:5500", "localhost:5500", "exemplo.com"],
)
def test_o_que_nao_e_caminho_volta_como_veio(texto):
    assert normalizar_endereco_local(texto) == texto


# ---------------------------------------------------------------------------
# A API em modo aplicativo
# ---------------------------------------------------------------------------

@pytest.fixture
def cliente_aplicativo(monkeypatch):
    """A API com o modo aplicativo ligado e a fila trocada por um duble."""
    enfileirados = []

    def enfileirar_falso(*_args, **kwargs):
        enfileirados.append(kwargs.get("args"))

    monkeypatch.setattr(
        main,
        "settings",
        dataclasses.replace(
            main.settings,
            # Os dois juntos, como o core/config.py monta no aplicativo.
            modo_aplicativo=True,
            executar_sem_fila=True,
            url_servidor_acessilab="http://servidor-de-teste:8081",
        ),
    )
    monkeypatch.setattr(main.tarefa_analisar_site, "apply_async", enfileirar_falso)

    main.limitador_analises.limpar_tudo()
    main.limitador_chat.limpar_tudo()

    with TestClient(main.app) as c:
        c.enfileirados = enfileirados
        yield c

    main.limitador_analises.limpar_tudo()
    main.limitador_chat.limpar_tudo()


def test_aplicativo_nao_limita_analises(cliente_aplicativo):
    """
    Quem corrige o proprio site analisa, muda uma linha, analisa de novo. No
    servidor o limite protege a maquina compartilhada; aqui a maquina e dela.
    """
    for _ in range(main.settings.rate_limit_analises + 5):
        resposta = cliente_aplicativo.post("/analisar", json={"url": "https://example.com"})
        assert resposta.status_code == 200


def test_aplicativo_converte_o_caminho_antes_de_analisar(cliente_aplicativo, site_local):
    caminho = str(site_local / "index.html")

    resposta = cliente_aplicativo.post("/analisar", json={"url": caminho})

    assert resposta.status_code == 200
    assert cliente_aplicativo.enfileirados == [[(site_local / "index.html").as_uri()]]


def test_chat_do_aplicativo_pergunta_ao_servidor(cliente_aplicativo, monkeypatch):
    """A chave do Gemini nao existe no aplicativo: a IA local nunca e chamada."""
    async def ia_local_proibida(_mensagem):
        raise AssertionError("o aplicativo nao pode chamar o Gemini direto")

    async def servidor_falso(mensagem):
        return 200, {"resposta": {"status": "sucesso", "dados": f"eco: {mensagem}"}}

    monkeypatch.setattr(main, "gerar_resposta_chat", ia_local_proibida)
    monkeypatch.setattr(main, "repassar_pergunta", servidor_falso)

    resposta = cliente_aplicativo.post("/chat", json={"mensagem": "como corrijo?"})

    assert resposta.status_code == 200
    assert resposta.json()["resposta"]["dados"] == "eco: como corrijo?"


def test_health_do_aplicativo(cliente_aplicativo):
    corpo = cliente_aplicativo.get("/health").json()

    assert corpo["ambiente"] == "aplicativo"
    assert corpo["pode_analisar"] is True
    assert corpo["componentes"]["ia"]["detalhe"] == "pelo servidor do AcessiLab"


# ---------------------------------------------------------------------------
# A IA pelo servidor
# ---------------------------------------------------------------------------

@pytest.fixture
def com_servidor(monkeypatch):
    monkeypatch.setattr(
        ia_remota,
        "settings",
        dataclasses.replace(
            ia_remota.settings, url_servidor_acessilab="http://servidor-de-teste:8081/"
        ),
    )


def rodar(corotina):
    import asyncio

    return asyncio.run(corotina)


def test_repassa_a_resposta_do_servidor_como_veio(com_servidor):
    chamadas = []

    def postar(url, corpo, tempo):
        chamadas.append((url, corpo))
        return 200, {"resposta": {"status": "sucesso", "dados": "use alt"}}

    codigo, corpo = rodar(ia_remota.repassar_pergunta("e o alt?", postar=postar))

    assert codigo == 200
    assert corpo["resposta"]["dados"] == "use alt"
    # A barra final da configuracao nao vira "//chat".
    assert chamadas == [("http://servidor-de-teste:8081/chat", {"mensagem": "e o alt?"})]


def test_limite_do_servidor_chega_a_tela_com_a_mensagem_dele(com_servidor):
    def postar(*_args):
        return 429, {"mensagem": "Voce fez perguntas ao assistente demais."}

    codigo, corpo = rodar(ia_remota.repassar_pergunta("oi", postar=postar))

    assert codigo == 429
    assert corpo["mensagem"].startswith("Voce fez")


@pytest.mark.parametrize("erro", [OSError("sem rede"), TimeoutError(), ValueError("nao e json")])
def test_sem_servidor_a_resposta_e_amigavel(com_servidor, erro):
    def postar(*_args):
        raise erro

    codigo, corpo = rodar(ia_remota.repassar_pergunta("oi", postar=postar))

    assert codigo == 200
    assert corpo["resposta"]["status"] == "erro"
    assert "analise continua" in corpo["resposta"]["mensagem"]


def test_sem_endereco_configurado_nao_tenta_a_rede(monkeypatch):
    monkeypatch.setattr(
        ia_remota,
        "settings",
        dataclasses.replace(ia_remota.settings, url_servidor_acessilab=""),
    )

    def postar(*_args):
        raise AssertionError("nao deveria tentar a rede")

    codigo, corpo = rodar(ia_remota.repassar_pergunta("oi", postar=postar))

    assert codigo == 200
    assert corpo["resposta"]["status"] == "erro"


# ---------------------------------------------------------------------------
# A tela e a API no mesmo endereco
# ---------------------------------------------------------------------------

def test_aplicativo_entrega_a_tela_e_a_api_no_mesmo_endereco(tmp_path):
    """
    Roda num processo separado porque a montagem da tela acontece no import do
    main.py, lendo as variaveis de ambiente -- do mesmo jeito que o lancador
    do aplicativo faz.
    """
    site = tmp_path / "site"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("<title>AcessiLab</title>", encoding="utf-8")
    (site / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (site / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")

    programa = textwrap.dedent(
        """
        import json
        from fastapi.testclient import TestClient
        import main

        c = TestClient(main.app, base_url="http://127.0.0.1")
        estranho = TestClient(main.app, base_url="http://site-malicioso.com")
        print(json.dumps({
            "tela": c.get("/").text,
            "favicon": c.get("/favicon.svg").status_code,
            "script": c.get("/assets/app.js").status_code,
            "health": c.get("/health").json()["ambiente"],
            "host_estranho": estranho.get("/health").status_code,
        }))
        """
    )

    ambiente = {
        **os.environ,
        "MODO_APLICATIVO": "1",
        "EXECUTAR_SEM_FILA": "1",
        "PASTA_SITE": str(site),
        "PASTA_CAPTURAS": str(tmp_path / "capturas"),
        "MONGO_URI": "",
        "GEMINI_API_KEY": "",
    }

    saida = subprocess.run(
        [sys.executable, "-c", programa],
        cwd=Path(main.__file__).resolve().parent,
        env=ambiente,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert saida.returncode == 0, saida.stderr
    resultado = json.loads(saida.stdout.strip().splitlines()[-1])

    assert "<title>AcessiLab</title>" in resultado["tela"]
    assert resultado["favicon"] == 200
    assert resultado["script"] == 200
    assert resultado["health"] == "aplicativo"
    # Um site que aponta o proprio dominio para 127.0.0.1 nao conversa com o
    # aplicativo.
    assert resultado["host_estranho"] == 400
