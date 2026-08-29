"""
Testes da validacao de URL feita em services/analyzer_service.py.

Por que estes testes existem AGORA, antes da Etapa 1:

A Etapa 1.1 do PLANO_MELHORIAS.md vai adicionar protecao contra SSRF exatamente
neste ponto do codigo. Estes testes registram o que a validacao ja recusa hoje,
para garantir que a nova protecao seja um ACRESCIMO e nao uma troca que deixe
passar algo que antes era barrado.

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
        "file:///etc/passwd",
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
# Buraco conhecido, a ser fechado na Etapa 1.1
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
def test_hoje_enderecos_internos_PASSAM_na_validacao(url, bloquear_navegador):
    """
    Este teste documenta um PROBLEMA, nao uma qualidade.

    Hoje a validacao aprova enderecos internos: ela so olha o esquema e a
    existencia de dominio. Na pratica isso e o SSRF descrito na Etapa 1.1 do
    PLANO_MELHORIAS.md, e permite usar o AcessiLab como sonda da rede interna
    da faculdade.

    Como a prova funciona: o Playwright foi trocado por uma sentinela que
    sempre estoura. Se o resultado for "erro_interno_motor", quer dizer que a
    execucao passou pela validacao e chegou a tentar abrir o navegador — ou
    seja, a URL interna foi aceita.

    QUANDO A ETAPA 1.1 FOR IMPLEMENTADA, ESTE TESTE DEVE FALHAR.
    A acao correta nao e apagar a assercao, e sim trocar este teste por um que
    exija codigo_erro == "url_bloqueada" para cada uma destas URLs.
    """
    resultado = analisar(url)

    assert resultado["codigo_erro"] == "erro_interno_motor", (
        "A Etapa 1.1 (protecao contra SSRF) parece ter sido implementada, porque "
        f"a URL interna {url} nao chegou mais ate o navegador. "
        "Atualize este teste: ele existia para documentar o problema, nao a solucao."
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


def test_detalhe_tecnico_e_opcional():
    erro = montar_erro_analise("codigo", "Mensagem.")

    assert erro["detalhe_tecnico"] == ""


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
