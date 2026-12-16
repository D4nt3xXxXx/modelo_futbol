$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Run-Checked {
    param([string]$Command, [string[]]$Arguments)
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command fallo (codigo $LASTEXITCODE)." }
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Instala Git: winget install --id Git.Git -e; abre PowerShell nuevamente.' }
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Instala GitHub CLI: winget install --id GitHub.cli -e; abre PowerShell nuevamente.' }
& gh auth status -h github.com
if ($LASTEXITCODE -ne 0) { Run-Checked 'gh' @('auth','login','--hostname','github.com','--git-protocol','https','--web') }
Run-Checked 'gh' @('auth','setup-git','--hostname','github.com')
$owner = & gh api user --jq '.login'
if ($LASTEXITCODE -ne 0 -or -not $owner) { throw 'No se pudo identificar tu cuenta de GitHub.' }
$owner = $owner.Trim()
$repo = "$owner/modelo_futbol"
if (-not (Test-Path .git)) { Run-Checked 'git' @('init','-b','main') }
$remote = & git remote get-url origin 2>$null
if ($LASTEXITCODE -eq 0) { throw "Este proyecto ya tiene un remoto: $remote. No se modifico ni se subio nada." }
$existing = & gh repo view $repo --json nameWithOwner 2>$null
if ($LASTEXITCODE -eq 0) { throw "Ya existe $repo. No se sobrescribira. Elige otro nombre o usa el repositorio existente manualmente." }
$name = & git config user.name
if (-not $name) { Run-Checked 'git' @('config','user.name',$owner) }
$email = & git config user.email
if (-not $email) {
    $id = & gh api user --jq '.id'
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo consultar el ID de GitHub.' }
    Run-Checked 'git' @('config','user.email',"$id+$owner@users.noreply.github.com")
}
Run-Checked 'git' @('add','--all')
$files = & git diff --cached --name-only
if ($LASTEXITCODE -ne 0) { throw 'No se pudo revisar el contenido del commit.' }
$files | ForEach-Object { Write-Host $_ }
Write-Host "Destino: https://github.com/$repo (PRIVADO)"
$answer = Read-Host 'Escribe SI para publicar los archivos listados'
if ($answer -ne 'SI') { Write-Host 'Cancelado. No se publico nada.'; exit 0 }
& git diff --cached --quiet
if ($LASTEXITCODE -eq 1) { Run-Checked 'git' @('commit','-m','Version inicial del modelo de futbol') }
elseif ($LASTEXITCODE -ne 0) { throw 'Error revisando los cambios.' }
Run-Checked 'gh' @('repo','create',$repo,'--private','--source','.','--remote','origin','--push')
Write-Host "Proyecto publicado: https://github.com/$repo"
