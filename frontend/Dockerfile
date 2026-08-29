FROM node:24-slim

WORKDIR /app

# Copia os arquivos de dependências (inclui o package-lock.json)
COPY package*.json ./

# "npm ci" instala EXATAMENTE as versões travadas no package-lock.json.
#
# Antes aqui era "npm install", que pode resolver versões mais novas dentro das
# faixas "^" do package.json e reescrever o lock. Na prática isso significava
# que dois "docker compose build" em dias diferentes podiam gerar imagens com
# bibliotecas diferentes — inclusive na véspera da apresentação.
#
# Para atualizar uma dependência de propósito: rode "npm install <pacote>" na
# sua máquina, confira, e faça commit do package-lock.json alterado.
RUN npm ci

# Copia o resto dos arquivos
COPY . .

# Expõe a porta que o Vite usa
EXPOSE 5173

# Comando para rodar o modo de desenvolvimento com acesso externo
CMD ["npm", "run", "dev", "--", "--host"]