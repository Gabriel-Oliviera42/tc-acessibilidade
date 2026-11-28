<#
    montar_aplicativo.ps1 - monta o AcessiLab para Windows, do zero ao .zip.

    O QUE ELE FAZ, NA ORDEM
      1. prepara um Python 3.11 so para o aplicativo (desktop\.venv) - a mesma
         versao do servidor - com as bibliotecas do backend
      2. monta a tela (npm run build)
      3. baixa o Chromium que vai dentro do pacote (so na primeira vez)
      4. empacota tudo com o PyInstaller, em desktop\dist\AcessiLab\
      5. confere que nenhum arquivo de segredo foi junto
      6. roda o autoteste do proprio .exe montado (analisa um .html local e um
         site em localhost, de verdade)
      7. compacta em desktop\dist\AcessiLab-Windows.zip, que e o que vai para
         o download

    USO
      powershell -ExecutionPolicy Bypass -File desktop\montar_aplicativo.ps1

    Leva uns 3 minutos (a primeira vez, mais: baixa o Python das bibliotecas
    e uns 150 MB do Chromium).
#>

$ErrorActionPreference = "Stop"

$raiz     = Split-Path -Parent $PSScriptRoot
$desktop  = Join-Path $raiz "desktop"
$frontend = Join-Path $raiz "frontend"
$venvPy   = Join-Path $desktop ".venv\Scripts\python.exe"
$dist     = Join-Path $desktop "dist"
$pacote   = Join-Path $dist "AcessiLab"
$zip      = Join-Path $dist "AcessiLab-Windows.zip"
$navegadores = Join-Path $desktop "build\navegadores"

function Etapa($texto) { Write-Host ""; Write-Host "  $texto" -ForegroundColor Cyan }
function Ok($texto)    { Write-Host "  [ok] $texto" -ForegroundColor Green }
function Falhar($mensagem, $comoResolver) {
    Write-Host ""
    Write-Host "  [FALHOU] $mensagem" -ForegroundColor Red
    if ($comoResolver) { Write-Host "           $comoResolver" -ForegroundColor Yellow }
    Write-Host ""
    exit 1
}

# -----------------------------------------------------------------------------
Etapa "1/7  Python do aplicativo"
# -----------------------------------------------------------------------------
# 3.11 porque e o do servidor (backend\Dockerfile usa python:3.11-slim). O
# aplicativo tem de analisar como o servidor analisa.
if (-not (Test-Path $venvPy)) {
    & py -3.11 -m venv (Join-Path $desktop ".venv")
    if ($LASTEXITCODE -ne 0) {
        Falhar "Nao consegui criar o ambiente com Python 3.11." `
               "Confira com: py -0  (o 3.11 precisa aparecer na lista)"
    }
}

& $venvPy -m pip install --quiet --disable-pip-version-check -r (Join-Path $desktop "requirements-aplicativo.txt")
if ($LASTEXITCODE -ne 0) { Falhar "Nao consegui instalar as bibliotecas." "Rode o comando acima sem --quiet para ver o erro." }
Ok "bibliotecas instaladas"

# -----------------------------------------------------------------------------
Etapa "2/7  Tela (npm run build)"
# -----------------------------------------------------------------------------
Push-Location $frontend
try {
    if (-not (Test-Path "node_modules")) { & npm ci --no-audit --no-fund | Out-Null }
    & npm run build | Out-Null
    if ($LASTEXITCODE -ne 0) { Falhar "O build da tela falhou." "Rode 'npm run build' dentro de frontend para ver o erro." }
} finally { Pop-Location }
Ok "tela montada em frontend\dist"

# -----------------------------------------------------------------------------
Etapa "3/7  Chromium das analises"
# -----------------------------------------------------------------------------
# Baixado numa pasta propria, e nao na do Playwright desta maquina: e
# exatamente esta pasta que vai dentro do pacote. "--only-shell" porque a
# analise usa o Chromium sem janela.
$env:PLAYWRIGHT_BROWSERS_PATH = $navegadores
& $venvPy -m playwright install chromium --only-shell
if ($LASTEXITCODE -ne 0) { Falhar "Nao consegui baixar o Chromium." "Confira a internet e rode de novo." }
Remove-Item Env:\PLAYWRIGHT_BROWSERS_PATH
Ok "Chromium pronto"

# -----------------------------------------------------------------------------
Etapa "4/7  Empacotando (PyInstaller)"
# -----------------------------------------------------------------------------
& $venvPy -m PyInstaller --noconfirm --clean --log-level WARN `
    --distpath $dist `
    --workpath (Join-Path $desktop "build\pyinstaller") `
    (Join-Path $desktop "acessilab.spec")
if ($LASTEXITCODE -ne 0) { Falhar "O PyInstaller falhou." "A mensagem de erro esta logo acima." }
Ok "pacote em desktop\dist\AcessiLab"

# -----------------------------------------------------------------------------
Etapa "5/7  Conferindo que nenhum segredo foi junto"
# -----------------------------------------------------------------------------
# O .env do backend tem a chave do Gemini e a senha do banco. O pacote vai
# para a internet: se ele estiver la dentro, qualquer um pega.
$segredos = Get-ChildItem $pacote -Recurse -Force -File |
    Where-Object { $_.Name -eq ".env" -or $_.Name -like "*.env" }
if ($segredos) {
    $segredos | ForEach-Object { Write-Host "    $($_.FullName)" -ForegroundColor Red }
    Falhar "Arquivo de configuracao com segredo dentro do pacote." "NAO publique este pacote."
}

$arquivoEnv = Join-Path $raiz "backend\.env"
if (Test-Path $arquivoEnv) {
    foreach ($linha in Get-Content $arquivoEnv) {
        if ($linha -match '^\s*(GEMINI_API_KEY|MONGO_URI)\s*=\s*(.{12,})\s*$') {
            $valor = $Matches[2].Trim()
            $achou = Get-ChildItem $pacote -Recurse -File -Include *.py, *.txt, *.json, *.js, *.html, *.toc |
                Select-String -SimpleMatch -Pattern $valor -List
            if ($achou) { Falhar "O valor de $($Matches[1]) aparece dentro do pacote." "NAO publique este pacote." }
        }
    }
}
Ok "nenhum segredo encontrado"

# -----------------------------------------------------------------------------
Etapa "6/7  Autoteste do .exe montado"
# -----------------------------------------------------------------------------
$relatorio = Join-Path $env:LOCALAPPDATA "AcessiLab\autoteste.txt"
Remove-Item $relatorio -ErrorAction SilentlyContinue

$exe = Join-Path $pacote "AcessiLab.exe"
$p = Start-Process -FilePath $exe -ArgumentList "--verificar", "--sem-aviso" -PassThru
if (-not $p.WaitForExit(240000)) {
    Stop-Process -Id $p.Id -Force
    Falhar "O autoteste nao terminou em 4 minutos." "Veja $env:LOCALAPPDATA\AcessiLab\acessilab.log"
}

if (Test-Path $relatorio) { Get-Content $relatorio | ForEach-Object { Write-Host "    $_" } }
if ($p.ExitCode -ne 0) { Falhar "O autoteste do .exe falhou." "Veja $env:LOCALAPPDATA\AcessiLab\acessilab.log" }
Ok "o .exe analisa sozinho"

# -----------------------------------------------------------------------------
Etapa "7/7  Compactando"
# -----------------------------------------------------------------------------
Remove-Item $zip -ErrorAction SilentlyContinue
$ProgressPreference = "SilentlyContinue"
Compress-Archive -Path $pacote -DestinationPath $zip -CompressionLevel Optimal

$mb = (Get-Item $zip).Length / 1MB
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash
Ok ("{0} ({1:N0} MB)" -f $zip, $mb)

Write-Host ""
Write-Host "  ===================================================" -ForegroundColor Green
Write-Host "   Pronto: desktop\dist\AcessiLab-Windows.zip" -ForegroundColor Green
Write-Host "  ===================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  SHA-256 (para a pagina de download):"
Write-Host "    $hash"
Write-Host ""
Write-Host "  Antes de publicar, teste num computador SEM nada instalado." -ForegroundColor Yellow
Write-Host "  Ver desktop\LEIA-ME.md, secao 'Testar num computador limpo'." -ForegroundColor Yellow
Write-Host ""
