import { BookOpen, Bot, Code2, Crosshair, Layers3, MessageCircle, ShieldAlert } from 'lucide-react'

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

const severityOrder = {
  critical: 0,
  serious: 1,
  moderate: 2,
  minor: 3,
}

export default function IssueList({
  resultado,
  perguntarSobreErro,
  erroSelecionado,
  chavesComMarca,
  aoVerNaFoto,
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

  const errosOrdenados = [...resultado.erros].sort((a, b) => {
    const impactoA = severityOrder[a.impacto] ?? 99
    const impactoB = severityOrder[b.impacto] ?? 99

    if (impactoA !== impactoB) return impactoA - impactoB

    return String(a.id).localeCompare(String(b.id))
  })

  return (
    <section className="flex min-h-0 flex-col space-y-4">
      <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4">
        <div className="flex items-center gap-2 text-sm font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
          <ShieldAlert size={17} aria-hidden="true" />
          Problemas encontrados
        </div>
        <h2 className="mt-1 text-xl font-semibold text-slate-950 dark:text-slate-50">
          Lista de problemas ({resultado.total_erros})
        </h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600 dark:text-slate-400">
          Cada item e um elemento afetado, do mais grave para o menos grave, com o criterio
          WCAG correspondente. Onde houver "Ver na foto", da para localizar o elemento na
          imagem da pagina.
        </p>
      </div>

      <div className="max-h-[calc(100vh-26rem)] min-h-[26rem] space-y-3 overflow-y-auto pr-2">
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
            <div className="flex flex-col gap-3 border-b border-slate-100 dark:border-slate-800 p-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${
                      severityClasses[erro.impacto] || severityClasses.minor
                    }`}
                  >
                    {severityLabels[erro.impacto] || erro.impacto}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-600 dark:text-slate-400">
                    <Layers3 size={13} aria-hidden="true" />
                    {erro.id}
                  </span>
                </div>

                <h3 className="mt-3 text-lg font-semibold leading-7 text-slate-950 dark:text-slate-50">{erro.ajuda}</h3>

                {(erro.wcag?.length > 0 || erro.ajuda_url) && (
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {erro.wcag?.map((criterio) => (
                      <span
                        key={criterio}
                        className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 font-mono text-[0.7rem] uppercase tracking-wide text-slate-600 dark:text-slate-400"
                      >
                        {criterio}
                      </span>
                    ))}

                    {erro.ajuda_url && (
                      <a
                        href={erro.ajuda_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 dark:text-blue-400 underline underline-offset-2 hover:text-blue-900 dark:hover:text-blue-200"
                      >
                        <BookOpen size={13} aria-hidden="true" />
                        Ver a regra explicada
                      </a>
                    )}
                  </div>
                )}
              </div>

              <div className="flex shrink-0 flex-wrap items-start gap-2">
                {/*
                  Um botao de verdade, e nao um clique no cartao inteiro.
                  Article com onClick nao e alcancavel por teclado -- seria
                  criar uma barreira de acessibilidade dentro da ferramenta que
                  existe para encontrar barreiras de acessibilidade.
                */}
                {chavesComMarca?.has(erro.chave) && (
                  <button
                    type="button"
                    onClick={() => aoVerNaFoto?.(erro.chave)}
                    className="inline-flex items-center justify-center gap-2 rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 text-sm font-semibold text-slate-700 dark:text-slate-300 transition hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <Crosshair size={16} aria-hidden="true" />
                    Ver na foto
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => perguntarSobreErro(erro)}
                  className="inline-flex items-center justify-center gap-2 rounded-md border border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950 px-3 py-2 text-sm font-semibold text-blue-800 dark:text-blue-300 transition hover:bg-blue-100 dark:hover:bg-blue-900"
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
    </section>
  )
}
