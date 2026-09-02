from celery import Celery

from core.config import settings


celery_app = Celery(
    "motor_acessibilidade",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["tasks"]
)

celery_app.conf.update(task_track_started=True)


# ---------------------------------------------------------------------------
# Modo sem fila -- SOMENTE para desenvolvimento local
# ---------------------------------------------------------------------------
#
# O Redis nao roda nativamente no Windows, e nem todo mundo tem Docker
# instalado. Sem alternativa, seria impossivel abrir o AcessiLab na propria
# maquina para ver uma mudanca funcionando.
#
# Com EXECUTAR_SEM_FILA=1, o Celery entra em modo "eager": a analise roda na
# hora, dentro do proprio processo da API, e o resultado fica guardado em
# memoria. Nao e um caminho de codigo paralelo inventado por nos -- e um
# recurso do proprio Celery, e a analise executada e exatamente a mesma.
#
# A diferenca visivel: POST /analisar demora o tempo da analise inteira em vez
# de responder na hora, porque nao ha fila para esperar a vez.
#
# NUNCA ligar isto em producao: sem fila, duas pessoas analisando ao mesmo
# tempo abririam dois Chromium dentro do processo da API e derrubariam o site.
if settings.executar_sem_fila:
    celery_app.conf.update(
        task_always_eager=True,
        task_eager_propagates=False,
        task_store_eager_result=True,
        result_backend="cache+memory://",
    )