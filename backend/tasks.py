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
    """
    Executa uma analise e vai publicando em que ponto ela esta.

    O QUE MUDOU NA ETAPA 3.1
    ------------------------
    Antes esta funcao anunciava tres etapas -- "preparando", "executando" e
    "finalizando" -- mas as duas primeiras eram disparadas uma logo apos a
    outra, sem nada acontecendo entre elas, e a terceira so depois que a
    analise ja tinha terminado.

    Na pratica o usuario via uma frase congelada por 40 segundos e nao tinha
    como saber se o sistema estava trabalhando ou tinha morrido.

    Agora quem avisa e o proprio analisador, nos pontos em que o trabalho
    realmente comeca: conferindo o endereco, abrindo o navegador, carregando a
    pagina, procurando problemas, montando o relatorio. Nenhuma etapa nova foi
    inventada -- sao as que sempre existiram, agora contadas na hora certa.
    """
    def publicar_progresso(etapa: str, mensagem: str) -> None:
        self.update_state(
            state="PROGRESS",
            meta={
                "etapa": etapa,
                "codigo_status": etapa,
                "mensagem": mensagem,
            },
        )

    def publicar_relatorio(relatorio: dict) -> None:
        """
        Manda o relatorio para a tela antes de a foto ficar pronta.

        Vai pelo mesmo canal do progresso -- e so mais um campo no `meta` --,
        entao nao inventa rota nem estado novo. O frontend ve `resultado_parcial`,
        mostra a lista na hora, e continua perguntando ate o SUCCESS trazer o
        resultado completo, ja com a foto.
        """
        self.update_state(
            state="PROGRESS",
            meta={
                "etapa": "relatorio_pronto",
                "codigo_status": "relatorio_pronto",
                "mensagem": "Relatorio pronto. Preparando a foto da pagina...",
                "resultado_parcial": relatorio,
            },
        )

    try:
        resultado = rodar_corrotina(
            executar_analise_completa(
                url,
                ao_progredir=publicar_progresso,
                ao_ter_relatorio=publicar_relatorio,
                # O id da tarefa nomeia o arquivo da captura, e e o mesmo
                # ticket que o frontend usa para pedir a imagem depois.
                ticket_id=self.request.id or "",
            )
        )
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

    return resultado
