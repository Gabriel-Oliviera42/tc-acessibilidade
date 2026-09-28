# Para o servidor da faculdade

Este arquivo é a lista do que falta para o AcessiLab sair desta máquina e ir
para o servidor, na ordem, com os comandos prontos.

Escrito para ser lido na hora de fazer, não antes.

> **Nada aqui foi executado por mim.** Eu não entro no servidor da faculdade —
> todos os comandos abaixo são para você colar na sua sessão.

---

## Em uma frase

O código está pronto e verificado. Faltam **três coisas**, e uma delas tem de
ser feita **antes** de qualquer outra, senão não dá mais para fazer.

---

## ⚠️ Faça isto ANTES de tudo (e leva 30 segundos)

O servidor está rodando agora com um conjunto de bibliotecas que **funciona** —
foi ele que gerou os números dos seus artigos. Só que ninguém sabe quais
versões são: o `backend/requirements.txt` pede as bibliotecas sem dizer a
versão.

```
fastapi        ← qualquer versão
uvicorn        ← qualquer versão
playwright     ← qualquer versão
```

No dia em que o container for reconstruído, o `pip` vai baixar **a versão mais
nova de cada uma**. Pode dar tudo certo. Pode também quebrar, ou — pior — não
quebrar e mudar sutilmente o que a análise encontra. O Playwright e o AxeCore
decidem o que é violação de acessibilidade; versão diferente, contagem
diferente, e os números publicados no seu TCC deixam de bater com o sistema.

E o próximo passo deste guia é exatamente um `--build`, que reconstrói tudo.
**Depois dele, o conjunto atual está perdido.**

Então, antes de mais nada, com o servidor ainda no ar do jeito que está:

```bash
ssh gabriel_l@129.121.43.216 -p 22022
cd ~/tc-acessibilidade
docker compose exec backend pip freeze
```

Copie a saída inteira e me mande, ou cole no `backend/requirements.txt` no
lugar da lista atual. São umas 40 linhas no formato `nome==versão`.

Feito isso, o conjunto que funciona fica registrado para sempre, e qualquer
reconstrução daqui pra frente instala exatamente ele.

---

## O que falta, em ordem

### 1. Fixar as versões  ⬅ o de cima

Status: **pendente, depende de você**. É o único item que eu não consigo fazer
daqui, e o único que precisa ser feito antes do deploy.

### 2. Subir em modo de produção pela primeira vez

Status: **escrito, nunca executado**. Não há Docker nesta máquina, então os
arquivos de produção (`docker-compose.prod.yml`, `frontend/Dockerfile.prod`,
`nginx.prod.conf`) foram revisados linha a linha mas nunca rodaram.

Hoje o servidor está no ar em **modo de desenvolvimento**: o site é entregue
pelo servidor de testes do Vite, o backend recarrega a cada arquivo salvo, e a
pasta do projeto é espelhada para dentro do container — ou seja, qualquer
arquivo alterado na pasta muda o que está no ar, sem registro nenhum.

Trate o primeiro `up` de produção como um teste, **longe da data da
apresentação**. Se der errado, o passo "voltar atrás" no fim deste arquivo
devolve tudo em um comando.

### 3. Os três casos que só existem lá

Status: **impossível aqui**. Dependem da fila de verdade (Redis + trabalhador
separado), que não roda nesta máquina:

- fila com outras análises na frente
- site pesado demais para o servidor
- timeout numa análise longa

Os outros oito casos da lista de "Qualidade Esperada" do `AGENTS.md` são
conferidos automaticamente e passam — `scripts/conferir_casos_dificeis.py`.

---

## O dia do deploy, passo a passo

### Passo 0 — fixar as versões

Já explicado lá em cima. **Não pule.**

### Passo 1 — levar o código novo

São 24 commits que ainda não saíram desta máquina. Leia a seção
"Sobre o repositório ser público", mais abaixo, antes de enviar.

```bash
git push origin melhorias/painel-dividido
```

E no servidor:

```bash
cd ~/tc-acessibilidade
git fetch origin
git checkout melhorias/painel-dividido
git pull
```

### Passo 2 — conferir se o `.env` está lá

Este arquivo nunca vai pelo Git, de propósito: ele tem a chave da IA e a
conexão do banco. Se o servidor já está rodando, ele existe. Confira:

```bash
ls -l backend/.env
grep -c . backend/.env
```

Se não existir, crie a partir do modelo e preencha:

```bash
cp backend/.env.example backend/.env
nano backend/.env
```

Os dois valores que não podem ficar vazios são `GEMINI_API_KEY` e `MONGO_URI`.

### Passo 3 — subir em produção

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

O `--build` demora na primeira vez (baixa o Chromium do Playwright).

### Passo 4 — ver se levantou

```bash
docker compose ps
docker compose logs --tail=40 backend
docker compose logs --tail=40 worker
curl -s http://localhost:8081/health
```

O `/health` tem de responder com `"status": "ok"`. Se responder `503`, o Redis
ou o Mongo não subiram — olhe os logs deles:

```bash
docker compose logs --tail=40 redis
```

---

## Como conferir que deu certo

Pelo navegador, em `http://129.121.43.216:8081`:

1. **A análise funciona.** Analise `https://www.w3.org/WAI/` e veja o relatório
   aparecer com a lista de problemas.
2. **A foto do site aparece.** Abra a aba "Visual do site" à direita, arraste a
   barra do meio, feche um dos lados e abra de novo.
3. **O assistente está vivo.** O botão azul no canto tem um rosto; os olhos
   acompanham o mouse, ele fica contente ao abrir e se despede ao fechar.
4. **A marca gira.** Clique em "AcessiLab" no topo: o losango do "i" dá uma
   volta e o "Lab" acende.
5. **O modo escuro.** O botão da lua, no topo.
6. **A IA responde.** Clique em "Perguntar a IA" em qualquer problema.

E pela linha de comando, a prova que vale para a banca — o AcessiLab passando
na própria auditoria, agora contra o endereço público:

```bash
cd backend
.venv/Scripts/python.exe ../scripts/auditar_a_si_mesmo.py http://129.121.43.216:8081
```

(Este você roda **na sua máquina**, não no servidor.)

Hoje o resultado é **zero violações em seis telas, nos dois temas, mais seis
checagens de teclado e de movimento reduzido**. Se continuar assim rodando
contra o servidor, está valendo.

---

## Como voltar atrás

Se algo der errado em produção, volta para o modo de hoje com um comando:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml down
docker compose up -d
```

O segundo comando sobe de novo o modo de desenvolvimento, que é exatamente o
que está no ar hoje. Nada é perdido: o banco (MongoDB) e a fila (Redis) vivem
em volumes próprios, que os dois modos compartilham.

Se quiser voltar também o código:

```bash
git checkout main
docker compose up -d --build
```

---

## Sobre o repositório ser público

O repositório `Gabriel-Oliviera42/tc-acessibilidade` é **público**, e o arquivo
`contexto.md` — que já está lá desde junho — contém três linhas com o endereço
do servidor, a porta e o comando de SSH completo:

```
http://129.121.43.216:8081
ssh gabriel_l@129.121.43.216 -p 22022
```

**O que isso é e o que não é.** Não é uma senha nem uma chave: ninguém entra no
servidor só com isso. É informação de reconhecimento — quem tiver interesse
sabe onde bater e com que nome de usuário, e pode tentar adivinhar a senha.
Como já está público há uns três meses, tornar o repositório privado agora
**não desfaz** o que foi exposto; só evita daqui pra frente.

O que vale a pena fazer, em ordem de utilidade:

1. **Garantir que a senha da conta `gabriel_l` não seja fraca**, ou melhor,
   usar chave SSH em vez de senha. É a única medida que realmente protege.
2. **Avisar quem administra o servidor da faculdade.** Não é obrigação sua
   sozinho: se o servidor é da instituição, quem cuida dele deve saber.
3. **Decidir se o repositório continua público.** Um TCC em portfólio costuma
   fazer sentido público. Se você preferir fechar:

   ```bash
   gh repo edit Gabriel-Oliviera42/tc-acessibilidade --visibility private
   ```

   (Eu não rodo este comando: mudar a visibilidade é ajuste da sua conta.)

4. **Tirar as três linhas do `contexto.md`** daqui pra frente. O histórico do
   Git continua com elas, então isso é higiene, não conserto.

---

## Um endurecimento opcional, para depois da defesa

O `nginx.prod.conf` ja manda os cabecalhos de seguranca de praxe:
`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`,
`Permissions-Policy`, `server_tokens off` e um limite de 256 KB por requisicao.

Falta um: **`Content-Security-Policy`**. Ele diz ao navegador de onde o site
pode carregar script, estilo e imagem, e e a defesa mais forte que existe
contra injecao de codigo numa pagina.

**Nao coloquei**, de proposito. Uma CSP mal ajustada quebra o site inteiro em
silencio -- o navegador simplesmente para de carregar o que ela nao permitiu --
e nao ha Docker nesta maquina para eu testar a configuracao de producao antes
de te entregar. Enviar isso sem teste, perto da data da defesa, e risco sem
necessidade: nao ha nenhuma falha conhecida que ela esteja tapando hoje.

Quando houver tempo e calma, o caminho seguro e ligar primeiro em modo de
observacao, que avisa sem bloquear nada:

```nginx
add_header Content-Security-Policy-Report-Only "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'" always;
```

Abrir o site, usar tudo, olhar o console do navegador. So quando nao aparecer
nenhum aviso e que vale trocar `-Report-Only` pelo cabecalho de verdade.


## Coisas pequenas que ficaram anotadas

- **A marca é uma reconstrução.** O "AcessiLab" do cabeçalho é escrito com a
  fonte do próprio site, com o losango do "i" desenhado à parte. Se você tiver
  o arquivo original da marca em SVG, é só mandar: eu troco o conteúdo do
  `frontend/src/components/Marca.jsx` e a animação continua valendo igual.

- **O site não abre na rede da faculdade.** Pendência antiga, ainda em aberto.
  Minha suspeita continua sendo a porta `8081`, que é fora do comum e costuma
  ser bloqueada em rede institucional — provavelmente não é problema de código.
  Dá para confirmar em um minuto, de dentro da faculdade:

  ```bash
  curl -s -o /dev/null -w "%{http_code}\n" http://129.121.43.216:8081/health
  ```

  Se responder `000` (não conectou) mas o mesmo `curl` funcionar do celular na
  rede de dados, é bloqueio de porta na rede, não o site.
