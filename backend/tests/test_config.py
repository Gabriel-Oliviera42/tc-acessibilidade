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


# ---------------------------------------------------------------------------
# O .env.example nao pode ficar para tras
# ---------------------------------------------------------------------------

def _variaveis_lidas_pelo_codigo():
    """Extrai do core/config.py os nomes de todas as variaveis de ambiente."""
    import io
    import re
    from pathlib import Path

    fonte = io.open(
        Path(__file__).resolve().parent.parent / "core" / "config.py",
        encoding="utf-8",
    ).read()

    return set(re.findall(r'_get_env(?:_int|_bool|_list)?\(\s*"([A-Z0-9_]+)"', fonte))


def _variaveis_documentadas():
    """Extrai do .env.example os nomes das variaveis com exemplo."""
    import io
    import re
    from pathlib import Path

    texto = io.open(
        Path(__file__).resolve().parent.parent / ".env.example",
        encoding="utf-8",
    ).read()

    return set(re.findall(r"^([A-Z0-9_]+)\s*=", texto, flags=re.MULTILINE))


def test_toda_variavel_lida_pelo_codigo_esta_no_env_example():
    """
    Este projeto ja passou por isso: o `.env.example` nao existia, e so o
    core/config.py sabia quais ajustes o sistema tinha. Se o `.env` do servidor
    se perdesse, ninguem saberia reconstruir.

    Agora que o arquivo existe, o risco vira outro: ele envelhecer em silencio.
    Este teste falha assim que alguem adicionar um ajuste sem documentar.
    """
    faltando = _variaveis_lidas_pelo_codigo() - _variaveis_documentadas()

    assert not faltando, (
        "Estas variaveis sao lidas pelo core/config.py mas nao aparecem no "
        f"backend/.env.example: {sorted(faltando)}. "
        "Documente cada uma, dizendo o que acontece quando fica vazia."
    )


def test_env_example_nao_documenta_variavel_que_nao_existe_mais():
    """
    O outro lado do mesmo problema: ajuste removido do codigo e esquecido no
    arquivo de exemplo, fazendo alguem configurar algo que nao tem mais efeito.
    """
    sobrando = _variaveis_documentadas() - _variaveis_lidas_pelo_codigo()

    assert not sobrando, (
        f"Estas variaveis estao no backend/.env.example mas ninguem le mais: "
        f"{sorted(sobrando)}. Remova, ou o proximo a configurar vai perder tempo."
    )


def test_env_example_nao_contem_segredo_de_verdade():
    """
    O `.env.example` VAI para o Git. O `.env` de verdade nao. Confundir os dois
    e o jeito mais comum de vazar uma chave num repositorio publico.
    """
    import io
    from pathlib import Path

    texto = io.open(
        Path(__file__).resolve().parent.parent / ".env.example",
        encoding="utf-8",
    ).read()

    # Chave do Google AI Studio comeca com "AIza"; string do Atlas tem senha.
    assert "AIza" not in texto, "Parece haver uma chave real do Gemini no .env.example."
    assert "mongodb+srv://" not in texto or "@cluster.xxxxx" in texto, (
        "Parece haver uma string de conexao real do MongoDB no .env.example."
    )

    for linha in texto.splitlines():
        if linha.startswith("GEMINI_API_KEY=") or linha.startswith("MONGO_URI="):
            valor = linha.split("=", 1)[1].strip()
            assert valor == "", (
                f"'{linha.split('=')[0]}' precisa ficar vazio no arquivo de exemplo."
            )
