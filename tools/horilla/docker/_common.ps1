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

# Dica para processo que o script nao consegue parar: quase sempre foi iniciado num
# PowerShell "Executar como administrador", que um PowerShell comum nao pode encerrar.
$script:AdminHint = 'Se ele foi iniciado num PowerShell "Executar como administrador", pare-o num PowerShell como administrador (Stop-Process -Id <PID> -Force) ou reinicie o computador. Depois use sempre um PowerShell comum para subir e derrubar.'

function Get-ServicePid([string]$name) {
    $f = Join-Path (Get-RuntimeDir 'pids') "$name.pid"
    if (-not (Test-Path $f)) { return $null }
    $id = [int](Get-Content -LiteralPath $f)
    if (Get-Process -Id $id -ErrorAction SilentlyContinue) { return $id }
    Remove-Item -LiteralPath $f
    return $null
}

# O PID e o de todos os descendentes (cmd.exe -> lancador do venv -> python).
function Get-ProcessTree([int]$id) {
    $todos = @(Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId)
    $arvore = @($id)
    $fila = @($id)
    while ($fila.Count -gt 0) {
        $pai = $fila[0]; $fila = @($fila | Select-Object -Skip 1)
        foreach ($f in $todos | Where-Object { $_.ParentProcessId -eq $pai -and $_.ProcessId -ne $pai }) {
            if ($arvore -notcontains $f.ProcessId) { $arvore += $f.ProcessId; $fila += $f.ProcessId }
        }
    }
    return $arvore
}

# Para o servico e confere que a arvore inteira morreu. Devolve os PIDs que sobraram
# (vazio = parou). Se sobrar algum, o arquivo de PID fica, para a proxima tentativa.
function Stop-HorillaService([string]$name) {
    $id = Get-ServicePid $name
    if (-not $id) { Write-Host "$name nao estava rodando."; return @() }
    $arvore = Get-ProcessTree $id
    & taskkill /PID $id /T /F 2>&1 | Out-Null
    $vivos = @()
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    do {
        Start-Sleep -Milliseconds 300
        $vivos = @($arvore | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })
    } while ($vivos.Count -gt 0 -and $sw.Elapsed.TotalSeconds -lt 5)
    if ($vivos.Count -gt 0) {
        Write-Host ("ERRO: {0} NAO parou; continuam rodando os PIDs {1}." -f $name, ($vivos -join ', ')) -ForegroundColor Red
        return $vivos
    }
    Remove-Item -LiteralPath (Join-Path (Get-RuntimeDir 'pids') "$name.pid") -ErrorAction SilentlyContinue
    Write-Host "$name parado."
    return @()
}

# PID de quem escuta na porta (host:porta), ou $null.
function Get-PortOwner([string]$hostPort) {
    $port = [int]($hostPort -split ':')[-1]
    $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return [int]$c.OwningProcess }
    return $null
}

# Recusa subir um servico se a porta dele ja estiver ocupada por outro processo
# (um Horilla antigo, por exemplo): o novo morreria e o antigo seguiria respondendo.
function Assert-PortFree([string]$hostPort, [string]$service) {
    if (-not (Test-Port $hostPort)) { return }
    $dono = Get-PortOwner $hostPort
    $nome = if ($dono) { (Get-Process -Id $dono -ErrorAction SilentlyContinue).ProcessName } else { '?' }
    throw ("A porta {0} ({1}) ja esta em uso pelo processo {2} (PID {3}), que este script nao controla. {4}" -f $hostPort, $service, $nome, $dono, $AdminHint)
}

function Start-HorillaService([string]$name, [string]$exe, [string[]]$arguments) {
    if (Get-ServicePid $name) { Write-Host "$name ja esta rodando."; return }
    # cmd.exe via ShellExecute: o processo nao herda os handles deste PowerShell
    # (com Start-Process -Redirect*, quem chama o run.ps1 por um pipe ficava preso
    # esperando os filhos). O cmd faz o redirecionamento para os logs.
    $logs = Get-RuntimeDir 'logs'
    $out = Join-Path $logs "$name.out.log"
    $err = Join-Path $logs "$name.err.log"
    # Log antigo apagado antes: se outro processo ainda o segura, o novo nem conseguiria
    # abrir o log, e quem le o log (o online.ps1 procura o link nele) leria texto velho.
    foreach ($f in @($out, $err)) {
        if (-not (Test-Path $f)) { continue }
        try { Remove-Item -LiteralPath $f -Force -ErrorAction Stop }
        catch { throw ("O log {0} esta em uso por outro processo, provavelmente um {1} antigo que nao foi parado. {2}" -f $f, $name, $AdminHint) }
    }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $env:ComSpec
    $psi.Arguments = '/d /c ""{0}" {1} > "{2}" 2> "{3}""' -f $exe, ($arguments -join ' '), $out, $err
    $psi.WorkingDirectory = $env:HORILLA_RUNTIME_DIR
    $psi.UseShellExecute = $true
    $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $p = [System.Diagnostics.Process]::Start($psi)
    Set-Content -LiteralPath (Join-Path (Get-RuntimeDir 'pids') "$name.pid") -Value $p.Id
    # Quem morre logo ao subir (porta ocupada, erro de import) nao pode passar por iniciado.
    Start-Sleep -Milliseconds 1500
    if (-not (Get-Process -Id $p.Id -ErrorAction SilentlyContinue)) {
        $fim = if (Test-Path $err) { (Get-Content -LiteralPath $err -Tail 5) -join "`n" } else { '' }
        throw ("{0} saiu logo depois de iniciar. Fim de {1}:`n{2}" -f $name, $err, $fim)
    }
    Write-Host "$name iniciado (PID $($p.Id))."
}

# Testa um link publico novo do tunel rapido sem envenenar o DNS desta maquina.
# O nome *.trycloudflare.com so passa a existir alguns segundos depois do tunel abrir;
# perguntar antes ao DNS do computador (ou do roteador) faz ele guardar "nao existe" por
# minutos. Por isso a pergunta vai direto ao servidor oficial do dominio, que nao guarda
# resposta, e o HTTP sai com o IP ja resolvido (curl --resolve). No fim, limpa o cache local.
function Test-PublicLink([string]$url, [int]$timeoutSec = 120) {
    $h = ([uri]$url).Host
    $zona = ($h -split '\.', 2)[1]
    $ns = (Resolve-DnsName $zona -Type NS -DnsOnly -ErrorAction SilentlyContinue | Where-Object NameHost | Select-Object -First 1).NameHost
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    $ok = $false
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while (-not $ok -and $sw.Elapsed.TotalSeconds -lt $timeoutSec) {
        if ($ns -and $curl) {
            $ip = (Resolve-DnsName $h -Type A -Server $ns -DnsOnly -ErrorAction SilentlyContinue | Where-Object IPAddress | Select-Object -First 1).IPAddress
            if ($ip) {
                $code = & $curl.Source -s -o NUL -w '%{http_code}' --max-time 10 --resolve "${h}:443:$ip" "$url/login/"
                $ok = ($code -eq '200')
            }
        } else {
            # Sem curl.exe ou sem NS: espera um pouco antes de usar o DNS normal.
            if ($sw.Elapsed.TotalSeconds -ge 30) {
                try { $ok = (Invoke-WebRequest -Uri "$url/login/" -UseBasicParsing -TimeoutSec 10).StatusCode -eq 200 } catch { }
            }
        }
        if (-not $ok) { Start-Sleep -Seconds 3 }
    }
    try { Clear-DnsClientCache -ErrorAction Stop } catch { & ipconfig /flushdns | Out-Null }
    return $ok
}

function Test-Port([string]$hostPort) {
    $h, $port = $hostPort -split ':'
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.ConnectAsync($h, [int]$port).Wait(1000) -and $c.Connected } catch { $false } finally { $c.Dispose() }
}
