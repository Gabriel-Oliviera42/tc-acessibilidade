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
# Fragilidade conhecida — registrada de proposito
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "mensagem_enganosa, classificador, nome",
    [
        ("Falha ao processar 429 bytes de resposta", erro_de_limite, "erro_de_limite"),
        ("Timeout apos 503 ms", erro_indisponivel, "erro_indisponivel"),
        ("O documento tem 404 paragrafos", erro_modelo_invalido, "erro_modelo_invalido"),
    ],
)
def test_classificacao_por_substring_gera_falso_positivo(
    mensagem_enganosa, classificador, nome
):
    """
    Este teste registra um DEFEITO conhecido, para que ele nao seja esquecido.

    Os tres classificadores procuram "429", "503" e "404" como texto solto em
    qualquer lugar da mensagem de erro. Entao qualquer numero que por acaso
    contenha essa sequencia e lido como codigo HTTP.

    Consequencia real: um erro de rede cujo texto contenha "429" faria o
    tenacity ficar tentando de novo com espera exponencial, achando que e
    limite de cota, quando na verdade nao adianta esperar.

    Correcao planejada para a Etapa 5: ler o codigo de status estruturado da
    excecao do SDK em vez de procurar substring. Quando isso for feito, este
    teste deve ser invertido.
    """
    assert classificador(Exception(mensagem_enganosa)) is True, (
        f"{nome} parece ter sido corrigido para nao usar substring. "
        "Otimo: agora inverta este teste para exigir False."
    )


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
