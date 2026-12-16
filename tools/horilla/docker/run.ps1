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
$mailpitExe = Join-Path (Get-RuntimeDir 'bin\mailpit') 'mailpit.exe'

$services = @('mailpit', 'web', 'scheduler', 'tunnel')

switch ($Action) {
    'up' {
        # Antes de subir qualquer coisa: porta ocupada por um processo que este script nao
        # controla (um Horilla antigo) faria o novo morrer enquanto o antigo segue respondendo.
        if (-not (Get-ServicePid 'mailpit')) {
            Assert-PortFree $env:MAILPIT_SMTP 'SMTP do Mailpit'
            Assert-PortFree $env:MAILPIT_UI 'tela do Mailpit'
        }
        if (-not (Get-ServicePid 'web')) { Assert-PortFree $env:HORILLA_BIND 'Horilla' }
        $mailDb = Join-Path (Get-RuntimeDir 'mailpit') 'mailpit.db'
        Start-HorillaService 'mailpit' $mailpitExe @('--smtp', $env:MAILPIT_SMTP, '--listen', $env:MAILPIT_UI, '--database', "`"$mailDb`"", '--disable-version-check')
        Start-HorillaService 'web' $VenvPython @("`"$ManagePy`"", 'runserver', $env:HORILLA_BIND, '--noreload')
        Start-HorillaService 'scheduler' $VenvPython @("`"$ManagePy`"", 'run_scheduler')
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        while (-not (Test-Port $env:HORILLA_BIND) -and $sw.Elapsed.TotalSeconds -lt 180) {
            if (-not (Get-ServicePid 'web')) { throw "O servidor web parou antes de abrir a porta. Veja $logs\web.err.log" }
            Start-Sleep -Milliseconds 500
        }
        if (Test-Port $env:HORILLA_BIND) {
            Write-Host ("Horilla respondendo em http://{0}/ apos {1:N1} s. Mailpit em http://{2}/" -f $env:HORILLA_BIND, $sw.Elapsed.TotalSeconds, $env:MAILPIT_UI) -ForegroundColor Green
        } else {
            Write-Warning "O servidor nao abriu a porta em 180 s. Veja $logs\web.err.log"
        }
    }
    'down' {
        $sobras = @()
        foreach ($s in $services) { $sobras += @(Stop-HorillaService $s | ForEach-Object { "$s (PID $_)" }) }
        # Processo antigo que o script perdeu de vista (sem arquivo de PID) ainda segurando a porta.
        foreach ($hp in @($env:HORILLA_BIND, $env:MAILPIT_SMTP, $env:MAILPIT_UI)) {
            $dono = Get-PortOwner $hp
            if ($dono) { $sobras += ("porta {0} presa por {1} (PID {2})" -f $hp, (Get-Process -Id $dono -ErrorAction SilentlyContinue).ProcessName, $dono) }
        }
        if ($sobras) {
            throw ("Nao consegui parar tudo: {0}. {1}" -f (($sobras | Select-Object -Unique) -join '; '), $AdminHint)
        }
        Remove-Item -LiteralPath (Join-Path $env:HORILLA_RUNTIME_DIR 'online-url.txt') -ErrorAction SilentlyContinue
    }
    'status' {
        foreach ($s in $services) {
            $id = Get-ServicePid $s
            '{0,-10} {1}' -f $s, $(if ($id) { "rodando (PID $id)" } else { 'parado' }) | Write-Host
        }
        foreach ($hp in @($env:HORILLA_BIND, $env:MAILPIT_SMTP, $env:MAILPIT_UI)) {
            '{0,-16} {1}' -f $hp, $(if (Test-Port $hp) { 'aberta' } else { 'fechada' }) | Write-Host
        }
        $urlFile = Join-Path $env:HORILLA_RUNTIME_DIR 'online-url.txt'
        if ((Get-ServicePid 'tunnel') -and (Test-Path $urlFile)) {
            Write-Host ("online em {0}" -f (Get-Content -LiteralPath $urlFile)) -ForegroundColor Green
        }
    }
}
