<#
    parar_local.ps1 - fecha o AcessiLab que esta rodando na sua maquina.

    POR QUE ESTE SCRIPT EXISTE
    --------------------------
    O rodar_local.ps1 abre duas janelas: o backend (porta 8000) e o site
    (porta 5173). Fechar as duas janelas resolve -- mas so quando elas ainda
    estao a vista. Se voce minimizou, se elas ficaram de uma sessao anterior,
    ou se o Windows as deixou orfas, a porta continua ocupada e a proxima
    tentativa de subir falha com "endereco ja em uso", sem dizer o motivo.

    Este script acha quem esta usando as duas portas e fecha, seja qual for a
    janela.

    USO
      powershell -ExecutionPolicy Bypass -File scripts\parar_local.ps1

    OPCOES
      -Porta <n>      porta do site, se voce trocou no rodar_local (padrao 5173)
#>

param(
    [int]$Porta = 5173
)

$portas = @(8000, $Porta)

Write-Host ""
Write-Host "  Procurando o AcessiLab nas portas $($portas -join ' e ')..." -ForegroundColor Cyan
Write-Host ""

$fechados = 0

foreach ($porta in $portas) {
    $conexoes = Get-NetTCPConnection -State Listen -LocalPort $porta -ErrorAction SilentlyContinue

    if (-not $conexoes) {
        Write-Host "  porta $porta : nada rodando" -ForegroundColor DarkGray
        continue
    }

    # Uma porta pode aparecer em mais de uma linha (IPv4 e IPv6), sempre com o
    # mesmo dono. Sem o Select -Unique, tentariamos matar o mesmo processo
    # duas vezes e a segunda daria erro.
    #
    # O nome da variavel nao pode ser \: esse e um automatico do PowerShell
    # (o PID da propria sessao) e e somente leitura -- usa-lo aqui derruba o
    # script antes de fechar coisa alguma.
    foreach ($idDoProcesso in ($conexoes.OwningProcess | Select-Object -Unique)) {
        $processo = Get-Process -Id $idDoProcesso -ErrorAction SilentlyContinue
        $nome = if ($processo) { $processo.ProcessName } else { "desconhecido" }

        try {
            Stop-Process -Id $idDoProcesso -Force -ErrorAction Stop
            Write-Host "  porta $porta : fechado ($nome, PID $idDoProcesso)" -ForegroundColor Green
            $fechados++
        } catch {
            Write-Host "  porta $porta : nao consegui fechar o PID $idDoProcesso ($nome)" -ForegroundColor Red
            Write-Host "                 $($_.Exception.Message)" -ForegroundColor DarkGray
        }
    }
}

Write-Host ""

if ($fechados -eq 0) {
    Write-Host "  O AcessiLab nao estava rodando." -ForegroundColor DarkGray
} else {
    Write-Host "  Pronto. $fechados processo(s) fechado(s)." -ForegroundColor Green
    Write-Host "  Para subir de novo: scripts\rodar_local.ps1" -ForegroundColor DarkGray
}

Write-Host ""
