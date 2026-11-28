import { AlertCircle, Search } from 'lucide-react'

export default function UrlAnalyzerForm({
  url,
  setUrl,
  analisarSite,
  carregando,
  compact = false,
  erroDeCampo = '',
  limparErroDeCampo,
  ehAplicativo = false,
}) {
  const idCampo = compact ? 'url-analise-compacta' : 'url-analise'
  const idErro = `${idCampo}-erro`
  const temErro = Boolean(erroDeCampo)

  return (
    <div className={compact ? 'w-full' : 'mx-auto w-full max-w-3xl'}>
      <form
        className="flex w-full flex-col gap-3 sm:flex-row"
        onSubmit={(event) => {
          event.preventDefault()
          analisarSite()
        }}
        noValidate
      >
        <label className="sr-only" htmlFor={idCampo}>
          URL do site
        </label>
        <input
          id={idCampo}
          type="text"
          value={url}
          onChange={(event) => {
            setUrl(event.target.value)
            if (temErro) limparErroDeCampo?.()
          }}
          placeholder={
            ehAplicativo
              ? 'https://exemplo.com, http://localhost:5500 ou C:\\site\\index.html'
              : 'https://exemplo.com'
          }
          // Sem estes dois, quem usa leitor de tela ouve o campo sem saber que
          // ele esta com problema nem qual e o problema. O `alert()` que havia
          // aqui antes tambem nao resolvia: ele nem sequer aponta para o campo.
          aria-invalid={temErro}
          aria-describedby={temErro ? idErro : undefined}
          className={`min-h-12 flex-1 rounded-lg border bg-white dark:bg-slate-900 px-4 text-base text-slate-950 dark:text-slate-50 outline-none transition placeholder:text-slate-400 focus:ring-4 ${
            temErro
              ? 'border-red-500 dark:border-red-500 focus:border-red-600 focus:ring-red-100 dark:focus:ring-red-900'
              : 'border-slate-300 dark:border-slate-600 focus:border-blue-600 focus:ring-blue-100'
          }`}
        />
        <button
          type="submit"
          disabled={carregando}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 text-base font-semibold text-white transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-300"
        >
          <Search size={18} aria-hidden="true" />
          {carregando ? 'Analisando...' : 'Analisar'}
        </button>
      </form>

      {temErro && (
        <p
          id={idErro}
          // "assertive" porque e resposta direta a uma acao do usuario: ele
          // acabou de clicar e precisa saber agora por que nada aconteceu.
          aria-live="assertive"
          className="mt-2 flex items-center gap-1.5 text-left text-sm font-medium text-red-700 dark:text-red-300"
        >
          <AlertCircle size={15} aria-hidden="true" />
          {erroDeCampo}
        </p>
      )}
    </div>
  )
}
