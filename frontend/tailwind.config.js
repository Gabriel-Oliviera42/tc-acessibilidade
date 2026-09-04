/** @type {import('tailwindcss').Config} */
export default {
  // "class": o tema segue a classe `dark` no <html>, controlada pelo botao no
  // cabecalho. Com "media", quem manda seria so a preferencia do sistema e o
  // botao nao teria efeito -- aqui a preferencia decide apenas o padrao da
  // primeira visita.
  darkMode: 'class',

  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {},
  },
  plugins: [],
}