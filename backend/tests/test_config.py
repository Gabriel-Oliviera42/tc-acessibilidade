"""
Testes de backend/core/config.py.

Duas coisas sao verificadas aqui:

1. As funcoes auxiliares de leitura de ambiente (_get_env, _get_env_int,
   _get_env_list) se comportam do jeito esperado, inclusive nos casos ruins.

2. Os valores PADRAO da analise nao mudaram por acidente. Esses valores estao
   congelados porque os documentos academicos em academico/ publicam numeros
   medidos com eles. Ver o aviso no topo do PLANO_MELHORIAS.md.
"""

import pytest

from conftest import recarregar_config


# ---------------------------------------------------------------------------
# _get_env
# ---------------------------------------------------------------------------

def test_get_env_devolve_o_padrao_quando_a_variavel_nao_existe():
    config = recarregar_config()

    assert config._get_env("VARIAVEL_QUE_NAO_EXISTE_MESMO", "padrao") == "padrao"


def test_get_env_devolve_string_vazia_quando_nao_ha_padrao():
    config = recarregar_config()

    assert config._get_env("VARIAVEL_QUE_NAO_EXISTE_MESMO") == ""


def test_get_env_remove_espacos_em_volta(monkeypatch):
    """
    Importa de verdade: chave de API copiada e colada costuma vir com espaco
    ou quebra de linha no fim, e isso quebraria a autenticacao silenciosamente.
    """
    config = recarregar_config()
    monkeypatch.setenv("TESTE_ESPACOS", "  valor-com-espaco  ")

    assert config._get_env("TESTE_ESPACOS") == "valor-com-espaco"


# ---------------------------------------------------------------------------
# _get_env_int
# ---------------------------------------------------------------------------

def test_get_env_int_converte_numero_valido(monkeypatch):
    config = recarregar_config()
    monkeypatch.setenv("TESTE_INT", "30000")

    assert config._get_env_int("TESTE_INT", 45000) == 30000


@pytest.mark.parametrize(
    "valor_bruto",
    ["", "   ", "abc", "45s", "45000ms", "quarenta e cinco"],
)
def test_get_env_int_cai_no_padrao_quando_o_valor_e_invalido(monkeypatch, valor_bruto):
    """
    Comportamento importante para producao: um .env digitado errado no servidor
    NAO pode derrubar o backend na inicializacao. Ele volta para o padrao.
    """
    config = recarregar_config()
    monkeypatch.setenv("TESTE_INT", valor_bruto)

    assert config._get_env_int("TESTE_INT", 45000) == 45000


def test_get_env_int_aceita_negativo(monkeypatch):
    """
    Registrando o comportamento atual: um numero negativo passa. Hoje ninguem
    valida faixa. Se algum dia isso virar problema (timeout negativo), este
    teste mostra que a mudanca foi consciente.
    """
    config = recarregar_config()
    monkeypatch.setenv("TESTE_INT", "-1")

    assert config._get_env_int("TESTE_INT", 45000) == -1


# ---------------------------------------------------------------------------
# _get_env_list
# ---------------------------------------------------------------------------

def test_get_env_list_separa_por_virgula(monkeypatch):
    config = recarregar_config()
    monkeypatch.setenv("TESTE_LISTA", "a,b,c")

    assert config._get_env_list("TESTE_LISTA", "") == ["a", "b", "c"]


def test_get_env_list_remove_espacos_e_itens_vazios(monkeypatch):
    """
    Cobre o .env escrito de forma humana:
    GEMINI_MODELOS = modelo-a, modelo-b,, modelo-c,
    """
    config = recarregar_config()
    monkeypatch.setenv("TESTE_LISTA", " a , b ,, c , ")

    assert config._get_env_list("TESTE_LISTA", "") == ["a", "b", "c"]


def test_get_env_list_devolve_lista_vazia_quando_tudo_esta_vazio(monkeypatch):
    config = recarregar_config()
    monkeypatch.setenv("TESTE_LISTA", " , , ")

    assert config._get_env_list("TESTE_LISTA", "padrao") == []


def test_get_env_list_usa_o_padrao_quando_a_variavel_nao_existe():
    config = recarregar_config()

    assert config._get_env_list("NAO_EXISTE_LISTA", "x,y") == ["x", "y"]


# ---------------------------------------------------------------------------
# Valores congelados por causa dos documentos academicos
# ---------------------------------------------------------------------------

def test_timeout_padrao_da_analise_continua_em_45_segundos():
    """
    CONGELADO. Os documentos em academico/ registram o timeout real de 45s
    observado no uol.com.br como resultado experimental.

    Se este teste falhar, a mudanca foi intencional? Entao os documentos
    academicos precisam ser re-medidos. Ver PLANO_MELHORIAS.md.
    """
    config = recarregar_config()

    assert config.settings.analysis_timeout_ms == 45000


def test_recursos_bloqueados_padrao_nao_mudaram():
    """
    CONGELADO pelo mesmo motivo acima: mudar o que e bloqueado muda o que o
    AxeCore enxerga na pagina, e portanto muda as contagens publicadas.
    """
    config = recarregar_config()

    assert config.settings.blocked_resource_types == [
        "image",
        "media",
        "font",
        "websocket",
    ]


def test_a_lista_de_modelos_gemini_tem_pelo_menos_dois_itens():
    """
    O fallback entre modelos so faz sentido com mais de um modelo configurado.
    """
    config = recarregar_config()

    assert len(config.settings.gemini_modelos) >= 2


def test_aplicacao_sobe_sem_nenhuma_variavel_de_ambiente():
    """
    O caso mais importante deste arquivo.

    Com o ambiente completamente vazio (servidor novo, .env perdido), o modulo
    de configuracao precisa importar sem estourar excecao. O sistema pode
    funcionar de forma reduzida, mas nao pode se recusar a ligar.
    """
    config = recarregar_config()

    assert config.settings.mongo_uri == ""
    assert config.settings.gemini_api_key == ""
    assert config.settings.environment == "development"
    assert config.settings.redis_url == "redis://redis:6379/0"
