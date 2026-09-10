import { BookOpen, Bot, Code2, Crosshair, Layers3, MessageCircle } from 'lucide-react'

const severityLabels = {
  critical: 'Critico',
  serious: 'Serio',
  moderate: 'Moderado',
  minor: 'Menor',
}

const severityClasses = {
  critical: 'border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950 text-red-800 dark:text-red-300',
  serious: 'border-orange-200 dark:border-orange-900 bg-orange-50 dark:bg-orange-950 text-orange-800 dark:text-orange-300',
  moderate: 'border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950 text-amber-900 dark:text-amber-200',
  minor: 'border-cyan-200 dark:border-cyan-900 bg-cyan-50 dark:bg-cyan-950 text-cyan-800 dark:text-cyan-300',
}

/**
 * Traduz um marcador do AxeCore para algo que se leia.
 *
 * O AxeCore devolve etiquetas como `wcag2a`, `wcag244` e `wcag1410`, e a
 * primeira versao desta tela mostrava isso cru na interface -- "WCAG244" nao
 * quer dizer nada para quem nao decorou a norma.
 *
 * Sao dois formatos:
 *   nivel     wcag2a, wcag2aa, wcag21aa, wcag22aa  -> "WCAG 2.1 AA"
 *   criterio  wcag244 -> 2.4.4      wcag1410 -> 1.4.10
 *
 * No criterio, os dois primeiros digitos sao o principio e a diretriz, e o
 * resto e o numero do criterio -- por isso `wcag1410` e 1.4.10, e nao 1.41.0.
 */
function traduzirMarcador(marcador) {
  const nivel = /^wcag(2\d?)(a{1,3})$/.exec(marcador)
  if (nivel) {
    const versao = nivel[1].length === 1 ? '2.0' : `2.${nivel[1][1]}`
    return { texto: `WCAG ${versao} ${nivel[2].toUpperCase()}`, titulo: 'Nivel de conformidade exigido' }
  }

  const criterio = /^wcag(\d)(\d)(\d+)$/.exec(marcador)
  if (criterio) {
    const numero = `${criterio[1]}.${criterio[2]}.${criterio[3]}`
    return { texto: `Criterio ${numero}`, titulo: `Criterio de sucesso ${numero} da WCAG` }
  }

  return { texto: marcador.toUpperCase(), titulo: marcador }
}

// Fundo do numero do problema. As mesmas cores da etiqueta sobre a foto.
const numeroClasses = {
  critical: 'bg-red-700 dark:bg-red-600',
  serious: 'bg-orange-700 dark:bg-orange-600',
  moderate: 'bg-amber-700 dark:bg-amber-600',
  minor: 'bg-cyan-700 dark:bg-cyan-600',
}

export default function IssueList({
  resultado,
  problemas,
  perguntarSobreErro,
  erroSelecionado,
  chavesComMarca,
  aoSelecionar,
}) {
  if (!resultado) {
    return (
      <section className="rounded-lg border border-dashed border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 p-6 text-sm text-slate-600 dark:text-slate-400">
        O relatorio aparecera aqui depois que a primeira URL for analisada.
      </section>
    )
  }

  if (!resultado.erros?.length) {
    return (
      <section className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950 p-6 text-sm text-emerald-900 dark:text-emerald-200">
        Nenhum problema de acessibilidade foi encontrado pela analise automatizada.
      </section>
    )
  }

  // A ordem vem pronta do App: e ela que da o numero de cada problema, e o
  // mesmo numero aparece na etiqueta sobre a foto. Ordenar de novo aqui faria
  // os dois discordarem.
  const errosOrdenados = problemas || []

  return (
    <div className="flex flex-col">
      <div className="space-y-3 p-3">
        {errosOrdenados.map((erro, index) => (
          <article
            key={erro.chave || `${erro.id}-${index}`}
            data-chave={erro.chave}
            className={`overflow-hidden rounded-lg border bg-white dark:bg-slate-900 shadow-sm transition ${
              erroSelecionado && erroSelecionado === erro.chave
                ? 'border-blue-600 dark:border-blue-500 ring-2 ring-blue-200 dark:ring-blue-800'
                : 'border-slate-200 dark:border-slate-700'
            }`}
          >
            {/*
              Tudo empilhado, sempre.

              A versao anterior usava `sm:flex-row`, e os breakpoints do
              Tailwind olham a LARGURA DA JANELA, nao a da coluna. Numa tela
              grande com o painel estreito, ele achava que havia espaco de
              sobra e punha titulo e botoes lado a lado numa coluna de 420px --
              o titulo saia uma palavra por linha.
            */}
            <div className="flex flex-col gap-3 border-b border-slate-100 p-4 dark:border-slate-800">
              <div className="flex flex-wrap items-center gap-2">
                {/*
                  O numero e a ponte com a foto: a etiqueta sobre o elemento na
                  captura tem exatamente este numero e esta cor.
                */}
                <span
                  aria-hidden="true"
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded font-mono text-xs font-semibold text-white ${
                    numeroClasses[erro.impacto] || numeroClasses.minor
                  }`}
                >
                  {index + 1}
                </span>

                <span
                  className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${
                    severityClasses[erro.impacto] || severityClasses.minor
                  }`}
                >
                  {severityLabels[erro.impacto] || erro.impacto}
                </span>

                <span className="inline-flex min-w-0 items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                  <Layers3 size={13} aria-hidden="true" className="shrink-0" />
                  <span className="truncate">{erro.id}</span>
                </span>
              </div>

              <h3 className="text-base font-semibold leading-6 text-slate-950 dark:text-slate-50">
                {erro.ajuda}
              </h3>

              <div className="flex flex-wrap items-center gap-2">
                {erro.wcag?.length > 0 ? (
                  erro.wcag.map((marcador) => {
                    const { texto, titulo } = traduzirMarcador(marcador)
                    return (
                      <span
                        key={marcador}
                        title={titulo}
                        className="rounded bg-slate-100 px-2 py-0.5 text-[0.7rem] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                      >
                        {texto}
                      </span>
                    )
                  })
                ) : (
                  /*
                    Sem nenhum marcador da WCAG.

                    Nao e falta de informacao: o AxeCore separa as regras em
                    duas familias. Uma aponta violacao de um criterio da norma;
                    a outra e recomendacao propria dele ("best practice"), como
                    "a pagina deveria ter um <main>". A segunda nao tem criterio
                    para citar -- e o vazio parecia defeito da nossa tela.
                  */
                  <span
                    title="Recomendacao do AxeCore. Nao viola um criterio da WCAG, mas melhora a acessibilidade."
                    className="rounded bg-slate-100 px-2 py-0.5 text-[0.7rem] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                  >
                    Boa pratica
                  </span>
                )}

                  {erro.ajuda_url && (
                    <a
                      href={erro.ajuda_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 underline underline-offset-2 hover:text-blue-900 dark:text-blue-400 dark:hover:text-blue-200"
                    >
                      <BookOpen size={13} aria-hidden="true" />
                      Ver a regra explicada
                    </a>
                  )}
              </div>

              <div className="flex flex-wrap gap-2">
                {chavesComMarca?.has(erro.chave) && (
                  <button
                    type="button"
                    onClick={() =>
                      aoSelecionar?.(erroSelecionado === erro.chave ? null : erro.chave)}
                    aria-pressed={erroSelecionado === erro.chave}
                    className={`inline-flex items-center justify-center gap-2 rounded-md border px-3 py-2 text-sm font-semibold transition ${
                      erroSelecionado === erro.chave
                        ? 'border-blue-600 bg-blue-600 text-white dark:border-blue-500 dark:bg-blue-600'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
                    }`}
                  >
                    <Crosshair size={16} aria-hidden="true" />
                    {erroSelecionado === erro.chave ? 'Destacado na foto' : 'Mostrar na foto'}
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => perguntarSobreErro(erro)}
                  className="inline-flex items-center justify-center gap-2 rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-sm font-semibold text-blue-800 transition hover:bg-blue-100 dark:border-blue-800 dark:bg-blue-950 dark:text-blue-300 dark:hover:bg-blue-900"
                >
                  <MessageCircle size={16} aria-hidden="true" />
                  Perguntar a IA
                </button>
              </div>
            </div>

            <div className="grid gap-4 p-4">
              <div className="rounded-md bg-slate-50 dark:bg-slate-800 p-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-950 dark:text-slate-50">
                  <Bot size={16} className="text-blue-700 dark:text-blue-400" aria-hidden="true" />
                  Diagnostico
                </div>
                <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-700 dark:text-slate-300">{erro.descricao}</p>
              </div>

              <div className="min-w-0 rounded-md border border-slate-200 dark:border-slate-700">
                <div className="flex items-center gap-2 border-b border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-sm font-semibold text-slate-950 dark:text-slate-50">
                  <Code2 size={16} className="text-blue-700 dark:text-blue-400" aria-hidden="true" />
                  Elemento afetado
                </div>
                {/*
                  tabIndex={0} nao e enfeite.

                  Este bloco tem altura maxima e rolagem propria, entao o
                  codigo longo fica cortado. Sem ser focavel, quem navega por
                  teclado nao consegue rolar ate o resto -- o conteudo existe
                  na tela e e inalcancavel.

                  Foi a unica violacao seria que a auditoria do AcessiLab nele
                  mesmo encontrou: `scrollable-region-focusable`, em 9
                  elementos da tela de relatorio.
                */}
                <pre
                  tabIndex={0}
                  role="group"
                  aria-label={`Codigo HTML do elemento com problema: ${erro.id}`}
                  className="max-h-40 max-w-full overflow-auto bg-slate-950 p-3 text-xs leading-5 text-slate-100 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-blue-400"
                >
                  <code>{erro.elemento_html}</code>
                </pre>
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}
