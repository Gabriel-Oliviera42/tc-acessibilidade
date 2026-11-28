"""
Configuracao comum dos testes do backend.

Objetivo desta suite: ser uma REDE DE SEGURANCA.

Ela nao tenta provar que o sistema esta bonito por dentro. Ela registra o
comportamento que o sistema tem HOJE e que a interface ja depende, para que as
proximas etapas do PLANO_MELHORIAS.md possam mexer no codigo sem quebrar
silenciosamente algo que funcionava.

Nenhum teste aqui precisa de Docker, de internet, de Redis ou do MongoDB.
"""

import os
import sys
from pathlib import Path

import pytest


# Permite "import core.config", "import services.ai_service" etc. rodando o
# pytest de qualquer lugar, e nao so de dentro de backend/.
RAIZ_BACKEND = Path(__file__).resolve().parent.parent
if str(RAIZ_BACKEND) not in sys.path:
    sys.path.insert(0, str(RAIZ_BACKEND))


# Variaveis que, se estiverem definidas na maquina de quem roda os testes,
# mudariam o resultado e dariam falso positivo/negativo.
VARIAVEIS_DO_PROJETO = [
    "ENVIRONMENT",
    "REDIS_URL",
    "MONGO_URI",
    "MONGO_DB_NAME",
    "MONGO_TIMEOUT_MS",
    "AI_PROVIDER",
    "GEMINI_API_KEY",
    "GEMINI_MODELOS",
    "ANALYSIS_TIMEOUT_MS",
    "BLOCKED_RESOURCE_TYPES",
    "CORS_ORIGINS",
    "MODO_APLICATIVO",
    "URL_SERVIDOR_ACESSILAB",
    "PASTA_SITE",
    "PASTA_CAPTURAS",
]


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch):
    """
    Roda antes de CADA teste.

    Apaga as variaveis de ambiente do projeto para que os testes vejam sempre
    os mesmos valores, independentemente do .env ou do terminal de quem executa.

    Em especial: garante que MONGO_URI e GEMINI_API_KEY fiquem vazias, para que
    nenhum teste toque no banco real nem gaste cota da API do Gemini por acidente.
    """
    for nome in VARIAVEIS_DO_PROJETO:
        monkeypatch.delenv(nome, raising=False)

    yield


def recarregar_config():
    """
    Reimporta core.config para que ele releia as variaveis de ambiente.

    Necessario porque `settings` e montado uma unica vez, no momento do import
    do modulo. Sem recarregar, alterar o ambiente dentro de um teste nao teria
    efeito nenhum.
    """
    import importlib

    import core.config

    return importlib.reload(core.config)
