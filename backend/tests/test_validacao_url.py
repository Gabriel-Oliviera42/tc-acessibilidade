"""
Testes da validacao de URL feita em services/analyzer_service.py.

Estes testes nasceram na Etapa 0, antes da protecao existir, registrando o que
a validacao ja recusava. Isso garantiu que a Etapa 1.1 fosse um ACRESCIMO e nao
uma troca que deixasse passar algo antes barrado -- e de fato nenhuma das
recusas antigas se perdeu.

A regra de SSRF em si vive em core/url_guard.py e e testada em detalhe no
test_url_guard.py, sem rede. Aqui o foco e a integracao: a validacao esta
mesmo ligada no caminho real da analise?

Detalhe importante: `executar_analise_completa` valida a URL ANTES de abrir o
navegador. Por isso estes testes rodam de verdade contra o codigo de producao
sem precisar de Playwright, de Chromium ou de rede.
"""

import asyncio

import pytest

from services.analyzer_service import executar_analise_completa, montar_erro_analise


def analisar(url: str) -> dict:
    """Roda a corrotina de analise e devolve o dicionario de resultado."""
    return asyncio.run(executar_analise_completa(url))


# ---------------------------------------------------------------------------
# URLs recusadas por falta de protocolo http/https
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        "exemplo.com",
        "www.exemplo.com",
        "ftp://arquivos.exemplo.com",
        "javascript:alert(1)",
        "data:text/html,<h1>oi</h1>",
        "",
        "   ",
    ],
)
def test_recusa_url_sem_protocolo_http_ou_https(url):
    """
    Nenhum destes deve chegar perto de abrir o navegador.

    `file://` e `javascript:` estao na lista de proposito: sao os dois esquemas
    que mais aparecem em tentativa de leitura de arquivo local e de injecao.
    """
    resultado = analisar(url)

    assert resultado["status"] == "erro"
    assert resultado["codigo_erro"] == "url_sem_protocolo"


def test_recusa_arquivo_local_antes_de_abrir_o_navegador():
    """
    `file://` saiu da lista acima na Etapa 8 so porque ganhou codigo proprio
    (a mensagem aponta o aplicativo). Continua sem chegar perto do navegador.
    """
    resultado = analisar("file:///etc/passwd")

    assert resultado["status"] == "erro"
    assert resultado["codigo_erro"] == "arquivo_local"


# ---------------------------------------------------------------------------
# URLs com protocolo certo mas incompletas
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        "https://",
        "http://",
    ],
)
def test_recusa_url_sem_dominio(url):
    resultado = analisar(url)

    assert resultado["status"] == "erro"
    assert resultado["codigo_erro"] == "url_incompleta"


# ---------------------------------------------------------------------------
# Protecao contra SSRF ligada no caminho real (Etapa 1.1)
# ---------------------------------------------------------------------------

class _NavegadorProibido(Exception):
    """Sentinela: sinaliza que a execucao chegou ate a abertura do navegador."""


@pytest.fixture
def bloquear_navegador(monkeypatch):
    """
    Substitui o Playwright por uma sentinela.

    Assim conseguimos verificar SE a validacao deixou a URL passar, sem nunca
    abrir um Chromium de verdade e sem mandar um unico pacote para a rede.
    Isso importa: sem esta trava, um teste com 169.254.169.254 ficaria 45
    segundos pendurado esperando o timeout.
    """
    import services.analyzer_service as analyzer

    def _proibido(*args, **kwargs):
        raise _NavegadorProibido("a validacao deixou a URL passar")

    monkeypatch.setattr(analyzer, "async_playwright", _proibido)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/",
        "http://127.0.0.1/",
        "http://redis:6379/",
        "http://10.0.0.1/",
        "http://192.168.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
    ],
)
def test_enderecos_internos_sao_recusados_antes_do_navegador(url, bloquear_navegador):
    """
    A protecao contra SSRF da Etapa 1.1, verificada de ponta a ponta.

    Ate a Etapa 0 este teste existia invertido, documentando o defeito: estas
    mesmas URLs passavam pela validacao e chegavam a abrir o navegador. Agora
    ele verifica a correcao.

    Como a prova funciona: o Playwright foi trocado por uma sentinela que
    sempre estoura, e o erro dela seria "erro_interno_motor". Como nenhuma
    destas URLs produz esse codigo, nenhuma chegou perto do navegador: foram
    barradas antes, que e o ponto.

    Sobre "redis": o codigo varia com o ambiente, e os dois estao corretos.
    Dentro do Docker o nome resolve para um IP privado e vira "url_bloqueada";
    numa maquina comum ele nao resolve e vira "dominio_nao_encontrado". Os dois
    recusam a analise, que e o que importa.
    """
    resultado = analisar(url)

    assert resultado["status"] == "erro"
    assert resultado["codigo_erro"] in ("url_bloqueada", "dominio_nao_encontrado"), (
        f"A URL interna {url} devolveu '{resultado['codigo_erro']}'. "
        "Se for 'erro_interno_motor', a protecao contra SSRF parou de funcionar: "
        "a execucao chegou ate o navegador."
    )


def test_a_sentinela_do_navegador_realmente_nao_afeta_urls_invalidas(bloquear_navegador):
    """
    Prova que a fixture acima nao mascara nada: uma URL invalida continua sendo
    barrada pela validacao, sem nem chegar na sentinela.
    """
    resultado = analisar("exemplo.com")

    assert resultado["codigo_erro"] == "url_sem_protocolo"


# ---------------------------------------------------------------------------
# Formato do erro: contrato com o frontend
# ---------------------------------------------------------------------------

def test_erro_de_analise_tem_o_formato_que_o_frontend_espera():
    """
    O App.jsx decide que houve falha testando:

        resultadoAnalise?.status === 'erro' || resultadoAnalise?.error

    e exibe `resultadoAnalise.mensagem || resultadoAnalise.error`.

    Ou seja: as tres chaves `status`, `mensagem` e `error` fazem parte do
    contrato entre backend e interface. Mexer nelas quebra a tela de erro.
    """
    erro = montar_erro_analise("codigo_de_teste", "Mensagem amigavel.", "detalhe tecnico")

    assert erro["status"] == "erro"
    assert erro["codigo_erro"] == "codigo_de_teste"
    assert erro["mensagem"] == "Mensagem amigavel."
    assert erro["error"] == "Mensagem amigavel.", (
        "`error` precisa espelhar `mensagem`: o frontend usa uma como fallback da outra."
    )


def test_detalhe_tecnico_nunca_vai_para_o_navegador():
    """
    O detalhe tecnico continua sendo recebido pela funcao -- e registrado no log
    do servidor -- mas nao pode aparecer na resposta HTTP.

    Motivo: texto cru de excecao costuma revelar caminho de arquivo, nome e
    versao de biblioteca. Isso e informacao de graca para quem quer atacar, e
    contraria a regra do AGENTS.md de que detalhe tecnico vai para o log.
    """
    erro = montar_erro_analise(
        "codigo",
        "Mensagem.",
        "Traceback: /app/services/analyzer_service.py linha 42",
    )

    assert "detalhe_tecnico" not in erro, (
        "O detalhe tecnico voltou a ser enviado ao navegador."
    )

    valores = " ".join(str(v) for v in erro.values())
    assert "Traceback" not in valores
    assert "/app/" not in valores


def test_mensagem_de_erro_nao_vaza_termo_tecnico_para_o_usuario():
    """
    Regra do AGENTS.md: mensagem para usuario deve ser simples e profissional;
    detalhe tecnico vai para o log.

    Verifica a mensagem generica de falha de analise, que e a que mais aparece.
    """
    from services.analyzer_service import MENSAGEM_ERRO_ANALISE

    texto = MENSAGEM_ERRO_ANALISE.lower()

    for termo_tecnico in ["traceback", "exception", "playwright", "chromium", "stack"]:
        assert termo_tecnico not in texto, (
            f"A mensagem mostrada ao usuario contem o termo tecnico '{termo_tecnico}'."
        )
