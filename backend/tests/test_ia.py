"""
Testes de services/ai_service.py.

Nenhum teste aqui chama a API do Gemini nem gasta cota: a fixture
`ambiente_limpo` do conftest apaga GEMINI_API_KEY antes de cada teste.

O foco e a classificacao de erro, que e o que decide se o sistema tenta o
proximo modelo da lista ou desiste. Se essa classificacao errar, o fallback
entre modelos (o diferencial que o dono do projeto quer preservar) para de
funcionar sem ninguem perceber.
"""

import asyncio

import pytest

from services.ai_service import (
    codigo_do_erro,
    erro_de_limite,
    erro_indisponivel,
    erro_modelo_invalido,
    gerar_resposta_chat,
)


# ---------------------------------------------------------------------------
# 429 — cota estourada
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mensagem_de_erro",
    [
        "429 Too Many Requests",
        "RESOURCE_EXHAUSTED",
        "resource_exhausted: quota exceeded",
        "You exceeded your current quota",
        "QUOTA excedida",
    ],
)
def test_reconhece_erro_de_cota(mensagem_de_erro):
    assert erro_de_limite(Exception(mensagem_de_erro)) is True


# ---------------------------------------------------------------------------
# 503 — modelo sobrecarregado
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mensagem_de_erro",
    [
        "503 Service Unavailable",
        "The model is overloaded. UNAVAILABLE",
        "unavailable",
    ],
)
def test_reconhece_modelo_indisponivel(mensagem_de_erro):
    assert erro_indisponivel(Exception(mensagem_de_erro)) is True


# ---------------------------------------------------------------------------
# 404 — modelo que nao existe mais
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mensagem_de_erro",
    [
        "404 models/gemini-1.0-pro is not found",
        "NOT_FOUND",
        "not_found for API version v1beta",
    ],
)
def test_reconhece_modelo_removido(mensagem_de_erro):
    """
    Este e o caso que justifica a Etapa 5.1 do PLANO_MELHORIAS.md: quando o
    Google aposenta um modelo, ele passa a responder 404 e o sistema precisa
    pular para o proximo da lista.
    """
    assert erro_modelo_invalido(Exception(mensagem_de_erro)) is True


# ---------------------------------------------------------------------------
# Erros que NAO devem ser confundidos
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mensagem_de_erro",
    [
        "Connection reset by peer",
        "SSL handshake failed",
        "Invalid API key",
        "PERMISSION_DENIED",
    ],
)
def test_erro_comum_nao_e_classificado_como_cota_nem_indisponibilidade(mensagem_de_erro):
    erro = Exception(mensagem_de_erro)

    assert erro_de_limite(erro) is False
    assert erro_indisponivel(erro) is False
    assert erro_modelo_invalido(erro) is False


# ---------------------------------------------------------------------------
# O defeito de classificacao por substring, agora corrigido (Etapa 5)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mensagem_enganosa, classificador, nome",
    [
        ("Falha ao processar 429 bytes de resposta", erro_de_limite, "erro_de_limite"),
        ("Timeout apos 503 ms", erro_indisponivel, "erro_indisponivel"),
        ("O documento tem 404 paragrafos", erro_modelo_invalido, "erro_modelo_invalido"),
        ("Recebidos 404 registros do banco", erro_modelo_invalido, "erro_modelo_invalido"),
    ],
)
def test_numero_solto_no_meio_do_texto_nao_e_mais_confundido(
    mensagem_enganosa, classificador, nome
):
    """
    Ate a Etapa 0 este teste existia invertido, registrando o defeito: os
    classificadores procuravam "429", "503" e "404" como texto solto em
    qualquer lugar da mensagem, entao qualquer numero que por acaso contivesse
    essa sequencia era lido como codigo HTTP.

    Consequencia real: um erro de rede cujo texto contivesse "429" fazia o
    tenacity esperar e tentar de novo, achando que era limite de cota -- quando
    esperar nao adiantava nada.
    """
    assert classificador(Exception(mensagem_enganosa)) is False, (
        f"{nome} voltou a confundir numero solto com codigo HTTP."
    )


def test_codigo_estruturado_da_excecao_tem_prioridade():
    """
    O SDK do Gemini anexa `code` e `status` a excecao. Ler dai e mais confiavel
    do que interpretar texto, e e o caminho principal agora.
    """
    class ErroDoSDK(Exception):
        def __init__(self, code, status):
            super().__init__("mensagem sem numero nenhum")
            self.code = code
            self.status = status

    assert erro_de_limite(ErroDoSDK(429, "RESOURCE_EXHAUSTED")) is True
    assert erro_indisponivel(ErroDoSDK(503, "UNAVAILABLE")) is True
    assert erro_modelo_invalido(ErroDoSDK(404, "NOT_FOUND")) is True


def test_codigo_estruturado_vence_o_texto_da_mensagem():
    """
    Se a mensagem disser uma coisa e o codigo outra, o codigo manda.
    """
    class ErroDoSDK(Exception):
        def __init__(self):
            super().__init__("processando 429 itens")
            self.code = 503
            self.status = "UNAVAILABLE"

    erro = ErroDoSDK()

    assert erro_indisponivel(erro) is True
    assert erro_de_limite(erro) is False


def test_codigo_no_inicio_da_mensagem_continua_valendo():
    """
    Quando nao ha atributo estruturado, o codigo no INICIO da mensagem e
    confiavel: e assim que o SDK formata o texto.
    """
    assert codigo_do_erro(Exception("429 RESOURCE_EXHAUSTED. detalhes")) == 429
    assert codigo_do_erro(Exception("503 UNAVAILABLE. sobrecarregado")) == 503
    assert codigo_do_erro(Exception("  404 NOT_FOUND. modelo removido")) == 404


def test_erro_sem_codigo_nenhum_devolve_none():
    assert codigo_do_erro(Exception("Connection reset by peer")) is None
    assert codigo_do_erro(Exception("SSL handshake failed")) is None


# ---------------------------------------------------------------------------
# Comportamento sem chave de API
# ---------------------------------------------------------------------------

def test_sem_chave_de_api_o_chat_responde_erro_amigavel():
    """
    Regra do AGENTS.md: "IA indisponivel ou sem chave configurada" e um dos
    casos ruins de uso que o sistema precisa aguentar sem quebrar.
    """
    resposta = asyncio.run(gerar_resposta_chat("como corrijo um alt de imagem?"))

    assert resposta["status"] == "erro"
    assert isinstance(resposta["mensagem"], str)
    assert resposta["mensagem"].strip() != ""


def test_resposta_do_chat_sempre_tem_a_chave_status():
    """
    O App.jsx faz `respostaDaIA.status === 'sucesso' ? ... : ...`.
    Se `status` sumir, a interface mostra "undefined" para o usuario.
    """
    resposta = asyncio.run(gerar_resposta_chat("teste"))

    assert "status" in resposta
    assert resposta["status"] in ("sucesso", "erro")


# ---------------------------------------------------------------------------
# Rede de seguranca: descoberta de modelos (Etapa 5.1)
# ---------------------------------------------------------------------------

def test_filtro_de_modelos_descarta_o_que_nao_serve_para_conversar():
    """
    A API devolve modelos de embedding, de imagem, de audio e experimentais.
    Mandar uma pergunta de texto para um modelo de embedding so gera mais erro.
    """
    from services.ai_service import _serve_para_conversar

    assert _serve_para_conversar("gemini-2.5-flash") is True
    assert _serve_para_conversar("gemini-2.0-flash") is True
    assert _serve_para_conversar("gemini-2.5-pro") is True

    assert _serve_para_conversar("text-embedding-004") is False
    assert _serve_para_conversar("gemini-embedding-001") is False
    assert _serve_para_conversar("gemini-2.0-flash-live-001") is False
    assert _serve_para_conversar("imagen-3.0") is False
    assert _serve_para_conversar("aqa") is False


def test_descoberta_sem_chave_devolve_lista_vazia_sem_estourar():
    """
    Este e o ultimo recurso de um caminho que ja falhou. Ele nao pode
    transformar uma falha da IA numa excecao nao tratada.
    """
    from services.ai_service import descobrir_modelos_disponiveis

    assert asyncio.run(descobrir_modelos_disponiveis()) == []


def test_o_fallback_dinamico_so_entra_depois_dos_configurados(monkeypatch):
    """
    O ponto da Etapa 5.1: a lista do .env continua sendo o caminho rapido. A
    descoberta e um socorro, nao a rotina -- ela custa uma chamada extra.

    Aqui todos os modelos configurados falham com 404 (aposentados pelo
    Google), e a descoberta oferece um modelo novo que funciona.
    """
    import services.ai_service as ia

    class RespostaFalsa:
        text = "resposta do modelo descoberto"

    tentados = []

    async def chamada_falsa(modelo, prompt):
        tentados.append(modelo)
        if modelo in ia.MODELOS_PERMITIDOS:
            erro = Exception("404 NOT_FOUND. modelo aposentado")
            raise erro
        return RespostaFalsa()

    async def descoberta_falsa():
        return ["gemini-3.0-flash"]

    monkeypatch.setattr(ia, "API_KEY", "chave-de-teste")
    monkeypatch.setattr(ia, "chamar_api_gemini_async", chamada_falsa)
    monkeypatch.setattr(ia, "descobrir_modelos_disponiveis", descoberta_falsa)
    monkeypatch.setattr(ia, "obter_colecao_cache_ia", lambda: None)

    resposta = asyncio.run(ia.gerar_resposta_chat("como corrijo um alt?"))

    assert resposta["status"] == "sucesso"
    assert resposta["modelo_utilizado"] == "gemini-3.0-flash"
    assert resposta["dados"] == "resposta do modelo descoberto"

    # Todos os configurados foram tentados ANTES do descoberto.
    assert tentados[: len(ia.MODELOS_PERMITIDOS)] == list(ia.MODELOS_PERMITIDOS)
    assert tentados[-1] == "gemini-3.0-flash"


def test_resposta_vazia_do_modelo_nao_vira_balao_em_branco(monkeypatch):
    """
    O Gemini pode responder com texto vazio sem que isso seja erro: o filtro de
    seguranca cortou, a resposta bateu no limite de tamanho, ou o modelo
    simplesmente nao produziu nada.

    Antes isso seguia direto para a tela -- um balao em branco, sem explicacao
    nenhuma -- e, pior, era gravado no cache: a mesma pergunta continuaria
    respondendo vazio pelas horas seguintes.
    """
    import services.ai_service as ia

    class RespostaVazia:
        text = "   "
        prompt_feedback = None

    gravado = []

    class CacheFalso:
        def find_one(self, _filtro):
            return None

        def insert_one(self, documento):
            gravado.append(documento)

    async def devolve_vazio(_modelo, _prompt):
        return RespostaVazia()

    monkeypatch.setattr(ia, "API_KEY", "chave-de-teste")
    monkeypatch.setattr(ia, "chamar_api_gemini_async", devolve_vazio)
    monkeypatch.setattr(ia, "obter_colecao_cache_ia", CacheFalso)

    resposta = asyncio.run(ia.gerar_resposta_chat("pergunta qualquer"))

    assert resposta["status"] == "erro"
    assert resposta["mensagem"].strip() != ""
    assert gravado == [], "resposta vazia nao pode ir para o cache"

    # E a mensagem continua sendo para gente, nao para programador.
    for jargao in ["none", "null", "traceback", "gemini", "token"]:
        assert jargao not in resposta["mensagem"].lower(), (
            f"a mensagem vaza o jargao '{jargao}'"
        )


def test_quando_nem_a_descoberta_salva_a_resposta_e_amigavel(monkeypatch):
    import services.ai_service as ia

    async def sempre_falha(modelo, prompt):
        raise Exception("503 UNAVAILABLE. sobrecarregado")

    async def descoberta_vazia():
        return []

    monkeypatch.setattr(ia, "API_KEY", "chave-de-teste")
    monkeypatch.setattr(ia, "chamar_api_gemini_async", sempre_falha)
    monkeypatch.setattr(ia, "descobrir_modelos_disponiveis", descoberta_vazia)
    monkeypatch.setattr(ia, "obter_colecao_cache_ia", lambda: None)

    resposta = asyncio.run(ia.gerar_resposta_chat("oi"))

    assert resposta["status"] == "erro"

    mensagem = resposta["mensagem"].lower()
    for jargao in ["503", "unavailable", "traceback", "gemini-", "modelo"]:
        assert jargao not in mensagem, f"a mensagem de erro vaza '{jargao}'"


def test_o_prompt_e_igual_no_windows_e_no_linux():
    """
    Se o separador dependesse do sistema operacional, a mesma pergunta geraria
    prompts diferentes -- e entradas de cache diferentes -- conforme onde o
    sistema estivesse rodando.
    """
    from services.ai_service import SEPARADOR_DO_PROMPT

    assert "\r" not in SEPARADOR_DO_PROMPT
    assert SEPARADOR_DO_PROMPT.startswith("\n\n")
