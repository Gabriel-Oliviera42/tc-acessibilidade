const items = [
  {
    key: 'critical',
    label: 'Criticos',
    description: 'Corrigir primeiro',
    bar: 'bg-red-600',
    card: 'border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950 text-red-950 dark:text-red-100',
    value: 'text-red-700 dark:text-red-300',
  },
  {
    key: 'serious',
    label: 'Serios',
    description: 'Alta prioridade',
    bar: 'bg-orange-500',
    card: 'border-orange-200 dark:border-orange-900 bg-orange-50 dark:bg-orange-950 text-orange-950 dark:text-orange-100',
    value: 'text-orange-700 dark:text-orange-300',
  },
  {
    key: 'moderate',
    label: 'Moderados',
    description: 'Revisar depois',
    bar: 'bg-amber-400',
    card: 'border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950 text-amber-950 dark:text-amber-100',
    value: 'text-amber-700 dark:text-amber-300',
  },
  {
    key: 'minor',
    label: 'Menores',
    description: 'Baixo impacto',
    bar: 'bg-cyan-600',
    card: 'border-cyan-200 dark:border-cyan-900 bg-cyan-50 dark:bg-cyan-950 text-cyan-950 dark:text-cyan-100',
    value: 'text-cyan-700 dark:text-cyan-300',
  },
]

export default function AnalysisSummary({ resultado, contagem }) {
  if (!resultado) return null

  const total = resultado.total_erros || 0

  return (
    <section className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <p className="text-sm font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Relatorio</p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-950 dark:text-slate-50">{resultado.titulo || 'Site analisado'}</h1>
          <a
            href={resultado.url}
            target="_blank"
            rel="noreferrer"
            className="mt-2 inline-block break-all text-sm font-medium text-blue-700 dark:text-blue-400 underline-offset-4 hover:underline"
          >
            {resultado.url}
          </a>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3 lg:min-w-36">
          <p className="text-sm text-slate-500 dark:text-slate-400">Total de elementos</p>
          <p className="mt-1 text-3xl font-semibold text-slate-950 dark:text-slate-50">{total}</p>
        </div>
      </div>

      <div className="mt-5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        <div className="flex h-2 w-full">
          {items.map((item) => {
            const value = contagem[item.key] || 0
            const width = total > 0 ? `${(value / total) * 100}%` : '0%'

            return (
              <div
                key={item.key}
                className={item.bar}
                style={{ width }}
                aria-hidden="true"
              />
            )
          })}
        </div>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {items.map((item) => (
          <div key={item.key} className={`rounded-lg border p-4 ${item.card}`}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm font-semibold">{item.label}</p>
                <p className="mt-1 text-xs opacity-75">{item.description}</p>
              </div>
              <p className={`text-3xl font-semibold ${item.value}`}>{contagem[item.key]}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
