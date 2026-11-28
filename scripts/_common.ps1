# Funções compartilhadas pelos scripts. Compatível com Windows PowerShell 5.1 e PowerShell 7+.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:Root = Split-Path -Parent $PSScriptRoot
$script:Backend = Join-Path $script:Root 'backend'
$script:Frontend = Join-Path $script:Root 'frontend'
$script:RunDir = Join-Path $script:Root '.run'
$script:LogDir = Join-Path $script:Root 'data\logs'
$script:IsWin = ($env:OS -eq 'Windows_NT')

function Write-Step([string]$msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Warn([string]$msg) { Write-Host "AVISO: $msg" -ForegroundColor Yellow }

function Test-Command([string]$name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

function Get-VenvPython {
    if ($script:IsWin) { return (Join-Path $script:Backend '.venv\Scripts\python.exe') }
    return (Join-Path $script:Backend '.venv/bin/python')
}

function Get-BackendRunner {
    # Preferência: uv (lockfile). Alternativa: venv criado por setup.ps1 com pip + requirements.txt.
    if (Test-Command 'uv') { return @('uv', 'run', '--frozen', 'python') }
    $py = Get-VenvPython
    if (Test-Path $py) { return @($py) }
    throw "Backend não configurado. Rode .\scripts\setup.ps1 primeiro."
}

function Invoke-Backend([string[]]$PyArgs) {
    $runner = Get-BackendRunner
    Push-Location $script:Backend
    try {
        $exe = $runner[0]
        $rest = @()
        if ($runner.Length -gt 1) { $rest = $runner[1..($runner.Length - 1)] }
        & $exe @rest @PyArgs
        if ($LASTEXITCODE -ne 0) { throw "Comando falhou (código $LASTEXITCODE): python $($PyArgs -join ' ')" }
    } finally { Pop-Location }
}

function Get-NpmCmd {
    if ($script:IsWin) { return 'npm.cmd' }
    return 'npm'
}
