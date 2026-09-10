<#
    verificar.ps1 - prepara o ambiente local e roda todas as verificacoes.

    Este e o unico comando que voce precisa rodar antes de aprovar qualquer
    mudanca do PLANO_MELHORIAS.md.

    O que ele faz, em ordem:
      1. confere se Python e Node existem e estao numa versao aceitavel
      2. cria/atualiza o ambiente virtual do backend  (backend\.venv)
      3. instala as dependencias do backend
      4. roda os testes do backend  (pytest)
      5. instala as dependencias do frontend a partir do package-lock.json
      6. roda o eslint
      7. roda o build de producao do frontend  (vite build)

    E seguro rodar quantas vezes quiser: nao apaga nada seu e nao toca no
    servidor da faculdade.

    USO
      powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1

    OPCOES
      -PularInstalacao   nao reinstala dependencias (bem mais rapido em
                         execucoes seguidas, quando nada mudou)
#>

param(
    [switch]$PularInstalacao
)

# Nao usar $ErrorActionPreference = "Stop" aqui: programas externos como npm e
# pytest sinalizam falha pelo codigo de saida, e nao por excecao do PowerShell.
# Cada passo e conferido na mao logo abaixo.

$raiz     = Split-Path -Parent $PSScriptRoot
$backend  = Join-Path $raiz "backend"
$frontend = Join-Path $raiz "frontend"
$venvPy   = Join-Path $backend ".venv\Scripts\python.exe"

$falhas = New-Object System.Collections.ArrayList
$passos = New-Object System.Collections.ArrayList

function Escrever-Titulo($texto) {
    Write-Host ""
    Write-Host ("=" * 70) -ForegroundColor DarkGray
    Write-Host "  $texto" -ForegroundColor Cyan
    Write-Host ("=" * 70) -ForegroundColor DarkGray
}

function Registrar-Ok($nome) {
    [void]$passos.Add("OK    $nome")
    Write-Host "  [ok] $nome" -ForegroundColor Green
}

function Registrar-Falha($nome, $dica) {
    [void]$passos.Add("FALHA $nome")
    [void]$falhas.Add(@{ Nome = $nome; Dica = $dica })
    Write-Host "  [FALHOU] $nome" -ForegroundColor Red
}


# ---------------------------------------------------------------------------
# 1. Pre-requisitos
# ---------------------------------------------------------------------------
Escrever-Titulo "1/7  Conferindo o que precisa estar instalado"

$python = Get-Command python -ErrorAction SilentlyContinue
if ($null -eq $python) {
    Write-Host "  [FALHOU] Python nao encontrado no PATH." -ForegroundColor Red
    Write-Host "           Instale em https://www.python.org/downloads/ e" -ForegroundColor Yellow
    Write-Host "           marque 'Add python.exe to PATH' na primeira tela." -ForegroundColor Yellow
    exit 1
}
$versaoPython = (& python --version 2>&1) -join ""
Registrar-Ok "Python encontrado ($versaoPython)"

$node = Get-Command node -ErrorAction SilentlyContinue
if ($null -eq $node) {
    Write-Host "  [FALHOU] Node.js nao encontrado no PATH." -ForegroundColor Red
    Write-Host "           Instale em https://nodejs.org/ (versao LTS)." -ForegroundColor Yellow
    exit 1
}
$versaoNode = (& node --version 2>&1) -join ""
Registrar-Ok "Node.js encontrado ($versaoNode)"

if (-not (Test-Path (Join-Path $frontend "package-lock.json"))) {
    Write-Host "  [FALHOU] frontend\package-lock.json nao existe." -ForegroundColor Red
    Write-Host "           Voce esta na pasta certa do projeto?" -ForegroundColor Yellow
    exit 1
}
Registrar-Ok "Estrutura do projeto encontrada"


# ---------------------------------------------------------------------------
# 2. Ambiente virtual do backend
# ---------------------------------------------------------------------------
Escrever-Titulo "2/7  Ambiente virtual do backend"

if (Test-Path $venvPy) {
    Registrar-Ok "backend\.venv ja existe"
} else {
    Write-Host "  criando backend\.venv (primeira vez, pode demorar um pouco)..."
    & python -m venv (Join-Path $backend ".venv")
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) {
        Registrar-Falha "Criar backend\.venv" "Rode 'python -m venv backend\.venv' na mao para ver o erro completo."
        Write-Host ""
        Write-Host "Nao da para continuar sem o ambiente virtual." -ForegroundColor Red
        exit 1
    }
    Registrar-Ok "backend\.venv criado"
}


# ---------------------------------------------------------------------------
# 3. Dependencias do backend
# ---------------------------------------------------------------------------
Escrever-Titulo "3/7  Dependencias do backend"

if ($PularInstalacao) {
    Write-Host "  pulado (-PularInstalacao)" -ForegroundColor DarkGray
} else {
    Write-Host "  instalando... (silencioso; so aparece se der erro)"
    & $venvPy -m pip install --quiet --disable-pip-version-check --upgrade pip
    & $venvPy -m pip install --quiet --disable-pip-version-check `
        -r (Join-Path $backend "requirements.txt") `
        -r (Join-Path $backend "requirements-dev.txt")

    if ($LASTEXITCODE -ne 0) {
        Registrar-Falha "Instalar dependencias do backend" "Rode sem --quiet para ver o erro: backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt"
    } else {
        Registrar-Ok "Dependencias do backend instaladas"
    }
}


# ---------------------------------------------------------------------------
# 4. Testes do backend
# ---------------------------------------------------------------------------
Escrever-Titulo "4/7  Testes do backend (pytest)"

Push-Location $backend
& $venvPy -m pytest
$saidaPytest = $LASTEXITCODE
Pop-Location

if ($saidaPytest -ne 0) {
    Registrar-Falha "Testes do backend" "Leia a saida acima: o pytest diz o nome do teste e a linha exata."
} else {
    Registrar-Ok "Todos os testes do backend passaram"
}


# ---------------------------------------------------------------------------
# 5. Dependencias do frontend
# ---------------------------------------------------------------------------
Escrever-Titulo "5/7  Dependencias do frontend"

# O 'npm ci' APAGA a pasta node_modules antes de reinstalar. Se o servidor de
# desenvolvimento estiver rodando, ele esta com o esbuild.exe aberto, e o
# Windows nao deixa apagar um arquivo em uso: o npm morre no meio, com a pasta
# ja meio apagada, e os passos seguintes falham com 'vite nao e reconhecido'.
#
# O erro que o npm mostra nessa hora ("EPERM: operation not permitted") nao diz
# nada sobre o servidor. Entao conferimos antes e explicamos.
$servidorLigado = $null -ne (Get-NetTCPConnection -State Listen -LocalPort 5173 -ErrorAction SilentlyContinue)

if ($servidorLigado -and -not $PularInstalacao) {
    Write-Host "  O site esta rodando na porta 5173." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  O 'npm ci' precisa apagar a pasta node_modules, e nao consegue"
    Write-Host "  enquanto o servidor estiver usando os arquivos dela."
    Write-Host ""
    Write-Host "  Escolha um dos dois:" -ForegroundColor Yellow
    Write-Host "    1. Feche a janela do rodar_local.ps1 e rode este script de novo."
    Write-Host "    2. Rode assim, para pular a reinstalacao:" -ForegroundColor Gray
    Write-Host "       .\scripts\verificar.ps1 -PularInstalacao" -ForegroundColor Gray
    Registrar-Falha "npm ci" "O servidor de desenvolvimento (porta 5173) estava ligado. Feche-o, ou use -PularInstalacao."
} elseif ($PularInstalacao -and (Test-Path (Join-Path $frontend "node_modules"))) {
    Write-Host "  pulado (-PularInstalacao)" -ForegroundColor DarkGray
} else {
    Write-Host "  npm ci  (instala exatamente o que esta no package-lock.json)"
    Push-Location $frontend
    & npm ci --no-audit --no-fund
    $saidaNpm = $LASTEXITCODE
    Pop-Location

    if ($saidaNpm -ne 0) {
        Registrar-Falha "npm ci" "Se reclamar que o lock esta fora de sincronia, rode 'npm install' na pasta frontend e faca commit do package-lock.json."
    } else {
        Registrar-Ok "Dependencias do frontend instaladas"
    }
}


# ---------------------------------------------------------------------------
# 6. Lint do frontend
# ---------------------------------------------------------------------------
Escrever-Titulo "6/7  Lint do frontend (eslint)"

Push-Location $frontend
& npm run lint
$saidaLint = $LASTEXITCODE
Pop-Location

if ($saidaLint -ne 0) {
    Registrar-Falha "eslint" "A saida acima lista arquivo e linha de cada problema."
} else {
    Registrar-Ok "Lint limpo"
}


# ---------------------------------------------------------------------------
# 7. Build de producao do frontend
# ---------------------------------------------------------------------------
Escrever-Titulo "7/7  Build de producao do frontend (vite build)"

Write-Host "  Este passo e o que mais se parece com o que vai rodar no servidor:"
Write-Host "  se o build quebrar aqui, quebraria la tambem." -ForegroundColor DarkGray

Push-Location $frontend
& npm run build
$saidaBuild = $LASTEXITCODE
Pop-Location

if ($saidaBuild -ne 0) {
    Registrar-Falha "vite build" "Erro de build costuma ser import quebrado ou sintaxe invalida em algum .jsx."
} else {
    Registrar-Ok "Build de producao gerado sem erro"
}


# ---------------------------------------------------------------------------
# Resumo
# ---------------------------------------------------------------------------
Escrever-Titulo "RESUMO"

foreach ($p in $passos) {
    if ($p.StartsWith("OK")) {
        Write-Host "  $p" -ForegroundColor Green
    } else {
        Write-Host "  $p" -ForegroundColor Red
    }
}

Write-Host ""

if ($falhas.Count -eq 0) {
    Write-Host "  TUDO CERTO. Pode aprovar a mudanca." -ForegroundColor Green
    Write-Host ""
    Write-Host "  Lembrete: isto verifica codigo, nao verifica a aplicacao rodando" -ForegroundColor DarkGray
    Write-Host "  de ponta a ponta. Para isso e preciso Docker - ver o final do" -ForegroundColor DarkGray
    Write-Host "  arquivo COMO_TESTAR.md." -ForegroundColor DarkGray
    Write-Host ""
    exit 0
}

Write-Host "  $($falhas.Count) verificacao(oes) falharam:" -ForegroundColor Red
Write-Host ""
foreach ($f in $falhas) {
    Write-Host "   - $($f.Nome)" -ForegroundColor Red
    Write-Host "     $($f.Dica)" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "  NAO aprove a mudanca enquanto isso nao estiver resolvido." -ForegroundColor Red
Write-Host ""
exit 1
