<#
.SYNOPSIS
  Roda os testes. Nenhum teste padrão usa rede externa nem consome quota real.
.EXAMPLE
  .\scripts\test.ps1            # backend (pytest) + frontend (typecheck + vitest)
  .\scripts\test.ps1 -E2E       # inclui Playwright (sobe backend em modo demo automaticamente)
#>
param([switch]$E2E, [switch]$BackendOnly)
. (Join-Path $PSScriptRoot '_common.ps1')

Write-Step "Backend: pytest"
Invoke-Backend @('-m', 'pytest', '-q', '-p', 'no:warnings')

if (-not $BackendOnly) {
    Push-Location $script:Frontend
    try {
        Write-Step "Frontend: typecheck"
        & (Get-NpmCmd) run typecheck
        if ($LASTEXITCODE -ne 0) { throw "typecheck falhou" }
        Write-Step "Frontend: testes unitários"
        & (Get-NpmCmd) test
        if ($LASTEXITCODE -ne 0) { throw "vitest falhou" }
        if ($E2E) {
            Write-Step "Frontend: E2E (Playwright, modo demo)"
            Invoke-Backend @('-m', 'app.cli', 'demo', 'seed')
            & (Get-NpmCmd) run e2e
            if ($LASTEXITCODE -ne 0) { throw "E2E falhou" }
        }
    } finally { Pop-Location }
}
Write-Step "Todos os testes executados passaram."
