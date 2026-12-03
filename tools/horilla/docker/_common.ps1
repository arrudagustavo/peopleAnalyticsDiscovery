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

    # Modo online (online.ps1 liga HORILLA_ONLINE_MODE=1): o mesmo Horilla em 127.0.0.1,
    # atras do tunel da Cloudflare. DEBUG=False liga as travas de producao do upstream
    # (cookies Secure, cabecalho X-Forwarded-Proto do proxy, checagem de segredos).
    # So aceita os hosts do tunel: *.trycloudflare.com (tunel rapido) ou HORILLA_PUBLIC_HOST.
    if ($env:HORILLA_ONLINE_MODE -eq '1') {
        $env:DEBUG = 'False'
        $hosts = @('127.0.0.1', 'localhost', '.trycloudflare.com')
        $origins = @('https://*.trycloudflare.com')
        if ($env:HORILLA_PUBLIC_HOST) {
            $hosts += $env:HORILLA_PUBLIC_HOST
            $origins += "https://$($env:HORILLA_PUBLIC_HOST)"
        }
        $env:ALLOWED_HOSTS = $hosts -join ','
        $env:CSRF_TRUSTED_ORIGINS = $origins -join ','
        # O cloudflared roda nesta maquina e manda o IP real em X-Forwarded-For. Sem confiar
        # nele, todo acesso viria de 127.0.0.1 e o bloqueio de login (django-axes, usuario + IP)
        # travaria o time inteiro, que usa o mesmo login, depois de poucas senhas erradas.
        $env:HORILLA_TRUSTED_PROXIES = '127.0.0.1,::1'
        # Login compartilhado, talvez atras do mesmo IP do escritorio: limite um pouco maior
        # e espera menor que o padrao do upstream (5 tentativas, 30 min).
        if (-not $env:AXES_FAILURE_LIMIT) { $env:AXES_FAILURE_LIMIT = '10' }
        if (-not $env:AXES_COOLOFF_MINUTES) { $env:AXES_COOLOFF_MINUTES = '10' }
    }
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

# Servicos em segundo plano (run.ps1 e online.ps1): PID em runtime\pids, logs em runtime\logs.
function Get-ServicePid([string]$name) {
    $f = Join-Path (Get-RuntimeDir 'pids') "$name.pid"
    if (-not (Test-Path $f)) { return $null }
    $id = [int](Get-Content -LiteralPath $f)
    if (Get-Process -Id $id -ErrorAction SilentlyContinue) { return $id }
    Remove-Item -LiteralPath $f
    return $null
}

function Start-HorillaService([string]$name, [string]$exe, [string[]]$arguments) {
    if (Get-ServicePid $name) { Write-Host "$name ja esta rodando."; return }
    # cmd.exe via ShellExecute: o processo nao herda os handles deste PowerShell
    # (com Start-Process -Redirect*, quem chama o run.ps1 por um pipe ficava preso
    # esperando os filhos). O cmd faz o redirecionamento para os logs.
    $logs = Get-RuntimeDir 'logs'
    $out = Join-Path $logs "$name.out.log"
    $err = Join-Path $logs "$name.err.log"
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $env:ComSpec
    $psi.Arguments = '/d /c ""{0}" {1} > "{2}" 2> "{3}""' -f $exe, ($arguments -join ' '), $out, $err
    $psi.WorkingDirectory = $env:HORILLA_RUNTIME_DIR
    $psi.UseShellExecute = $true
    $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $p = [System.Diagnostics.Process]::Start($psi)
    Set-Content -LiteralPath (Join-Path (Get-RuntimeDir 'pids') "$name.pid") -Value $p.Id
    Write-Host "$name iniciado (PID $($p.Id))."
}

function Test-Port([string]$hostPort) {
    $h, $port = $hostPort -split ':'
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.ConnectAsync($h, [int]$port).Wait(1000) -and $c.Connected } catch { $false } finally { $c.Dispose() }
}
