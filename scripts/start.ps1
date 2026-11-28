<#
.SYNOPSIS
  Inicia API (127.0.0.1:8000), scheduler local e interface (127.0.0.1:3000).
.EXAMPLE
  .\scripts\start.ps1            # modo real (banco data\global_hunter.db)
  .\scripts\start.ps1 -Demo      # modo demonstração (banco isolado, dados fictícios, sem chamadas externas)
  .\scripts\start.ps1 -NoScheduler
  .\scripts\start.ps1 -DevFrontend   # next dev em vez do build de produção
#>
param([switch]$Demo, [switch]$NoScheduler, [switch]$DevFrontend)
. (Join-Path $PSScriptRoot '_common.ps1')

New-Item -ItemType Directory -Force -Path $script:RunDir, $script:LogDir | Out-Null
$pidFile = Join-Path $script:RunDir 'pids.json'
if (Test-Path $pidFile) {
    Write-Warn "Há um registro de processos em .run\pids.json. Rode .\scripts\stop.ps1 antes de iniciar de novo."
    exit 1
}
$env:DEMO_MODE = if ($Demo) { 'true' } else { 'false' }
$env:PYTHONUNBUFFERED = '1'
$runner = Get-BackendRunner
$exe = $runner[0]
$prefix = @()
if ($runner.Length -gt 1) { $prefix = $runner[1..($runner.Length - 1)] }

function Start-Bg([string]$name, [string]$file, [string[]]$arguments, [string]$cwd) {
    $out = Join-Path $script:LogDir "$name.log"
    $err = Join-Path $script:LogDir "$name.err.log"
    $p = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $cwd -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err -WindowStyle Hidden
    Write-Host ("  {0,-10} PID {1}  log: data\logs\{0}.log" -f $name, $p.Id)
    return $p.Id
}

$mode = if ($Demo) { 'DEMONSTRAÇÃO (dados fictícios)' } else { 'real' }
Write-Step "Iniciando em modo $mode"
$pids = @{}
$pids.api = Start-Bg 'api' $exe ($prefix + @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000')) $script:Backend
if (-not $NoScheduler) {
    $pids.scheduler = Start-Bg 'scheduler' $exe ($prefix + @('-m', 'app.cli', 'scheduler', 'run')) $script:Backend
}
$npmScript = if ($DevFrontend) { 'dev' } else { 'start' }
$pids.frontend = Start-Bg 'frontend' (Get-NpmCmd) @('run', $npmScript) $script:Frontend
$pids | ConvertTo-Json | Set-Content -Encoding UTF8 $pidFile

Write-Step "Aguardando a API responder"
$ok = $false
for ($i = 0; $i -lt 40; $i++) {
    try {
        $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 2
        $ok = $true; break
    } catch { Start-Sleep -Milliseconds 750 }
}
if ($ok) {
    Write-Host "API ok (modo: $($h.mode)). Interface: http://127.0.0.1:3000  |  Docs da API: http://127.0.0.1:8000/docs"
} else {
    Write-Warn "A API não respondeu em 30 s. Veja data\logs\api.err.log"
}
Write-Host "Para parar: .\scripts\stop.ps1"
