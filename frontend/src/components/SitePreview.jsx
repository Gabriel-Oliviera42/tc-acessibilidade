import { useEffect, useRef, useState } from 'react'
import { Info } from 'lucide-react'

// Mesma escala do relatório, para o retângulo na foto e o item da lista
// falarem a mesma língua.
const CORES = {
  critical: { cor: '#b91c1c', nome: 'Critico' },
  serious: { cor: '#c2410c', nome: 'Serio' },
  moderate: { cor: '#a16207', nome: 'Moderado' },
  minor: { cor: '#0e7490', nome: 'Menor' },
}

/**
 * A página analisada, com os problemas marcados.
 *
 * POR QUE UMA FOTO, E NÃO O SITE DE VERDADE
 * -----------------------------------------
 * Colocar o site num `iframe` não funciona, por dois motivos independentes: a
 * maioria dos sites recusa ser embutida, e mesmo que aceitasse a política de
 * mesma origem impediria desenhar por cima -- que é justamente o que
 * precisamos fazer. Então o backend tira uma foto e manda, junto, a posição de
 * cada problema; os retângulos são desenhados aqui, sobre a imagem.
 *
 * POR QUE NÃO HÁ BOTÃO DE ZOOM
 * ----------------------------
 * A foto sempre ocupa a largura disponível. Quem controla o tamanho é a barra
 * que divide a tela: puxá-la para a esquerda dá mais espaço ao site e a foto
 * cresce; fechar o relatório dá a tela inteira e ela chega ao tamanho real.
 * Um seletor de zoom seria um segundo jeito de fazer a mesma coisa.
 *
 * COMO AS MARCAÇÕES FUNCIONAM
 * ---------------------------
 * Cada problema tem uma etiqueta numerada, na cor da gravidade, grudada no
 * canto do elemento -- é o que se enxerga de longe. O contorno cheio só
 * aparece no problema escolhido, e a página escurece em volta dele: o próprio
 * elemento continua no claro, como um holofote. A primeira versão escurecia a
 * página inteira com uma camada por cima, o que apagava também aquilo que a
 * pessoa acabara de pedir para ver.
 * A versão anterior desenhava os 33 contornos ao mesmo tempo, e eles sumiam no
 * meio das cores do próprio site.
 *
 * Com um problema escolhido, os outros viram bolinhas sem número. A primeira
 * tentativa foi deixá-los numerados e apagados (opacity 0.3), e a auditoria
 * mostrou o preço: número branco desbotado sobre etiqueta desbotada dá 2,91:1
 * de contraste, quando o mínimo é 4,5:1. Texto ilegível não é discreto, é só
 * ilegível. A bolinha diz a mesma coisa -- "tem outro problema aqui" -- sem
 * escrever nada que não se consiga ler, e ainda limpa a tela.
 */
export default function SitePreview({
  ticketId,
  captura,
  problemas,
  erroSelecionado,
  aoSelecionarMarca,
}) {
  // Estado da imagem amarrado ao ticket, derivado durante a renderização.
  const [estadoImagem, setEstadoImagem] = useState({ ticket: null, status: 'carregando' })
  const [larguraDisponivel, setLarguraDisponivel] = useState(0)

  const palcoRef = useRef(null)

  const status = estadoImagem.ticket === ticketId ? estadoImagem.status : 'carregando'
  const temCaptura = Boolean(captura?.disponivel && ticketId)

  // A foto tem a largura da página original (1280px, normalmente) e o painel
  // é menor. Medimos o espaço e aplicamos a proporção; os retângulos usam a
  // mesma escala, então nunca se descolam da imagem.
  useEffect(() => {
    const palco = palcoRef.current
    if (!palco) return

    const medir = () => {
      const largura = palco.clientWidth
      setLarguraDisponivel((anterior) => (anterior === largura ? anterior : largura))
    }

    medir()

    const observador = new ResizeObserver(medir)
    observador.observe(palco)

    // O ResizeObserver deveria bastar, mas em alguns contextos ele não dispara
    // ao redimensionar a janela. Ouvir o resize custa quase nada e cobre isso.
    window.addEventListener('resize', medir)

    return () => {
      observador.disconnect()
      window.removeEventListener('resize', medir)
    }
  }, [temCaptura])

  // Rola até o problema escolhido, venha ele da lista ou de um clique na foto.
  useEffect(() => {
    if (!erroSelecionado || !temCaptura || !palcoRef.current) return

    const marca = captura.marcas.find((m) => m.chave === erroSelecionado)
    if (!marca) return

    const palco = palcoRef.current
    const e = larguraDisponivel > 0 ? Math.min(larguraDisponivel / captura.largura, 1) : 1

    palco.scrollTo({
      top: Math.max((marca.y + marca.altura / 2) * e - palco.clientHeight / 2, 0),
      left: Math.max((marca.x + marca.largura / 2) * e - palco.clientWidth / 2, 0),
      behavior: 'smooth',
    })
  }, [erroSelecionado, temCaptura, captura, larguraDisponivel])

  if (!temCaptura) {
    return (
      <p className="p-4 text-sm leading-6 text-slate-600 dark:text-slate-400">
        A imagem desta pagina nao pode ser gerada. Isso acontece quando o site
        bloqueia a captura ou quando o recurso esta desligado no servidor.
        O relatorio ao lado continua completo.
      </p>
    )
  }

  const escala = larguraDisponivel > 0
    ? Math.min(larguraDisponivel / captura.largura, 1)
    : 0

  // A numeração vem pronta de fora, para bater exatamente com a da lista.
  const numeroPorChave = new Map(problemas.map((p, i) => [p.chave, i + 1]))
  const dadosPorChave = new Map(problemas.map((p) => [p.chave, p]))

  const marcaEscolhida = erroSelecionado
    ? captura.marcas.find((m) => m.chave === erroSelecionado)
    : null

  // A area iluminada pelo holofote.
  //
  // Nao e exatamente o elemento. Muito problema esta num icone de 18x12px, e
  // um buraco desse tamanho nao ilumina nada -- fica escondido atras da propria
  // borda vermelha. Entao o buraco ganha uma folga em volta e um tamanho
  // minimo, medidos em pixels de TELA (por isso o `/escala`: a foto e desenhada
  // reduzida, e sem converter a folga encolheria junto).
  const luz = (() => {
    if (!marcaEscolhida) return null

    const emPixelsDaTela = escala > 0 ? 1 / escala : 1
    const folga = 10 * emPixelsDaTela
    const minimo = 40 * emPixelsDaTela

    const largura = Math.max(marcaEscolhida.largura + folga * 2, minimo)
    const altura = Math.max(marcaEscolhida.altura + folga * 2, minimo)

    return {
      largura,
      altura,
      x: marcaEscolhida.x + marcaEscolhida.largura / 2 - largura / 2,
      y: marcaEscolhida.y + marcaEscolhida.altura / 2 - altura / 2,
      raio: 8 * emPixelsDaTela,
    }
  })()

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-start gap-2 border-b border-slate-100 bg-slate-50 px-4 py-2 text-xs leading-5 text-slate-600 dark:border-slate-800 dark:bg-slate-800 dark:text-slate-400">
        <Info size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
        <p>
          Foto da pagina no momento da analise.
          {captura.elementos_sem_posicao > 0 && (
            <>
              {' '}
              <strong className="font-semibold text-slate-700 dark:text-slate-300">
                {captura.elementos_sem_posicao} problema
                {captura.elementos_sem_posicao === 1 ? '' : 's'} nao aparece
                {captura.elementos_sem_posicao === 1 ? '' : 'm'} aqui
              </strong>
              {' '}porque sao de elementos invisiveis ou de estrutura. A lista continua completa.
            </>
          )}
          {captura.cortada && ' A pagina e muito longa e a foto mostra so o comeco.'}
        </p>
      </div>

      <div ref={palcoRef} className="min-h-0 flex-1 overflow-auto bg-slate-100 dark:bg-slate-800">
        {status === 'erro' ? (
          <p className="p-6 text-center text-sm text-slate-600 dark:text-slate-400">
            A imagem desta analise nao esta mais disponivel.
            Analise o site de novo para gerar outra.
          </p>
        ) : (
          <div
            className="relative origin-top-left"
            style={{
              width: captura.largura,
              height: captura.altura,
              transform: `scale(${escala || 0.001})`,
              // O `transform` não muda o espaço que o elemento ocupa; sem
              // compensar, sobraria uma área vazia enorme para rolar.
              marginBottom: captura.altura * (escala || 0) - captura.altura,
              marginRight: captura.largura * (escala || 0) - captura.largura,
              // A escala para em 1: a foto nunca é ampliada além do tamanho
              // real. Então, num painel mais largo que a página fotografada
              // (é o que acontece ao fechar o relatório numa tela grande),
              // sobra espaço. Centralizar deixa a sobra dos dois lados, em vez
              // de uma faixa cinza só à direita.
              marginLeft: Math.max(
                (larguraDisponivel - captura.largura * (escala || 0)) / 2,
                0,
              ),
            }}
          >
            <img
              src={`/analisar/${ticketId}/captura`}
              alt={`Captura da pagina analisada, com ${captura.marcas.length} problemas marcados`}
              width={captura.largura}
              height={captura.altura}
              onLoad={() => setEstadoImagem({ ticket: ticketId, status: 'ok' })}
              onError={() => setEstadoImagem({ ticket: ticketId, status: 'erro' })}
              className="block h-full w-full bg-white"
            />

            {/*
              O holofote.

              E um retangulo vazio na posicao do problema escolhido, com uma
              sombra de 9999px. Sombra so pinta o que esta FORA do elemento --
              entao o problema fica no claro e a pagina inteira escurece em
              volta dele.

              Fica numa camada propria, abaixo das marcas, de proposito: quando
              a sombra morava na propria marca escolhida, ela passava por cima
              das outras e as deixava borradas. Aqui todas as marcas continuam
              nitidas por cima do escuro.
            */}
            {luz && (
              <div
                aria-hidden="true"
                style={{
                  position: 'absolute',
                  left: luz.x,
                  top: luz.y,
                  width: luz.largura,
                  height: luz.altura,
                  borderRadius: luz.raio,
                  boxShadow: '0 0 0 9999px rgba(2,6,23,.55)',
                  zIndex: 5,
                }}
                className="pointer-events-none"
              />
            )}

            {captura.marcas.map((marca) => {
              const cor = CORES[marca.impacto] || CORES.minor
              const numero = numeroPorChave.get(marca.chave)
              const problema = dadosPorChave.get(marca.chave)
              const escolhida = erroSelecionado === marca.chave

              // Tem alguem escolhido, e nao e este: fica de bolinha.
              const recuada = Boolean(erroSelecionado) && !escolhida

              // A etiqueta e o contorno crescem junto com a imagem quando a
              // escala é pequena; sem isso, num painel estreito a etiqueta
              // vira um ponto de 4px e ninguém acha.
              const compensar = escala > 0 ? 1 / escala : 1

              if (!numero) return null

              // ONDE A ETIQUETA FICA
              //
              // Acima do canto superior esquerdo, encostada nele -- nunca em
              // cima do elemento. Muito problema esta num icone de 18x12px, e
              // a etiqueta e maior que isso: posta por dentro, ela escondia
              // exatamente o que a pessoa pediu para ver.
              //
              // A conta e em pixels da imagem (por isso o `aumento`), porque e
              // nesse sistema que a etiqueta e posicionada. Quando nao ha
              // espaco acima -- elemento colado no topo da pagina -- ela volta
              // para dentro do canto, que e o unico lugar onde nao seria
              // cortada.
              const aumento = compensar * (escolhida ? 1.2 : 1)
              const alturaDaEtiqueta = 20 * aumento
              const cabeAcima = marca.y > alturaDaEtiqueta + 8

              const posicaoDaEtiqueta = cabeAcima
                ? `translate(-4px, ${-(alturaDaEtiqueta + 4)}px)`
                : 'translate(3px, 3px)'

              return (
                <button
                  key={marca.chave}
                  type="button"
                  data-chave={marca.chave}
                  onClick={() => aoSelecionarMarca?.(marca.chave)}
                  aria-pressed={escolhida}
                  aria-label={`Problema ${numero}, ${cor.nome.toLowerCase()}: ${problema?.ajuda || marca.regra}`}
                  style={{
                    position: 'absolute',
                    left: marca.x,
                    top: marca.y,
                    width: Math.max(marca.largura, 8),
                    height: Math.max(marca.altura, 8),
                    color: cor.cor,
                    zIndex: escolhida ? 20 : 10,
                  }}
                  className="border-0 bg-transparent p-0 focus:outline-none"
                >
                  {/*
                    Contorno: cheio no escolhido, tracejado quando ninguem
                    escolheu nada, e nenhum nos recuados -- 32 tracejados em
                    volta do escolhido roubam justamente a atencao que o veu
                    acabou de dar a ele.
                  */}
                  {!recuada && (
                    <span
                      aria-hidden="true"
                      style={{
                        borderColor: 'currentColor',
                        borderWidth: (escolhida ? 3 : 2) * compensar,
                        borderStyle: escolhida ? 'solid' : 'dashed',
                        opacity: escolhida ? 1 : 0.65,
                        boxShadow: escolhida
                          ? `0 0 0 ${3 * compensar}px rgba(255,255,255,.95)`
                          : 'none',
                      }}
                      className="absolute inset-0 rounded-sm"
                    />
                  )}

                  {recuada ? (
                    <span
                      aria-hidden="true"
                      style={{
                        transform: `translate(-40%, -40%) scale(${compensar})`,
                        backgroundColor: cor.cor,
                        boxShadow: '0 0 0 1.5px rgba(255,255,255,.9)',
                        opacity: 0.75,
                      }}
                      className="absolute left-0 top-0 h-2.5 w-2.5 origin-top-left rounded-full"
                    />
                  ) : (
                    <span
                      aria-hidden="true"
                      style={{
                        transform: `${posicaoDaEtiqueta} scale(${aumento})`,
                        backgroundColor: cor.cor,
                        boxShadow: '0 0 0 2px rgba(255,255,255,.95), 0 1px 4px rgba(0,0,0,.45)',
                      }}
                      className="absolute left-0 top-0 flex h-5 min-w-[1.25rem] origin-top-left items-center justify-center rounded px-1 font-mono text-[0.7rem] font-semibold leading-none text-white"
                    >
                      {numero}
                    </span>
                  )}
                </button>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
