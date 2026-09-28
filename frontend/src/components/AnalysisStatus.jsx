import { useEffect, useState } from 'react'

// A partir daqui a espera deixa de ser "normal" e vale explicar.
const SEGUNDOS_PARA_EXPLICAR = 12

/**
 * A faixa que conta o que está acontecendo com a análise.
 *
 * POR QUE ELA GANHOU UM RELÓGIO
 * -----------------------------
 * Antes era só uma caixa de texto parada. Uma análise leva de 4 a 10 segundos
 * -- e na máquina local, onde não há fila, a primeira mensagem ("Enviando URL
 * para analise...") ficava na tela o tempo inteiro, porque a análise acontece
 * dentro daquele mesmo pedido. Quem usava via uma frase imóvel dizendo
 * "enviando" enquanto o trabalho todo rolava, e concluía, com razão, que tinha
 * travado.
 *
 * O conserto não é deixar mais rápido: 4 segundos para abrir um site, rodar o
 * AxeCore e fotografar a página são 4 segundos honestos. O conserto é a tela
 * mostrar que está viva -- daí o ponto que pulsa e o contador.
 *
 * O CONTADOR NÃO É LIDO EM VOZ ALTA
 * ---------------------------------
 * A faixa é uma região `aria-live`: tudo que muda dentro dela é anunciado por
 * leitor de tela. Um número trocando a cada segundo viraria "um... dois...
 * três..." sem parar, tornando a página inutilizável para quem depende disso.
 * Por isso o relógio é `aria-hidden`, e só a mensagem é anunciada.
 */
export default function AnalysisStatus({ statusAnalise, erroBackend, desde }) {
  const [segundos, setSegundos] = useState(0)

  useEffect(() => {
    if (!desde || erroBackend) return undefined

    const relogio = setInterval(() => {
      setSegundos(Math.floor((Date.now() - desde) / 1000))
    }, 1000)

    return () => clearInterval(relogio)
  }, [desde, erroBackend])

  if (!statusAnalise && !erroBackend) return null

  const emAndamento = Boolean(desde) && !erroBackend

  return (
    <section
      className={`rounded-lg border px-4 py-3 ${
        erroBackend
          ? 'border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950 text-red-900 dark:text-red-200'
          : 'border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950 text-blue-950 dark:text-blue-100'
      }`}
      aria-live="polite"
    >
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold">
          {erroBackend ? 'Analise interrompida' : 'Status da analise'}
        </p>

        {emAndamento && (
          <span
            aria-hidden="true"
            className="flex shrink-0 items-center gap-2 font-mono text-xs text-blue-800 dark:text-blue-300"
          >
            <span className="relative flex h-2 w-2">
              {/*
                O anel que pulsa. `motion-safe:` é do próprio Tailwind: a classe
                só vale para quem NÃO pediu movimento reduzido. Quem pediu
                continua vendo o ponto cheio, parado -- o sinal de vida vira o
                contador, que já basta.
              */}
              <span className="absolute inline-flex h-full w-full rounded-full bg-blue-500 opacity-70 motion-safe:animate-ping" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-blue-700 dark:bg-blue-400" />
            </span>
            {segundos}s
          </span>
        )}
      </div>

      <p className="mt-1 text-sm leading-6">{erroBackend || statusAnalise}</p>

      {/*
        Depois de alguns segundos, dizer por que demora. Some assim que a
        análise termina, e nunca aparece em caso de erro.
      */}
      {emAndamento && segundos >= SEGUNDOS_PARA_EXPLICAR && (
        <p className="mt-2 text-xs leading-5 text-blue-900/80 dark:text-blue-200/80">
          Sites grandes levam mais tempo: o AcessiLab abre a pagina inteira,
          procura os problemas e ainda tira uma foto dela para mostrar onde cada
          um esta.
        </p>
      )}
    </section>
  )
}
