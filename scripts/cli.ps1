<#
.SYNOPSIS
  Atalho para a CLI do backend: .\scripts\cli.ps1 <argumentos>
.EXAMPLE
  .\scripts\cli.ps1 providers status
  .\scripts\cli.ps1 research run --countries US,GB,PT,DE,FR --max-products 50
  .\scripts\cli.ps1 research status 1
  .\scripts\cli.ps1 reports export 1 --format markdown
  .\scripts\cli.ps1 import products .\data\imports\meus-produtos.csv          # pré-visualiza
  .\scripts\cli.ps1 import products .\data\imports\meus-produtos.csv --yes    # importa
  .\scripts\cli.ps1 --demo research run --no-discover
  .\scripts\cli.ps1 backup
#>
. (Join-Path $PSScriptRoot '_common.ps1')
$resolved = @()
foreach ($a in $args) {
    # caminhos relativos à raiz do repositório continuam válidos dentro de backend\
    if (($a -like '.\*' -or $a -like './*') -and (Test-Path (Join-Path $script:Root $a))) {
        $resolved += (Resolve-Path (Join-Path $script:Root $a)).Path
    } else { $resolved += $a }
}
Invoke-Backend (@('-m', 'app.cli') + $resolved)
