# Funcoes compartilhadas por setup.ps1 e run.ps1. Nao rode direto.
# Arquivo em ASCII de proposito: o Windows PowerShell 5.1 le .ps1 sem BOM como ANSI.

$ErrorActionPreference = 'Stop'

$script:DockerDir   = $PSScriptRoot
$script:HorillaDir  = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script:UpstreamDir = Join-Path $HorillaDir 'upstream'
$script:VenvDir     = Join-Path $HorillaDir '.venv'
$script:VenvPython  = Join-Path $VenvDir 'Scripts\python.exe'
$script:EnvFile     = Join-Path $DockerDir '.env'
$script:ManagePy    = Join-Path $UpstreamDir 'manage.py'

function Resolve-HorillaPath([string]$p) {
    if ([System.IO.Path]::IsPathRooted($p)) { return $p }
    return [System.IO.Path]::GetFullPath((Join-Path $HorillaDir $p))
}

# Le docker/.env e exporta para o processo atual (os filhos herdam).
function Import-HorillaEnv {
    if (-not (Test-Path $EnvFile)) { throw "Falta $EnvFile. Rode setup.ps1 primeiro." }
    foreach ($line in Get-Content -LiteralPath $EnvFile -Encoding UTF8) {
        $t = $line.Trim()
        if ($t -eq '' -or $t.StartsWith('#')) { continue }
        $i = $t.IndexOf('=')
        if ($i -lt 1) { continue }
        $k = $t.Substring(0, $i).Trim()
        $v = $t.Substring($i + 1).Trim()
        if ($k -in @('DB_NAME', 'HORILLA_RUNTIME_DIR') -and $v -ne '') { $v = Resolve-HorillaPath $v }
        Set-Item -Path "Env:$k" -Value $v
    }
    # Nada de .pyc dentro de upstream/, e os settings proprios no PYTHONPATH.
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONPATH = $DockerDir
    # Backup do pg_backup (so roda com Postgres) tambem fora de upstream/.
    $env:BACKUP_DIR = Join-Path $env:HORILLA_RUNTIME_DIR 'backups'
}

function Get-RuntimeDir([string]$sub) {
    $d = if ($sub) { Join-Path $env:HORILLA_RUNTIME_DIR $sub } else { $env:HORILLA_RUNTIME_DIR }
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    return $d
}

# Roda manage.py com o diretorio de trabalho em runtime/, nunca em upstream/.
function Invoke-Manage {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ManageArgs)
    Push-Location (Get-RuntimeDir '')
    try {
        & $VenvPython $ManagePy @ManageArgs
        if ($LASTEXITCODE -ne 0) { throw "manage.py $($ManageArgs -join ' ') falhou (codigo $LASTEXITCODE)." }
    } finally { Pop-Location }
}
