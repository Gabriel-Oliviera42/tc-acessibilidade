from celery import Celery
from celery.signals import worker_process_init

from core.config import settings


celery_app = Celery(
    "motor_acessibilidade",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["tasks"]
)

celery_app.conf.update(
    task_track_started=True,

    # ---------------------------------------------------------------------
    # Limites de tempo (Etapa 2.1)
    # ---------------------------------------------------------------------
    # O worker atende 2 analises ao mesmo tempo. Antes disto, nada interrompia
    # uma tarefa travada: o timeout de 45s cobre so o carregamento da pagina,
    # nao o AxeCore nem a montagem do relatorio.
    #
    # Consequencia real: duas analises penduradas ocupavam as duas vagas para
    # sempre. A fila continuava aceitando pedidos e ninguem mais era atendido,
    # ate alguem reiniciar o container na mao.
    #
    # soft: avisa a tarefa, que ainda consegue responder com mensagem amigavel.
    # hard: mata o processo, para o caso de a tarefa ignorar o aviso.
    task_soft_time_limit=settings.task_soft_time_limit_s,
    task_time_limit=settings.task_time_limit_s,

    # ---------------------------------------------------------------------
    # Reciclagem do processo
    # ---------------------------------------------------------------------
    # O Chromium vaza memoria ao longo de varias execucoes. Trocar o processo
    # do worker a cada N analises devolve essa memoria ao sistema. Num servidor
    # compartilhado com a faculdade, isso importa.
    worker_max_tasks_per_child=settings.worker_max_tasks_per_child,
)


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


# ---------------------------------------------------------------------------
# Aquecimento do navegador
# ---------------------------------------------------------------------------
#
# Quem roda a analise em producao e o worker, e nao a API -- entao e aqui que o
# custo do primeiro Chromium precisa ser pago. Ver services/aquecimento.py para
# a medicao que motivou isto.
#
# `worker_process_init` dispara em cada processo filho do worker, inclusive nos
# que nascem depois de uma reciclagem por `worker_max_tasks_per_child`. O custo
# por processo e pequeno (o grande e por maquina), e o aquecimento so acontece
# uma vez em cada um.
#
# Em modo sem fila nao ha worker: quem aquece e a propria API, no main.py.
@worker_process_init.connect
def _aquecer_ao_iniciar_o_worker(**_):
    from services.aquecimento import aquecer_navegador_em_segundo_plano

    aquecer_navegador_em_segundo_plano()