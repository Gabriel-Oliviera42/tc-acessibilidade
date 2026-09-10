<#
    rodar_local.ps1 - abre o AcessiLab na sua maquina, sem Docker.

    Sobe duas coisas em janelas separadas:
      - o backend (API), na porta 8000
      - o site, na porta 5173

    E abre o navegador em http://localhost:5173.

    COMO ISSO FUNCIONA SEM REDIS
    ----------------------------
    Em producao existe uma fila: a API recebe o pedido, devolve uma senha na
    hora, e um trabalhador separado faz a analise. A fila usa Redis, que nao
    roda no Windows sem Docker.

    Aqui a variavel EXECUTAR_SEM_FILA=1 faz a analise rodar na hora, dentro da
    propria API. A analise executada e exatamente a mesma; o que muda e que o
    site espera ela terminar em vez de acompanhar a fila.

    Ou seja: da para testar tudo, menos o comportamento da fila em si.

    USO
      powershell -ExecutionPolicy Bypass -File scripts\rodar_local.ps1

    OPCOES
      -ComIA          usa a chave do Gemini do backend\.env (se existir),
                      para testar tambem o chat
      -Porta <n>      troca a porta do site (padrao 5173)

    PARA PARAR
      Feche as duas janelas que abrirem, ou rode:
      powershell -ExecutionPolicy Bypass -File scripts\parar_local.ps1
#>

param(
    [switch]$ComIA,
    [int]$Porta = 5173
)

$raiz     = Split-Path -Parent $PSScriptRoot
$backend  = Join-Path $raiz "backend"
$frontend = Join-Path $raiz "frontend"
$venvPy   = Join-Path $backend ".venv\Scripts\python.exe"

function Falhar($mensagem, $comoResolver) {
    Write-Host ""
    Write-Host "  [FALHOU] $mensagem" -ForegroundColor Red
    Write-Host "           $comoResolver" -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

Write-Host ""
Write-Host "  Preparando o AcessiLab para rodar na sua maquina..." -ForegroundColor Cyan
Write-Host ""

# ---------------------------------------------------------------------------
# Pre-requisitos
# ---------------------------------------------------------------------------
if (-not (Test-Path $venvPy)) {
    Falhar "O ambiente do backend nao existe." `
           "Rode antes: powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1"
}

if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Falhar "As dependencias do site nao estao instaladas." `
           "Rode antes: powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1"
}

# O Chromium so e baixado uma vez, e sem ele nenhuma analise roda.
$temChromium = $false
try {
    & $venvPy -c "from playwright.sync_api import sync_playwright;
with sync_playwright() as p:
    b = p.chromium.launch(); b.close()" 2>$null
    if ($LASTEXITCODE -eq 0) { $temChromium = $true }
} catch { }

if (-not $temChromium) {
    Write-Host "  O navegador usado nas analises ainda nao foi baixado."
    Write-Host "  Baixando agora (~150 MB, so nesta primeira vez)..." -ForegroundColor Yellow
    & $venvPy -m playwright install chromium
    if ($LASTEXITCODE -ne 0) {
        Falhar "Nao consegui baixar o navegador." `
               "Confira sua internet e rode: backend\.venv\Scripts\python.exe -m playwright install chromium"
    }
}
Write-Host "  [ok] navegador de analise pronto" -ForegroundColor Green

# ---------------------------------------------------------------------------
# Chave da IA (opcional)
# ---------------------------------------------------------------------------
$chaveIA = ""
$arquivoEnv = Join-Path $backend ".env"

if ($ComIA) {
    if (Test-Path $arquivoEnv) {
        foreach ($linha in Get-Content $arquivoEnv) {
            if ($linha -match '^\s*GEMINI_API_KEY\s*=\s*(.+)\s*$') {
                $chaveIA = $Matches[1].Trim()
            }
        }
    }

    if ($chaveIA) {
        Write-Host "  [ok] chave do Gemini encontrada: o chat vai funcionar" -ForegroundColor Green
    } else {
        Write-Host "  [aviso] nao achei GEMINI_API_KEY em backend\.env" -ForegroundColor Yellow
        Write-Host "          o chat vai responder com mensagem de erro amigavel" -ForegroundColor DarkGray
    }
} else {
    Write-Host "  [info] rodando sem IA (use -ComIA para ligar o chat)" -ForegroundColor DarkGray
}

# ---------------------------------------------------------------------------
# Libera as portas, se sobrou algo de uma execucao anterior
# ---------------------------------------------------------------------------
foreach ($p in @(8000, $Porta)) {
    $usos = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    foreach ($u in $usos) {
        Write-Host "  liberando a porta $p (processo $($u.OwningProcess))" -ForegroundColor DarkGray
        Stop-Process -Id $u.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}

# ---------------------------------------------------------------------------
# Sobe o backend
# ---------------------------------------------------------------------------
$origensCors = "http://localhost:$Porta,http://127.0.0.1:$Porta"

$comandoBackend = @"
`$env:EXECUTAR_SEM_FILA = '1'
`$env:CORS_ORIGINS = '$origensCors'
`$env:GEMINI_API_KEY = '$chaveIA'
`$env:PYTHONUNBUFFERED = '1'
Set-Location '$backend'
Write-Host 'BACKEND do AcessiLab - feche esta janela para parar' -ForegroundColor Cyan
& '$venvPy' -m uvicorn main:app --host 127.0.0.1 --port 8000
"@

Start-Process powershell -ArgumentList "-NoExit", "-Command", $comandoBackend

# ---------------------------------------------------------------------------
# Sobe o site
# ---------------------------------------------------------------------------
$comandoFrontend = @"
Set-Location '$frontend'
Write-Host 'SITE do AcessiLab - feche esta janela para parar' -ForegroundColor Cyan
npm run dev -- --host 127.0.0.1 --port $Porta
"@

Start-Process powershell -ArgumentList "-NoExit", "-Command", $comandoFrontend

# ---------------------------------------------------------------------------
# Espera os dois responderem antes de abrir o navegador
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "  Esperando os dois servidores subirem..." -ForegroundColor Cyan

$backendOk  = $false
$frontendOk = $false

foreach ($tentativa in 1..40) {
    Start-Sleep -Milliseconds 750

    if (-not $backendOk) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200) { $backendOk = $true; Write-Host "  [ok] backend no ar" -ForegroundColor Green }
        } catch { }
    }

    if (-not $frontendOk) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Porta/" -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200) { $frontendOk = $true; Write-Host "  [ok] site no ar" -ForegroundColor Green }
        } catch { }
    }

    if ($backendOk -and $frontendOk) { break }
}

Write-Host ""

if (-not ($backendOk -and $frontendOk)) {
    Write-Host "  Algo nao subiu no tempo esperado." -ForegroundColor Red
    Write-Host "  Olhe as duas janelas que abriram: a mensagem de erro esta la." -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

Start-Process "http://localhost:$Porta"

Write-Host "  ===================================================" -ForegroundColor Green
Write-Host "   AcessiLab rodando em  http://localhost:$Porta" -ForegroundColor Green
Write-Host "  ===================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  O que vale a pena testar:" -ForegroundColor Cyan
Write-Host "    https://www.w3.org/WAI/      site publico, deve funcionar"
Write-Host "    http://192.168.0.1           rede interna, deve ser recusado"
Write-Host "    https://naoexiste-123.com    site inexistente, mensagem clara"
Write-Host "    analisar 11 vezes seguidas   deve barrar na 11a, com aviso"
Write-Host ""
Write-Host "  Para parar: feche as duas janelas, ou rode" -ForegroundColor DarkGray
Write-Host "    powershell -ExecutionPolicy Bypass -File scripts\parar_local.ps1" -ForegroundColor DarkGray
Write-Host ""
