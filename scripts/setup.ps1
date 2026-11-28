<#
.SYNOPSIS
  Configura o Global Hunter AI localmente (sem instalar nada global e sem custos).
.DESCRIPTION
  - Verifica Python 3.12+ e Node.js 20+.
  - Cria .env a partir de .env.example (se não existir). Chaves NUNCA são pedidas aqui.
  - Instala dependências do backend (uv sync, ou venv + pip com requirements.txt) e do frontend (npm ci).
  - Aplica migrations do banco real.
.EXAMPLE
  .\scripts\setup.ps1
  .\scripts\setup.ps1 -Demo     # também prepara o banco de demonstração isolado
#>
param([switch]$Demo, [switch]$SkipFrontend)
. (Join-Path $PSScriptRoot '_common.ps1')

Write-Step "Verificando ambiente"
$pyCmd = $null
foreach ($c in @('py', 'python', 'python3')) { if (Test-Command $c) { $pyCmd = $c; break } }
if (-not $pyCmd) { throw "Python 3.12+ não encontrado. Instale em https://www.python.org/downloads/ (marque 'Add to PATH')." }
$pyArgs = @()
if ($pyCmd -eq 'py') { $pyArgs = @('-3') }
$ver = & $pyCmd @pyArgs -c "import sys;print('%d.%d' % sys.version_info[:2])"
Write-Host "Python $ver"
if ([version]$ver -lt [version]'3.12') { throw "Python $ver é antigo; use 3.12 ou 3.13." }

if (-not $SkipFrontend) {
    if (-not (Test-Command 'node')) { throw "Node.js 20+ não encontrado. Instale a versão LTS em https://nodejs.org/" }
    $nodeVer = (& node --version).TrimStart('v')
    Write-Host "Node $nodeVer"
    if ([version]($nodeVer.Split('-')[0]) -lt [version]'20.9') { throw "Node $nodeVer é antigo; use a LTS (20.9+)." }
}

$envFile = Join-Path $script:Root '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $script:Root '.env.example') $envFile
    Write-Step "Criado .env a partir de .env.example (edite localmente para adicionar CJ_API_KEY quando quiser)"
}

Write-Step "Instalando dependências do backend"
Push-Location $script:Backend
try {
    if (Test-Command 'uv') {
        & uv sync --frozen
        if ($LASTEXITCODE -ne 0) { throw "uv sync falhou" }
    } else {
        Write-Warn "uv não encontrado; usando venv + pip (requirements.txt fixado). Opcional: https://docs.astral.sh/uv/"
        if (-not (Test-Path (Get-VenvPython))) { & $pyCmd @pyArgs -m venv .venv }
        & (Get-VenvPython) -m pip install --disable-pip-version-check -r requirements.txt -r requirements-dev.txt
        if ($LASTEXITCODE -ne 0) { throw "pip install falhou" }
    }
} finally { Pop-Location }

Write-Step "Aplicando migrations (banco real em data\global_hunter.db)"
Invoke-Backend @('-m', 'app.cli', 'db', 'upgrade')

if ($Demo) {
    Write-Step "Preparando banco de DEMONSTRAÇÃO isolado (dados fictícios)"
    Invoke-Backend @('-m', 'app.cli', 'demo', 'seed')
}

if (-not $SkipFrontend) {
    Write-Step "Instalando dependências do frontend"
    Push-Location $script:Frontend
    try {
        & (Get-NpmCmd) ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "npm ci falhou" }
        Write-Step "Gerando build de produção do frontend"
        & (Get-NpmCmd) run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build falhou" }
    } finally { Pop-Location }
}

Write-Step "Pronto. Próximo passo: .\scripts\start.ps1   (ou .\scripts\start.ps1 -Demo)"
