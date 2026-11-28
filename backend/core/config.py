import os
from dataclasses import dataclass
from typing import List


def _get_env(name: str, default: str = "") -> str:
    """
    Lê uma variável de ambiente como string.
    Mantém a leitura centralizada para facilitar manutenção futura.
    """
    return os.getenv(name, default).strip()


def _get_env_int(name: str, default: int) -> int:
    """
    Lê uma variável de ambiente como inteiro.
    Se o valor estiver ausente ou inválido, usa o padrão.
    """
    value = os.getenv(name)

    if value is None or value.strip() == "":
        return default

    try:
        return int(value)
    except ValueError:
        return default


def _get_env_bool(name: str, default: bool = False) -> bool:
    """
    Lê uma variável de ambiente como sim/não.

    Aceita as formas que uma pessoa escreveria num `.env` sem consultar
    documentação: 1, true, yes, sim, on. Qualquer outra coisa é falso.
    """
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in ("1", "true", "yes", "sim", "on")


def _get_env_list(name: str, default: str) -> List[str]:
    """
    Lê uma variável de ambiente separada por vírgula e transforma em lista.

    Exemplo:
    GEMINI_MODELOS=gemini-2.5-flash,gemini-2.0-flash
    """
    raw_value = os.getenv(name, default)

    return [
        item.strip()
        for item in raw_value.split(",")
        if item.strip()
    ]


@dataclass(frozen=True)
class Settings:
    """
    Configurações centrais do backend.

    Este arquivo deve ser a fonte principal de configurações do projeto.
    A ideia é evitar os.getenv espalhado por vários serviços.
    """

    # Ambiente
    environment: str

    # Redis / Celery
    redis_url: str

    # Modo sem fila, apenas para desenvolvimento local sem Docker.
    executar_sem_fila: bool

    # Aplicativo para Windows (Etapa 8). Ver o comentario em `settings`.
    modo_aplicativo: bool
    url_servidor_acessilab: str
    pasta_site: str
    pasta_capturas: str

    # Limites de tempo e reciclagem do worker (Etapa 2.1)
    task_soft_time_limit_s: int
    task_time_limit_s: int
    worker_max_tasks_per_child: int

    # MongoDB
    mongo_uri: str
    mongo_db_name: str
    mongo_timeout_ms: int

    # IA
    ai_provider: str
    gemini_api_key: str
    gemini_modelos: List[str]
    gemini_timeout_ms: int

    # Análise / Playwright
    analysis_timeout_ms: int
    blocked_resource_types: List[str]

    # CORS
    cors_origins: List[str]

    # Limite de uso por visitante (Etapa 1.2)
    rate_limit_analises: int
    rate_limit_analises_janela_s: int
    rate_limit_chat: int
    rate_limit_chat_janela_s: int

    # Limites de tamanho de entrada (Etapa 1.3)
    max_caracteres_url: int
    max_caracteres_mensagem_chat: int

    # Captura da pagina analisada (Etapa 7)
    captura_ativa: bool
    captura_altura_maxima_px: int
    captura_validade_horas: int


settings = Settings(
    environment=_get_env("ENVIRONMENT", "development"),

    redis_url=_get_env("REDIS_URL", "redis://redis:6379/0"),

    # NUNCA ligar em produção. Ver o comentário em celery_app.py.
    #
    # O aplicativo liga sozinho: no computador da pessoa não existe Redis, e
    # a análise roda dentro do próprio programa.
    executar_sem_fila=(
        _get_env_bool("EXECUTAR_SEM_FILA", False)
        or _get_env_bool("MODO_APLICATIVO", False)
    ),

    # Ligado SOMENTE pelo lancador do aplicativo (desktop/acessilab.py), que
    # roda no computador da propria pessoa. Libera localhost e arquivos locais,
    # tira o limite de uso e manda o chat para o servidor.
    #
    # NUNCA ligar no servidor: ele voltaria a abrir a rede da faculdade para
    # qualquer visitante. Ver PLANO_MELHORIAS.md, Etapa 8.
    modo_aplicativo=_get_env_bool("MODO_APLICATIVO", False),

    # Para onde o aplicativo manda as perguntas da IA. A chave do Gemini fica
    # la, e nunca dentro do programa que as pessoas baixam.
    url_servidor_acessilab=_get_env("URL_SERVIDOR_ACESSILAB", ""),

    # A tela montada (`npm run build`), que o aplicativo entrega ele mesmo. No
    # servidor quem entrega a tela e o Nginx, e isto fica vazio.
    pasta_site=_get_env("PASTA_SITE", ""),

    # Onde guardar as fotos das paginas. Vazio usa backend/capturas. O
    # aplicativo aponta para a pasta do usuario, porque a pasta do programa
    # pode nao aceitar escrita.
    pasta_capturas=_get_env("PASTA_CAPTURAS", ""),

    # O timeout de 45s cobre só o carregamento da página. Estes limites cobrem
    # a tarefa inteira — incluindo AxeCore e montagem do relatório, que hoje
    # não têm limite nenhum e podem prender uma vaga do worker para sempre.
    task_soft_time_limit_s=_get_env_int("TASK_SOFT_TIME_LIMIT_S", 120),
    task_time_limit_s=_get_env_int("TASK_TIME_LIMIT_S", 150),
    worker_max_tasks_per_child=_get_env_int("WORKER_MAX_TASKS_PER_CHILD", 20),

    mongo_uri=_get_env("MONGO_URI", ""),
    mongo_db_name=_get_env("MONGO_DB_NAME", "waveclone_db"),

    # Quanto esperar o Atlas responder antes de desistir. Curto de propósito:
    # o banco guarda histórico e cache, e nenhum dos dois pode fazer o usuário
    # esperar. Os testes usam um valor bem menor para não ficarem lentos.
    mongo_timeout_ms=_get_env_int("MONGO_TIMEOUT_MS", 5000),

    ai_provider=_get_env("AI_PROVIDER", "gemini"),
    gemini_api_key=_get_env("GEMINI_API_KEY", ""),
    # Teto para uma resposta da IA.
    #
    # Sem isto nao havia teto nenhum: se o Gemini parasse de responder sem
    # fechar a conexao, o pedido ficava pendurado para sempre -- a conversa
    # girando na tela e uma thread do servidor presa junto. 30 segundos e folga
    # larga para uma resposta que normalmente leva de 2 a 5.
    gemini_timeout_ms=_get_env_int("GEMINI_TIMEOUT_MS", 30000),
    gemini_modelos=_get_env_list(
        "GEMINI_MODELOS",
        "gemini-2.5-flash,gemini-2.5-flash-lite,gemini-2.0-flash"
    ),

    analysis_timeout_ms=_get_env_int("ANALYSIS_TIMEOUT_MS", 45000),
    blocked_resource_types=_get_env_list(
        "BLOCKED_RESOURCE_TYPES",
        "image,media,font,websocket"
    ),

    # Antes o padrão era "*", que autoriza qualquer site a chamar esta API.
    # Em produção tudo passa pelo Nginx na mesma origem, então requisição do
    # próprio frontend nem usa CORS — fechar o padrão não quebra nada e evita
    # que a API fique aberta por descuido.
    cors_origins=_get_env_list(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:8081",
    ),

    # Generosos de propósito: ninguém usando o site normalmente esbarra neles.
    # Servem contra script automatizado, não contra pessoa.
    rate_limit_analises=_get_env_int("RATE_LIMIT_ANALISES", 10),
    rate_limit_analises_janela_s=_get_env_int("RATE_LIMIT_ANALISES_JANELA_S", 600),
    rate_limit_chat=_get_env_int("RATE_LIMIT_CHAT", 20),
    rate_limit_chat_janela_s=_get_env_int("RATE_LIMIT_CHAT_JANELA_S", 600),

    max_caracteres_url=_get_env_int("MAX_CARACTERES_URL", 2048),
    max_caracteres_mensagem_chat=_get_env_int("MAX_CARACTERES_MENSAGEM_CHAT", 2000),

    # A captura da pagina custa um carregamento a mais por analise. Deixar
    # ligada por padrao porque o painel visual e o motivo dela existir; desligue
    # se o servidor estiver apertado.
    captura_ativa=_get_env_bool("CAPTURA_ATIVA", True),

    # Teto de altura da imagem. Pagina longa gera captura gigante, e quem paga
    # a conta e a memoria do servidor.
    captura_altura_maxima_px=_get_env_int("CAPTURA_ALTURA_MAXIMA_PX", 6000),

    # Depois disso o arquivo e apagado. Sem isso o disco enche em silencio.
    captura_validade_horas=_get_env_int("CAPTURA_VALIDADE_HORAS", 6),
)