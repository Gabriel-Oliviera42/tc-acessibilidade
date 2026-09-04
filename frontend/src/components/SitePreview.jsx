import { useEffect, useRef, useState } from 'react'
import { ChevronDown, Image as IconeImagem, Info, Maximize2 } from 'lucide-react'

// Mesma escala de gravidade usada no relatorio, para o retangulo na foto e o
// item da lista falarem a mesma lingua.
const CORES = {
  critical: { borda: '#b91c1c', fundo: 'rgba(185, 28, 28, 0.14)', nome: 'Critico' },
  serious: { borda: '#c2410c', fundo: 'rgba(194, 65, 12, 0.14)', nome: 'Serio' },
  moderate: { borda: '#a16207', fundo: 'rgba(161, 98, 7, 0.14)', nome: 'Moderado' },
  minor: { borda: '#0e7490', fundo: 'rgba(14, 116, 144, 0.14)', nome: 'Menor' },
}

/**
 * Mostra a pagina analisada com os elementos problematicos marcados.
 *
 * POR QUE UMA FOTO, E NAO O SITE DE VERDADE
 * -----------------------------------------
 * Colocar o site num `iframe` nao funciona, por dois motivos independentes:
 * a maioria dos sites recusa ser embutida, e mesmo que aceitasse a politica de
 * mesma origem impediria desenhar por cima -- que e justamente o que
 * precisamos fazer.
 *
 * Entao o backend tira uma foto e manda, junto, a posicao de cada problema.
 * Os retangulos sao desenhados AQUI, na propria pagina do AcessiLab, sobre uma
 * imagem. Sem restricao nenhuma, e funciona com qualquer site.
 */
export default function SitePreview({
  ticketId,
  captura,
  aberto,
  setAberto,
  erroSelecionado,
  aoSelecionarMarca,
}) {
  // Estado da imagem amarrado ao ticket, e nao guardado solto.
  //
  // A versao anterior zerava isto dentro de um useEffect, o que o eslint
  // reprova com razao: setState dentro de efeito provoca renderizacao em
  // cascata. Guardando o ticket junto, o estado "certo" e simplesmente
  // derivado durante a renderizacao -- sem efeito nenhum.
  const [estadoImagem, setEstadoImagem] = useState({ ticket: null, status: 'carregando' })
  const [larguraExibida, setLarguraExibida] = useState(0)

  const areaRef = useRef(null)

  const status = estadoImagem.ticket === ticketId ? estadoImagem.status : 'carregando'

  // A imagem tem largura fixa (a da pagina original, que pode ser 1280px) e o
  // painel e estreito. Os retangulos precisam encolher junto, entao medimos a
  // largura de exibicao e aplicamos a mesma proporcao.
  useEffect(() => {
    const area = areaRef.current
    if (!aberto || !area) return

    const medir = () => {
      const largura = areaRef.current?.clientWidth || 0
      setLarguraExibida((anterior) => (anterior === largura ? anterior : largura))
    }

    medir()

    const observador = new ResizeObserver(medir)
    observador.observe(area)

    // O ResizeObserver deveria bastar, mas em alguns contextos ele nao dispara
    // ao redimensionar a janela (visto durante os testes: a area encolheu de
    // 540 para 469px e o observador ficou calado). Ouvir tambem o resize da
    // janela custa quase nada e cobre esse buraco -- sem ele, a foto fica maior
    // que o painel depois que a pessoa reduz o navegador.
    window.addEventListener('resize', medir)

    return () => {
      observador.disconnect()
      window.removeEventListener('resize', medir)
    }
  }, [aberto, captura])

  // Rola ate o retangulo do erro escolhido na lista.
  useEffect(() => {
    if (!aberto || !erroSelecionado) return

    const alvo = areaRef.current?.querySelector(`[data-chave="${erroSelecionado}"]`)
    alvo?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [erroSelecionado, aberto])

  const temCaptura = Boolean(captura?.disponivel && ticketId)
  const escala = temCaptura && captura.largura > 0
    ? Math.min(larguraExibida / captura.largura, 1)
    : 1

  return (
    <section className="overflow-hidden rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900">
      <h2>
        <button
          type="button"
          onClick={() => setAberto(!aberto)}
          aria-expanded={aberto}
          aria-controls="painel-do-site"
          className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800"
        >
          <span className="flex items-center gap-2 text-sm font-semibold text-slate-950 dark:text-slate-50">
            <IconeImagem size={17} className="text-blue-700 dark:text-blue-400" aria-hidden="true" />
            Visual do site
            {temCaptura && (
              <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-xs font-medium text-slate-600 dark:text-slate-400">
                {captura.marcas.length} marcado{captura.marcas.length === 1 ? '' : 's'}
              </span>
            )}
          </span>
          <ChevronDown
            size={18}
            aria-hidden="true"
            className={`shrink-0 text-slate-500 dark:text-slate-400 transition-transform ${aberto ? 'rotate-180' : ''}`}
          />
        </button>
      </h2>

      <div id="painel-do-site" hidden={!aberto}>
        {!temCaptura ? (
          <p className="border-t border-slate-100 dark:border-slate-800 px-4 py-4 text-sm leading-6 text-slate-600 dark:text-slate-400">
            A imagem desta pagina nao pode ser gerada. Isso acontece quando o
            site bloqueia a captura ou quando o recurso esta desligado no
            servidor. O relatorio ao lado continua completo.
          </p>
        ) : (
          <div className="border-t border-slate-100 dark:border-slate-800">
            <div className="flex items-start gap-2 bg-slate-50 dark:bg-slate-800 px-4 py-2.5 text-xs leading-5 text-slate-600 dark:text-slate-400">
              <Info size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
              <p>
                Foto da pagina no momento da analise, com os problemas marcados.
                {captura.elementos_sem_posicao > 0 && (
                  <>
                    {' '}
                    <strong className="font-semibold text-slate-700 dark:text-slate-300">
                      {captura.elementos_sem_posicao} problema
                      {captura.elementos_sem_posicao === 1 ? '' : 's'} nao aparece
                      {captura.elementos_sem_posicao === 1 ? '' : 'm'} aqui
                    </strong>
                    {' '}porque sao de elementos invisiveis ou de estrutura da
                    pagina. A lista ao lado continua sendo a fonte completa.
                  </>
                )}
                {captura.cortada && ' A pagina e muito longa e a foto mostra so o comeco.'}
              </p>
            </div>

            <div className="flex items-center justify-between gap-2 border-t border-slate-100 dark:border-slate-800 px-4 py-2">
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {captura.largura} x {captura.altura} pixels
              </p>
              {/*
                A foto e reduzida para caber no painel. Para inspecionar um
                detalhe, o tamanho real resolve -- e sai de graca, porque a
                imagem ja esta servida por uma URL propria.
              */}
              <a
                href={`/analisar/${ticketId}/captura`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 dark:text-blue-400 underline underline-offset-2 hover:text-blue-900 dark:hover:text-blue-200"
              >
                <Maximize2 size={13} aria-hidden="true" />
                Abrir a foto em tamanho real
              </a>
            </div>

            <div ref={areaRef} className="max-h-[70vh] overflow-auto bg-slate-100 dark:bg-slate-800 p-2">
              <div
                className="relative mx-auto"
                style={{
                  width: captura.largura * escala,
                  height: captura.altura * escala,
                }}
              >
                {status === 'carregando' && (
                  <p className="absolute inset-0 flex items-center justify-center text-sm text-slate-500 dark:text-slate-400">
                    Carregando a imagem da pagina...
                  </p>
                )}

                {status === 'erro' ? (
                  <p className="absolute inset-0 flex items-center justify-center px-4 text-center text-sm text-slate-600 dark:text-slate-400">
                    A imagem desta analise nao esta mais disponivel. Analise o
                    site de novo para gerar outra.
                  </p>
                ) : (
                  <img
                    src={`/analisar/${ticketId}/captura`}
                    alt={`Captura da pagina analisada, com ${captura.marcas.length} problemas marcados`}
                    width={captura.largura}
                    height={captura.altura}
                    onLoad={() => setEstadoImagem({ ticket: ticketId, status: 'ok' })}
                    onError={() => setEstadoImagem({ ticket: ticketId, status: 'erro' })}
                    className="block h-full w-full rounded border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900"
                  />
                )}

                {status !== 'erro' && captura.marcas.map((marca) => {
                  const cor = CORES[marca.impacto] || CORES.minor
                  const selecionada = erroSelecionado === marca.chave

                  return (
                    <button
                      key={marca.chave}
                      type="button"
                      data-chave={marca.chave}
                      onClick={() => aoSelecionarMarca?.(marca.chave)}
                      title={`${cor.nome}: ${marca.regra}`}
                      aria-label={`Problema ${cor.nome.toLowerCase()}: ${marca.regra}. Abrir na lista.`}
                      style={{
                        position: 'absolute',
                        left: marca.x * escala,
                        top: marca.y * escala,
                        width: Math.max(marca.largura * escala, 6),
                        height: Math.max(marca.altura * escala, 6),
                        borderColor: cor.borda,
                        backgroundColor: selecionada ? cor.fundo : 'transparent',
                        borderWidth: selecionada ? 3 : 2,
                      }}
                      className="rounded-sm border-solid transition-colors hover:bg-white/25 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-1"
                    />
                  )
                })}
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
