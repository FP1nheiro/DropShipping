<#
.SYNOPSIS
  Para os processos iniciados por start.ps1 (somente os PIDs registrados em .run\pids.json).
#>
. (Join-Path $PSScriptRoot '_common.ps1')
$pidFile = Join-Path $script:RunDir 'pids.json'
if (-not (Test-Path $pidFile)) { Write-Host "Nada para parar (.run\pids.json não existe)."; exit 0 }
$pids = Get-Content $pidFile -Raw | ConvertFrom-Json
foreach ($prop in $pids.PSObject.Properties) {
    $procId = [int]$prop.Value
    if (Get-Process -Id $procId -ErrorAction SilentlyContinue) {
        if ($script:IsWin) { & taskkill.exe /PID $procId /T /F | Out-Null } else { Stop-Process -Id $procId -Force }
        Write-Host "  parado: $($prop.Name) (PID $procId)"
    } else {
        Write-Host "  já encerrado: $($prop.Name) (PID $procId)"
    }
}
Remove-Item $pidFile -Force
