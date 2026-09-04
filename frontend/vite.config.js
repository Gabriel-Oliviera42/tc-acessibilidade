import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],

  server: {
    // Em producao quem liga o site ao backend e o Nginx (ver nginx.conf):
    // ele recebe tudo na porta 8081 e encaminha /analisar e /chat para a API.
    //
    // Rodando na maquina do desenvolvedor sem Docker, nao existe Nginx. Sem
    // esta ponte, o site abriria normalmente mas toda analise falharia com
    // erro de conexao -- porque o pedido iria para o proprio Vite, na 5173,
    // que nao sabe o que fazer com ele.
    //
    // Isto vale SOMENTE para o servidor de desenvolvimento. O `vite build` nao
    // gera proxy nenhum, entao producao continua exatamente como esta.
    proxy: {
      '/analisar': 'http://127.0.0.1:8000',
      '/chat': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },

  // `npm run preview` serve os arquivos JA MONTADOS, do jeito que o servidor
  // vai servir. E a forma mais proxima de testar producao sem Docker: se algo
  // so quebra depois do empacotamento, aparece aqui e nao no `npm run dev`.
  //
  // Precisa da mesma ponte para a API, porque em producao quem faz isso e o
  // Nginx, que aqui nao existe.
  preview: {
    proxy: {
      '/analisar': 'http://127.0.0.1:8000',
      '/chat': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
})
