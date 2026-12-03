# Carrega os dados ficticios (Fase 3) no Horilla. Idempotente.
#
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\load-data.ps1 [-Hoje 2026-12-03] [-Seed 20261203] [-Regerar]
#
# 1. Gera data\out\dados.json com data\generator (venv proprio), se nao existir ou com -Regerar.
# 2. Para os servicos, faz backup do banco em runtime\db\backups\, roda data\loaders\horilla\carregar.py
#    e sobe os servicos de novo.
# Nunca roda o Python com -I (o modo isolado gravaria .pyc em upstream\).

param([string]$Hoje = '', [int]$Seed = 20261203, [switch]$Regerar)

. (Join-Path $PSScriptRoot '_common.ps1')
Import-HorillaEnv

$RepoDir   = (Resolve-Path (Join-Path $HorillaDir '..\..')).Path
$GenDir    = Join-Path $RepoDir 'data\generator'
$GenPython = Join-Path $GenDir '.venv\Scripts\python.exe'
$Dados     = Join-Path $RepoDir 'data\out\dados.json'
$Loader    = Join-Path $RepoDir 'data\loaders\horilla\carregar.py'

if ($Regerar -or -not (Test-Path $Dados)) {
    if (-not (Test-Path $GenPython)) {
        Write-Host '==> venv do gerador' -ForegroundColor Cyan
        & py -3.13 -m venv (Join-Path $GenDir '.venv')
        & $GenPython -m pip install -q -r (Join-Path $GenDir 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'pip install do gerador falhou.' }
    }
    Write-Host '==> gerando data\out\dados.json' -ForegroundColor Cyan
    $genArgs = @((Join-Path $GenDir 'gerar.py'), '--seed', $Seed)
    if ($Hoje) { $genArgs += @('--hoje', $Hoje) }
    & $GenPython @genArgs
    if ($LASTEXITCODE -ne 0) { throw 'gerar.py falhou.' }
}

Write-Host '==> parando os servicos' -ForegroundColor Cyan
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'run.ps1') down

Write-Host '==> backup do banco' -ForegroundColor Cyan
$bkDir = Get-RuntimeDir 'db\backups'
$bk = Join-Path $bkDir ("horilla-antes-da-carga-{0}.sqlite3" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
& $VenvPython -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close()" $env:DB_NAME $bk
Write-Host "  $bk"

Write-Host '==> carregando' -ForegroundColor Cyan
$sw = [System.Diagnostics.Stopwatch]::StartNew()
Push-Location (Get-RuntimeDir '')
$ErrorActionPreference = 'Continue'
try {
    & $VenvPython $Loader $UpstreamDir $Dados 2>&1 | ForEach-Object { "$_" } |
        Where-Object { $_ -notmatch 'INFO axes|APPS_NOT_READY|warnings.warn|RuntimeWarning: Accessing' }
    $code = $LASTEXITCODE
} finally { Pop-Location; $ErrorActionPreference = 'Stop' }
$sw.Stop()
if ($code -ne 0) { throw "carregar.py falhou (codigo $code). O backup esta em $bk." }
Write-Host ("Carga em {0:N0} s." -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'run.ps1') up
