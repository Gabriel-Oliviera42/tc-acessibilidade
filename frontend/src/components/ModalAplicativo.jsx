import { useEffect, useRef } from 'react'
import { Download, ExternalLink, Laptop, ShieldAlert, X } from 'lucide-react'

// Link fixo para o ultimo lancamento no GitHub Releases.
//
// O .zip tem ~190 MB (por causa do Chromium embutido) e por isso nao fica no
// repositorio Git. Apontar para `releases/latest/download/...` garante que
// novas versoes do aplicativo atualizem o download sem mexer no site.
//
// Pode ser trocado em tempo de build via VITE_APP_DOWNLOAD_URL (por exemplo,
// caso o projeto passe a servir o arquivo pelo proprio Nginx).
const URL_DOWNLOAD_APP =
  import.meta.env.VITE_APP_DOWNLOAD_URL ||
  'https://github.com/Gabriel-Oliviera42/tc-acessibilidade/releases/latest/download/AcessiLab-Windows.zip'

const URL_PAGINA_LANCAMENTOS =
  'https://github.com/Gabriel-Oliviera42/tc-acessibilidade/releases/latest'

export default function ModalAplicativo({ aberto, aoFechar, botaoRetornoRef }) {
  const linkDownloadRef = useRef(null)
  const estavaAbertoRef = useRef(false)

  // Move o foco para dentro da janela ao abrir, e devolve ao botao do
  // cabecalho ao fechar. Sem isso, quem navega por teclado fica perdido atras
  // do fundo escurecido.
  useEffect(() => {
    if (aberto) {
      estavaAbertoRef.current = true
      linkDownloadRef.current?.focus()
    } else if (estavaAbertoRef.current) {
      estavaAbertoRef.current = false
      botaoRetornoRef?.current?.focus({ preventScroll: true })
    }
  }, [aberto, botaoRetornoRef])

  // Esc fecha a janela e trava a rolagem da pagina enquanto ela esta aberta.
  useEffect(() => {
    if (!aberto) return undefined

    const anterior = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    const aoTeclar = (evento) => {
      if (evento.key === 'Escape') aoFechar()
    }

    window.addEventListener('keydown', aoTeclar)
    return () => {
      document.body.style.overflow = anterior
      window.removeEventListener('keydown', aoTeclar)
    }
  }, [aberto, aoFechar])

  if (!aberto) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-[1px]"
      onClick={(evento) => {
        if (evento.target === evento.currentTarget) aoFechar()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-modal-aplicativo"
        className="caixa-entra w-full max-w-lg overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-slate-900"
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4 dark:border-slate-700">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-700 text-white">
              <Laptop size={20} aria-hidden="true" />
            </div>
            <div>
              {/* h2 e nao h3: preserva a hierarquia direta abaixo do h1 da pagina. */}
              <h2
                id="titulo-modal-aplicativo"
                className="text-base font-semibold leading-tight text-slate-950 dark:text-slate-50"
              >
                AcessiLab para Windows
              </h2>
              <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                Versao desktop portatil · Windows 10 e 11 (64 bits)
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={aoFechar}
            aria-label="Fechar janela de download do aplicativo"
            className="rounded-md p-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-950 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-50"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-4 px-5 py-4 text-sm text-slate-700 dark:text-slate-200">
          <p className="leading-6">
            O site publico analisa apenas paginas ja publicadas na internet. Com o
            aplicativo, voce testa os seus proprios projetos ainda no computador,
            antes de publicar.
          </p>

          <ul className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs leading-5 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
            <li>
              <strong className="font-semibold text-slate-950 dark:text-slate-50">
                Sites em desenvolvimento:
              </strong>{' '}
              analisa{' '}
              <code className="rounded bg-slate-200 px-1 py-0.5 font-mono text-[0.75rem] text-slate-900 dark:bg-slate-700 dark:text-slate-100">
                http://localhost:5500
              </code>
              , rede local e arquivos{' '}
              <code className="rounded bg-slate-200 px-1 py-0.5 font-mono text-[0.75rem] text-slate-900 dark:bg-slate-700 dark:text-slate-100">
                .html
              </code>{' '}
              do seu computador.
            </li>
            <li>
              <strong className="font-semibold text-slate-950 dark:text-slate-50">
                Sem instalacao:
              </strong>{' '}
              basta extrair o arquivo{' '}
              <code className="rounded bg-slate-200 px-1 py-0.5 font-mono text-[0.75rem] text-slate-900 dark:bg-slate-700 dark:text-slate-100">
                .zip
              </code>{' '}
              e abrir{' '}
              <code className="rounded bg-slate-200 px-1 py-0.5 font-mono text-[0.75rem] text-slate-900 dark:bg-slate-700 dark:text-slate-100">
                AcessiLab.exe
              </code>
              . Nao precisa de Python, Node nem Docker.
            </li>
            <li>
              <strong className="font-semibold text-slate-950 dark:text-slate-50">
                Assistente de IA incluido:
              </strong>{' '}
              a analise roda localmente (mesmo offline) e o chat usa o servidor do
              AcessiLab quando houver internet.
            </li>
          </ul>

          {/*
            Aviso obrigatorio (PLANO_MELHORIAS.md, Etapa 8.3): sem certificado
            digital pago, o SmartScreen exibe um alerta na primeira execucao.
            Avisar antes evita que estudantes ou avaliadores achem que e defeito.
          */}
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs leading-5 text-amber-950 dark:border-amber-600 dark:bg-slate-800 dark:text-amber-100">
            <ShieldAlert
              size={16}
              className="mt-0.5 shrink-0 text-amber-700 dark:text-amber-300"
              aria-hidden="true"
            />
            <p>
              <strong className="font-semibold">Primeira abertura no Windows:</strong>{' '}
              por ser um projeto academico sem assinatura digital comercial, o Windows
              pode mostrar &ldquo;O Windows protegeu o computador&rdquo;. Clique em{' '}
              <strong className="font-semibold">Mais informacoes</strong> e depois em{' '}
              <strong className="font-semibold">Executar assim mesmo</strong>.
            </p>
          </div>
        </div>

        <div className="flex flex-col-reverse gap-2.5 border-t border-slate-200 bg-slate-50 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between dark:border-slate-700 dark:bg-slate-900">
          <a
            href={URL_PAGINA_LANCAMENTOS}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center justify-center gap-1.5 rounded-md px-2 py-2 text-xs font-medium text-blue-700 transition hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 dark:text-blue-300"
          >
            Ver pagina no GitHub
            <ExternalLink size={13} aria-hidden="true" />
          </a>

          <a
            ref={linkDownloadRef}
            href={URL_DOWNLOAD_APP}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900"
          >
            <Download size={16} aria-hidden="true" />
            Baixar para Windows (.zip · ~190 MB)
          </a>
        </div>
      </div>
    </div>
  )
}
