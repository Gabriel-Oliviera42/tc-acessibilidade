import { Download, Moon, Settings, Sun } from 'lucide-react'

import Marca from './Marca'

export default function AppHeader({ onSoon, escuro, alternarTema }) {
  return (
    <header className="border-b border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900/95">
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6">
        {/*
          A marca substituiu o quadradinho "AL" com o nome escrito ao lado.
          Eram duas coisas dizendo a mesma coisa; agora e uma so, com o pingo
          do "i" no lugar do ponto -- e que gira ao ser clicado.
        */}
        <div>
          <Marca />
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">Auditoria de acessibilidade com IA</p>
        </div>

        <nav className="flex items-center gap-2">
          {/*
            aria-pressed diz ao leitor de tela se o modo escuro esta ligado ou
            desligado. Sem ele, o botao seria anunciado so como "Modo escuro",
            sem dizer em que estado esta -- e a pessoa nao saberia o que o
            clique vai fazer.
          */}
          <button
            type="button"
            onClick={alternarTema}
            aria-pressed={escuro}
            title={escuro ? 'Voltar ao modo claro' : 'Usar o modo escuro'}
            className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300 transition hover:border-slate-400 dark:hover:border-slate-500 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            {escuro
              ? <Sun size={17} aria-hidden="true" />
              : <Moon size={17} aria-hidden="true" />}
            <span className="sr-only">
              {escuro ? 'Modo escuro ligado' : 'Modo escuro desligado'}
            </span>
          </button>

          <button
            type="button"
            onClick={() => onSoon('Configuracoes')}
            className="inline-flex items-center gap-2 rounded-md border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 text-sm font-medium text-slate-700 dark:text-slate-300 transition hover:border-slate-400 dark:hover:border-slate-500 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Settings size={16} aria-hidden="true" />
            Configuracoes
          </button>
          <button
            type="button"
            onClick={() => onSoon('Baixar app')}
            className="inline-flex items-center gap-2 rounded-md bg-slate-950 px-3 py-2 text-sm font-medium text-white transition hover:bg-slate-800"
          >
            <Download size={16} aria-hidden="true" />
            App em breve
          </button>
        </nav>
      </div>
    </header>
  )
}
