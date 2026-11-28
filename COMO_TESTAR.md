# Como testar as melhorias no seu PC

Este arquivo existe para responder uma pergunta: **como ter certeza, antes de mandar para o
servidor da faculdade, de que a mudança não quebrou nada?**

---

## Como o trabalho é entregue

Nada é feito direto na `main`. Cada etapa do `PLANO_MELHORIAS.md` vira uma branch própria:

```text
main                                  <- sempre o que está funcionando
 └── melhorias/etapa-0-rede-de-seguranca
 └── melhorias/etapa-1-seguranca
 └── melhorias/etapa-2-estabilidade
     ...
```

O ciclo de cada etapa:

1. eu crio a branch e faço a mudança;
2. eu rodo as verificações e te digo exatamente o que mudou e o que verificar;
3. **você roda o comando de verificação no seu PC**;
4. só depois de você aprovar, a branch entra na `main`;
5. só depois disso o servidor recebe qualquer coisa.

Se algo der errado em qualquer ponto, `git checkout main` te devolve na hora à versão que
funcionava.

---

## Trabalhando pelo VS Code

O projeto vem configurado. Ao abrir a pasta, o VS Code sugere as extensões
necessárias — aceite, e o resto funciona sozinho.

**Rodar e depurar** (`Ctrl+Shift+D`, escolher na lista, `F5`):

| Opção | O que faz |
|-------|-----------|
| **AcessiLab completo (backend + site)** | sobe os dois juntos; é o do dia a dia |
| Backend (API, sem fila) | só o backend, com pontos de parada funcionando |
| Backend (recarrega ao salvar) | cômodo para escrever, ruim para depurar |
| Site (versão montada, como em produção) | para conferir se algo só quebra depois do empacotamento |
| Auditar o AcessiLab nele mesmo | roda a auditoria de acessibilidade |

Depurar quer dizer: clicar na margem esquerda de uma linha (aparece um ponto
vermelho), rodar, e o programa para ali para você ver o valor de cada variável.
É muito melhor do que espalhar `print` pelo código.

**Testes**: o ícone de tubo de ensaio na barra lateral lista os 217 testes. Dá
para rodar um só, ver quais falharam e clicar em "Debug Test" para parar dentro
do teste e investigar.

**Tarefas** (`Ctrl+Shift+P` → "Tasks: Run Task", ou `Ctrl+Shift+B` para a
padrão): verificar tudo, rodar os testes, abrir o AcessiLab, auditar
acessibilidade, conferir vulnerabilidades, gerar o PDF.

---

## Camada 1 — verificação de código (funciona hoje, sem instalar nada)

Um comando só, na raiz do projeto:

```bash
powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1
```

Ele prepara o ambiente sozinho e roda, em sequência: checagem de Python/Node → ambiente virtual
do backend → dependências → **217 testes do backend** → dependências do frontend → **eslint** →
**build de produção do frontend**.

No fim aparece `TUDO CERTO` ou a lista do que falhou, cada falha com uma dica do que fazer.
O código de saída é 0 quando passa e 1 quando falha.

Em execuções seguidas, quando nada de dependência mudou, dá para pular a parte lenta:

```bash
powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1 -PularInstalacao
```

> **Se o site estiver rodando, use `-PularInstalacao`** (ou pare o site com
> `scripts\parar_local.ps1`). O passo de dependências
> roda `npm ci`, que apaga a pasta `node_modules` antes de reinstalar — e o
> Windows não deixa apagar arquivo em uso. Com o `rodar_local.ps1` aberto, o
> `npm ci` morre no meio, com a pasta já meio apagada, e os passos seguintes
> falham dizendo que `vite` não existe. O script confere a porta 5173 e avisa
> antes de chegar nesse estado, mas o mais simples é fechar a janela do site ou
> passar `-PularInstalacao`.

**Para parar o site:**

```bash
powershell -ExecutionPolicy Bypass -File scripts\parar_local.ps1
```

Fechar as duas janelas que o `rodar_local.ps1` abriu resolve igual — mas só
enquanto elas estão à vista. Se você minimizou, ou se elas sobraram de uma
sessão anterior, a porta continua ocupada e a próxima tentativa de subir falha
dizendo que o endereço já está em uso, sem explicar o motivo. O script acha
quem está nas portas 8000 e 5173 e fecha.

**O que esta camada pega:** teste quebrado, import errado, erro de sintaxe, lint, build
quebrado, e qualquer mudança acidental nos valores congelados (timeout de 45s, recursos
bloqueados) ou no contrato entre backend e frontend.

**O que ela NÃO pega:** a aplicação rodando de verdade — fila, Redis, Playwright abrindo
Chromium, Nginx, os containers conversando entre si.

---

## Camada 2 — aplicação rodando de verdade (precisa de Docker)

Esta é a camada que responde "vai funcionar no servidor?", porque o servidor roda exatamente
o mesmo `docker-compose.yml`.

### Situação atual da sua máquina (verificado em 2026-09-02)

| Item | Estado |
|------|--------|
| Docker Desktop | **não instalado** |
| WSL | **quebrado** — `wsl --status` responde "Classe não registrada" |
| Virtualização na BIOS | ligada |
| Espaço livre em C: | 117 GB |
| CPUs lógicas | 12 |
| Memória RAM | **7,8 GB — é o ponto apertado** |
| `backend/.env` | **não existe** |

### Passo 1 — consertar o WSL

Num PowerShell **como Administrador**:

```bash
wsl --install
```

Reinicie o computador quando ele pedir. Depois confira:

```bash
wsl --status
```

Se continuar dando erro, o Docker Desktop também sabe funcionar com Hyper-V no lugar do WSL2 —
essa opção aparece durante a instalação dele.

### Passo 2 — limitar a memória do WSL antes de instalar o Docker

Com 7,8 GB de RAM total, o WSL2 pega metade por padrão e o resto do Windows sofre. Crie o
arquivo `C:\Users\gabri\.wslconfig` com:

```text
[wsl2]
memory=4GB
processors=4
swap=2GB
```

Isso não é frescura: o worker abre um Chromium por análise, e `--concurrency=2` significa
até dois Chromium ao mesmo tempo.

### Passo 3 — instalar o Docker Desktop

```bash
winget install --id Docker.DockerDesktop -e
```

Depois abra o Docker Desktop uma vez e espere ficar "Engine running".

### Passo 4 — criar o `backend/.env`

**Isso é obrigatório.** O `docker-compose.yml` aponta para `./backend/.env` e o Compose se
recusa a subir se o arquivo não existir. Hoje ele não existe na sua máquina.

```bash
copy backend\.env.example backend\.env
```

Boa notícia: **você pode deixar `MONGO_URI` e `GEMINI_API_KEY` vazias para testar localmente.**
O sistema foi feito para aguentar isso e os testes confirmam:

- análise de acessibilidade: **funciona normalmente** (é o núcleo do produto);
- histórico e cache: desligados, com aviso no log;
- chat com IA: responde uma mensagem de erro amigável em vez de quebrar.

Se quiser testar o chat também, aí sim precisa colocar sua chave do Gemini.

> Nunca faça commit do `backend/.env`. Ele está no `.gitignore`, mas vale saber por quê.

### Passo 5 — subir tudo

```bash
docker compose up --build
```

Espere as linhas de log do `worker` e do `backend` pararem de rolar. Abra:

```text
http://localhost:8081
```

É o mesmo endereço/porta do servidor da faculdade, servido pelo mesmo Nginx.

### Passo 6 — testar de ponta a ponta

Analise um site leve primeiro, para conferir o caminho feliz:

```text
https://example.com
```

Depois teste os casos ruins, que são o que o `AGENTS.md` manda cuidar:

| O que digitar | O que deve acontecer |
|---------------|----------------------|
| `example.com` (sem `https://`) | o frontend completa sozinho e analisa |
| `https://` | erro amigável de URL incompleta |
| `https://site-que-nao-existe-mesmo-123.com` | erro amigável, sem tela branca |
| um site pesado | ou completa, ou dá timeout com mensagem clara |

### Passo 7 — derrubar

```bash
docker compose down
```

---

## Enquanto o Docker não estiver pronto

A Camada 1 sozinha já cobre com segurança as etapas 0, 1, 3.2, 5 e 6 do plano — são mudanças
em código que os testes e o build conseguem verificar.

As etapas que **realmente precisam** da Camada 2 antes de ir para o servidor são:

- **Etapa 2** (estabilidade: limites de tempo do Celery, Redis fora do ar, fork do PyMongo) —
  são problemas que só aparecem com a fila rodando de verdade;
- **Etapa 4** (build de produção, Nginx) — muda a forma como a aplicação é servida.

Ou seja: dá para avançar bastante antes de precisar do Docker, mas não dá para fechar o plano
sem ele.

---

## Camada 3 — o modo de produção (o que vai para o servidor)

Existe agora uma configuração separada para produção. Ela **não substitui** a de
desenvolvimento: é um arquivo autônomo com os containers de produção e o volume
compartilhado de capturas.

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

O que muda: o site é entregue já montado e comprimido (em vez do servidor de
desenvolvimento do Vite), o código deixa de ser espelhado de fora para dentro do
container, o backend para de recarregar sozinho, e o Nginx ganha compressão,
cache e cabeçalhos de segurança.

**Como testar o modo de produção sem Docker**, na sua máquina:

```bash
cd frontend; npm run build; npm run preview -- --port 5173
```

O `preview` serve os arquivos já montados — é o mais perto de produção que dá
para chegar sem containers. Com o backend rodando na 8000, o site funciona
inteiro, e o `auditar_a_si_mesmo.py` também roda contra ele.

> **O que eu não consegui verificar:** os containers de produção em si — o
> `Dockerfile.prod`, o `nginx.prod.conf` e o `docker-compose.prod.yml` nunca
> foram executados, porque não há Docker nesta máquina. O que foi verificado é
> o conteúdo que eles servem: o `vite build` gera 3 arquivos, sem código-fonte
> legível, e o site montado passa nas telas da auditoria com zero
> violações. Trate o primeiro `up` de produção como um teste, e faça longe da
> data da apresentação.

---

## Comandos soltos, se precisar

```bash
cd backend; .venv\Scripts\python.exe -m pytest
```

```bash
cd backend; .venv\Scripts\python.exe -m pytest -v tests\test_validacao_url.py
```

```bash
cd frontend; npm run lint
```

```bash
cd frontend; npm run build
```

```bash
cd frontend; npm audit
```

**Auditar o AcessiLab nele mesmo** (com o site rodando):

```bash
cd backend; .venv\Scripts\python.exe ..\scripts\auditar_a_si_mesmo.py
```

Roda o AxeCore — a mesma biblioteca do produto — nas **seis telas** do site
(inicial, erro de campo, relatório com problemas, painel do site aberto, painel
com um problema destacado, chat aberto), **nos dois temas** (claro e escuro), e
depois testa com teclado o que
o AxeCore não alcança: se o link "pular para o conteúdo" aparece ao receber
foco, se o Enter leva ao conteúdo, se abrir o chat move o foco para o campo e
se `Esc` devolve o foco ao botão.

Hoje o resultado é **zero violações e zero falhas de teclado, nos dois temas**.
Esse número é um resultado citável na defesa — e este comando é como você
confere que ele continua verdadeiro.

> Testar os dois temas não é exagero: no modo escuro cada cor precisa de um par
> novo, e é ali que erro de contraste aparece. Ao implementar o modo escuro,
> dois textos ficaram invisíveis (quase pretos sobre fundo quase preto) sem que
> nada quebrasse no modo claro.

> Por que não dá para pedir ao próprio AcessiLab que analise `localhost`: a
> proteção contra SSRF da Etapa 1 recusa endereços internos, e faz isso certo.
> No servidor, onde o endereço é público, a análise pelo próprio produto
> funciona normalmente.

**Conferir os casos ruins de uso** (com o site rodando):

```bash
cd backend; .venv\Scripts\python.exe ..\scripts\conferir_casos_dificeis.py
```

Percorre, pela interface, a lista de "Qualidade Esperada" que você escreveu no
`AGENTS.md` — campo vazio, URL sem `http://`, URL incompleta, esquema inválido,
endereço de rede interna, porta que não é de site, site inexistente e IA sem
chave. Para cada um confere três coisas: apareceu mensagem na tela (e não tela
branca nem bolinha eterna), a mensagem não usa jargão técnico, e a interface
não travou.

> Se o limite de uso disparar no meio, o script avisa quais casos **não** foram
> testados em vez de marcá-los como aprovados. Um teste que passa sem ter
> testado nada é pior do que um que falha. Para zerar, reinicie o backend.

Três itens dessa lista só dá para conferir no servidor da faculdade, porque
dependem da fila de verdade: fila com outras análises na frente, site pesado
demais, e timeout numa análise longa.

Regerar o PDF de `ENTENDA_AS_MELHORIAS.html` depois de editar o documento:

```bash
cd backend; .venv\Scripts\python.exe ..\scripts\gerar_pdf.py
```

> Na primeira vez, esse comando precisa do Chromium do Playwright:
> `cd backend; .venv\Scripts\python.exe -m playwright install chromium`

> Observação de Windows: no PowerShell use `;` para separar comandos. O `&&` do Linux **não
> funciona** no PowerShell 5.1 e dá erro de sintaxe.
