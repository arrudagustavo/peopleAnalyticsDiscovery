# Coloca o Horilla local online por um tunel da Cloudflare, para o time avaliar.
#
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\online.ps1 up
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\online.ps1 status
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\online.ps1 down
#
# O Horilla continua ligado so em 127.0.0.1; o cloudflared abre uma conexao de saida
# ate a Cloudflare, que entrega o link https. Nenhuma porta e aberta no roteador.
#
# Dois modos:
# - Tunel rapido (padrao): link aleatorio *.trycloudflare.com, sem conta. Muda a cada "up".
# - Tunel nomeado: com CLOUDFLARE_TUNNEL_TOKEN e HORILLA_PUBLIC_HOST no docker\.env, usa o
#   tunel criado no painel da Cloudflare (Zero Trust > Networks > Tunnels), com endereco fixo.
#
# "up" reinicia o Horilla em modo online (DEBUG=False, so os hosts do tunel) e prepara o
# login de avaliacao (online_user.py). "down" derruba o tunel e volta ao modo local.
# Arquivo em ASCII de proposito (Windows PowerShell 5.1).

param([Parameter(Mandatory = $true)][ValidateSet('up', 'down', 'status')][string]$Action)

. (Join-Path $PSScriptRoot '_common.ps1')
Import-HorillaEnv

$CloudflaredVersion = '2026.11.1'
$CloudflaredSha256  = '341deda3db5ec498a0482254d6c38c0b7cf01a30c37bb5dd95d2216d08955e35'
$CloudflaredUrl     = "https://github.com/cloudflare/cloudflared/releases/download/$CloudflaredVersion/cloudflared-windows-amd64.exe"

$runPs1  = Join-Path $PSScriptRoot 'run.ps1'
$urlFile = Join-Path $env:HORILLA_RUNTIME_DIR 'online-url.txt'

function Invoke-Run([string]$action) {
    # Processo separado: ele le o .env de novo e herda HORILLA_ONLINE_MODE deste.
    & powershell -NoProfile -ExecutionPolicy Bypass -File $runPs1 $action
    if ($LASTEXITCODE -ne 0) { throw "run.ps1 $action falhou." }
}

function Get-Cloudflared {
    $dir = Get-RuntimeDir "bin\cloudflared\$CloudflaredVersion"
    $exe = Join-Path $dir 'cloudflared.exe'
    if (-not (Test-Path $exe)) {
        Write-Host "==> baixando cloudflared $CloudflaredVersion (release oficial no GitHub)"
        $tmp = "$exe.download"
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $CloudflaredUrl -OutFile $tmp -UseBasicParsing
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $tmp).Hash.ToLower()
        if ($hash -ne $CloudflaredSha256) { Remove-Item $tmp; throw "SHA256 do cloudflared nao confere ($hash)." }
        Move-Item -LiteralPath $tmp -Destination $exe
    }
    return $exe
}

# Usuario e senha do login de avaliacao: gerados uma vez e guardados no .env (fora do git).
function Initialize-EvalLogin {
    $novas = @()
    if (-not $env:HORILLA_EVAL_USER) {
        $env:HORILLA_EVAL_USER = 'avaliacao'
        $novas += "HORILLA_EVAL_USER=$($env:HORILLA_EVAL_USER)"
    }
    if (-not $env:HORILLA_EVAL_PASSWORD) {
        # Sem caracteres ambiguos (0/O, 1/l/I), para ditar ou copiar sem erro.
        $alfabeto = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        $bytes = New-Object byte[] 16
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $env:HORILLA_EVAL_PASSWORD = -join ($bytes | ForEach-Object { $alfabeto[$_ % $alfabeto.Length] })
        $novas += "HORILLA_EVAL_PASSWORD=$($env:HORILLA_EVAL_PASSWORD)"
    }
    if ($novas) {
        Add-Content -LiteralPath $EnvFile -Encoding UTF8 -Value (@('', '# Login de avaliacao do modo online (online.ps1). Gerado; fora do git.') + $novas)
        Write-Host "  login de avaliacao gravado em docker\.env"
    }
    Push-Location (Get-RuntimeDir '')
    try {
        & $VenvPython (Join-Path $PSScriptRoot 'online_user.py') $UpstreamDir
        if ($LASTEXITCODE -ne 0) { throw 'online_user.py falhou.' }
    } finally { Pop-Location }
}

switch ($Action) {
    'up' {
        $exe = Get-Cloudflared
        Write-Host '==> login de avaliacao'
        Initialize-EvalLogin

        Write-Host '==> reiniciando o Horilla em modo online'
        $env:HORILLA_ONLINE_MODE = '1'
        Invoke-Run 'down'
        Invoke-Run 'up'

        Write-Host '==> abrindo o tunel'
        # Um cloudflared que este script nao controla (de um "up" antigo, por exemplo) seguraria
        # o log e serviria um link velho, que a Cloudflare ja apagou.
        $soltos = @(Get-Process cloudflared -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne (Get-ServicePid 'tunnel') })
        if ($soltos) {
            throw ("Ja existe um cloudflared rodando fora do controle deste script (PID {0}). {1}" -f (($soltos | ForEach-Object Id) -join ', '), $AdminHint)
        }
        $origem = "http://$($env:HORILLA_BIND)"
        if ($env:CLOUDFLARE_TUNNEL_TOKEN) {
            if (-not $env:HORILLA_PUBLIC_HOST) { throw 'Com CLOUDFLARE_TUNNEL_TOKEN, defina tambem HORILLA_PUBLIC_HOST no .env.' }
            # O token vai pela variavel TUNNEL_TOKEN, que o cloudflared le, e nao pela linha de comando.
            $env:TUNNEL_TOKEN = $env:CLOUDFLARE_TUNNEL_TOKEN
            Start-HorillaService 'tunnel' $exe @('tunnel', '--no-autoupdate', 'run')
            $url = "https://$($env:HORILLA_PUBLIC_HOST)"
            Write-Host "  tunel nomeado: no painel da Cloudflare, o hostname publico precisa apontar para $origem"
        } else {
            Start-HorillaService 'tunnel' $exe @('tunnel', '--no-autoupdate', '--url', $origem)
            $log = Join-Path (Get-RuntimeDir 'logs') 'tunnel.err.log'
            $url = $null
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            while (-not $url -and $sw.Elapsed.TotalSeconds -lt 60) {
                Start-Sleep -Milliseconds 500
                if (-not (Get-ServicePid 'tunnel')) { throw "O cloudflared parou antes de entregar o link. Veja $log" }
                if (Test-Path $log) {
                    $m = Select-String -LiteralPath $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
                    if ($m) { $url = $m.Matches[0].Value }
                }
            }
            if (-not $url) { throw "O tunel nao entregou o link em 60 s. Veja $log" }
        }
        Set-Content -LiteralPath $urlFile -Value $url
        # O link novo leva alguns segundos para existir no DNS: so anuncia quando responde.
        if ($env:CLOUDFLARE_TUNNEL_TOKEN) {
            $ok = $false
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            while (-not $ok -and $sw.Elapsed.TotalSeconds -lt 120) {
                try { $ok = (Invoke-WebRequest -Uri "$url/login/" -UseBasicParsing -TimeoutSec 10).StatusCode -eq 200 }
                catch { Start-Sleep -Seconds 3 }
            }
        } else {
            $ok = Test-PublicLink $url 120
        }
        if (-not $ok) { Write-Warning "O link ainda nao respondeu em 120 s; tente abrir em alguns minutos. Se nesta maquina ele nao abrir e em outra sim, rode: ipconfig /flushdns" }
        Write-Host ''
        Write-Host "Horilla online em $url" -ForegroundColor Green
        Write-Host "Login de avaliacao: usuario e senha em HORILLA_EVAL_USER e HORILLA_EVAL_PASSWORD (docker\.env)."
        Write-Host 'O link funciona enquanto este computador estiver ligado e o tunel rodando.'
    }
    'down' {
        Write-Host '==> derrubando o tunel e voltando ao modo local'
        $env:HORILLA_ONLINE_MODE = '0'
        Invoke-Run 'down'
        Invoke-Run 'up'
    }
    'status' {
        Invoke-Run 'status'
    }
}
