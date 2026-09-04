export default function AnalysisStatus({ statusAnalise, erroBackend }) {
  if (!statusAnalise && !erroBackend) return null

  return (
    <section
      className={`rounded-lg border px-4 py-3 ${
        erroBackend
          ? 'border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950 text-red-900 dark:text-red-200'
          : 'border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950 text-blue-950 dark:text-blue-100'
      }`}
      aria-live="polite"
    >
      <p className="text-sm font-semibold">{erroBackend ? 'Analise interrompida' : 'Status da analise'}</p>
      <p className="mt-1 text-sm leading-6">{erroBackend || statusAnalise}</p>
    </section>
  )
}
