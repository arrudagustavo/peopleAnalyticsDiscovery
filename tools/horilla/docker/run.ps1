# Sobe, derruba ou mostra o estado do Horilla nativo (sem Docker).
#
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 up
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 status
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 down
#
# Tres processos separados: Mailpit, servidor web (runserver em HORILLA_BIND)
# e o agendador (manage.py run_scheduler). Logs e PIDs ficam em runtime\.

param([Parameter(Mandatory = $true)][ValidateSet('up', 'down', 'status')][string]$Action)

. (Join-Path $PSScriptRoot '_common.ps1')
Import-HorillaEnv

$logs = Get-RuntimeDir 'logs'
$pids = Get-RuntimeDir 'pids'
$mailpitExe = Join-Path (Get-RuntimeDir 'bin\mailpit') 'mailpit.exe'

function Get-ServicePid([string]$name) {
    $f = Join-Path $pids "$name.pid"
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
    $out = Join-Path $logs "$name.out.log"
    $err = Join-Path $logs "$name.err.log"
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $env:ComSpec
    $psi.Arguments = '/d /c ""{0}" {1} > "{2}" 2> "{3}""' -f $exe, ($arguments -join ' '), $out, $err
    $psi.WorkingDirectory = $env:HORILLA_RUNTIME_DIR
    $psi.UseShellExecute = $true
    $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $p = [System.Diagnostics.Process]::Start($psi)
    Set-Content -LiteralPath (Join-Path $pids "$name.pid") -Value $p.Id
    Write-Host "$name iniciado (PID $($p.Id))."
}

function Test-Port([string]$hostPort) {
    $h, $port = $hostPort -split ':'
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.ConnectAsync($h, [int]$port).Wait(1000) -and $c.Connected } catch { $false } finally { $c.Dispose() }
}

$services = @('mailpit', 'web', 'scheduler')

switch ($Action) {
    'up' {
        $mailDb = Join-Path (Get-RuntimeDir 'mailpit') 'mailpit.db'
        Start-HorillaService 'mailpit' $mailpitExe @('--smtp', $env:MAILPIT_SMTP, '--listen', $env:MAILPIT_UI, '--database', "`"$mailDb`"", '--disable-version-check')
        Start-HorillaService 'web' $VenvPython @("`"$ManagePy`"", 'runserver', $env:HORILLA_BIND, '--noreload')
        Start-HorillaService 'scheduler' $VenvPython @("`"$ManagePy`"", 'run_scheduler')
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        while (-not (Test-Port $env:HORILLA_BIND) -and $sw.Elapsed.TotalSeconds -lt 180) { Start-Sleep -Milliseconds 500 }
        if (Test-Port $env:HORILLA_BIND) {
            Write-Host ("Horilla respondendo em http://{0}/ apos {1:N1} s. Mailpit em http://{2}/" -f $env:HORILLA_BIND, $sw.Elapsed.TotalSeconds, $env:MAILPIT_UI) -ForegroundColor Green
        } else {
            Write-Warning "O servidor nao abriu a porta em 180 s. Veja $logs\web.err.log"
        }
    }
    'down' {
        foreach ($s in $services) {
            $id = Get-ServicePid $s
            if ($id) {
                # /T derruba tambem o processo filho (o python.exe do venv e um lancador).
                & taskkill /PID $id /T /F | Out-Null
                Remove-Item -LiteralPath (Join-Path $pids "$s.pid") -ErrorAction SilentlyContinue
                Write-Host "$s parado."
            } else { Write-Host "$s nao estava rodando." }
        }
    }
    'status' {
        foreach ($s in $services) {
            $id = Get-ServicePid $s
            '{0,-10} {1}' -f $s, $(if ($id) { "rodando (PID $id)" } else { 'parado' }) | Write-Host
        }
        foreach ($hp in @($env:HORILLA_BIND, $env:MAILPIT_SMTP, $env:MAILPIT_UI)) {
            '{0,-16} {1}' -f $hp, $(if (Test-Port $hp) { 'aberta' } else { 'fechada' }) | Write-Host
        }
    }
}
