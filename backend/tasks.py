import asyncio
from concurrent.futures import ThreadPoolExecutor

from celery.exceptions import SoftTimeLimitExceeded

from celery_app import celery_app
from core.logging_config import get_logger
from services.analyzer_service import executar_analise_completa, montar_erro_analise


logger = get_logger("Tarefa")


def rodar_corrotina(corrotina):
    """
    Executa uma corrotina, esteja ou nao dentro de um laco de eventos.

    No worker de verdade nao ha laco rodando, entao o caminho normal e o
    asyncio.run() de sempre -- nada muda em producao.

    No modo sem fila (EXECUTAR_SEM_FILA=1, so para desenvolvimento local), a
    tarefa roda dentro do processo da API, que JA tem um laco de eventos ativo.
    Nesse caso asyncio.run() falha com "cannot be called from a running event
    loop". A saida e executar numa thread separada, que comeca sem laco algum.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(corrotina)

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, corrotina).result()


@celery_app.task(bind=True, name="analisar_site")
def tarefa_analisar_site(self, url: str):
    self.update_state(
        state="PROGRESS",
        meta={
            "etapa": "preparando",
            "codigo_status": "preparando_analise",
            "mensagem": "Preparando a analise de acessibilidade.",
        },
    )

    self.update_state(
        state="PROGRESS",
        meta={
            "etapa": "executando",
            "codigo_status": "executando_analise",
            "mensagem": "Carregando a pagina e verificando acessibilidade.",
        },
    )

    try:
        resultado = rodar_corrotina(executar_analise_completa(url))
    except SoftTimeLimitExceeded:
        # A tarefa passou do tempo maximo. Chegar aqui significa que a analise
        # travou depois do carregamento da pagina -- num site enorme, por
        # exemplo. Devolver um erro tratado, em vez de deixar a tarefa morrer,
        # faz o frontend mostrar uma mensagem clara em vez de girar para sempre.
        logger.warning(f"Tempo maximo excedido analisando {url}.")

        return montar_erro_analise(
            "tempo_excedido",
            (
                "A analise deste site demorou mais do que o limite permitido e "
                "foi interrompida. Ele pode ser pesado demais. Tente outra URL."
            ),
        )

    self.update_state(
        state="PROGRESS",
        meta={
            "etapa": "finalizando",
            "codigo_status": "finalizando_relatorio",
            "mensagem": "Finalizando o relatorio da analise.",
        },
    )

    return resultado
