# Prepara o Horilla nativo no Windows (sem Docker). Idempotente.
#
#   powershell -ExecutionPolicy Bypass -File tools\horilla\docker\setup.ps1
#
# Passos: escolhe o Python (3.12 a 3.14), cria tools\horilla\.venv, instala os
# requirements, cria docker\.env com segredos locais, baixa o Mailpit oficial,
# roda migrate, collectstatic e compilemessages. Nada e escrito em upstream\.

param([switch]$SkipInstall)

. (Join-Path $PSScriptRoot '_common.ps1')

$MailpitVersion = 'v1.34.1'
$MailpitSha256  = '6a562cb4d37d5806fa024e0614de7513e0b132934d47bd9b249bed1ff31eced3'
$MailpitUrl     = "https://github.com/axllent/mailpit/releases/download/$MailpitVersion/mailpit-windows-amd64.zip"

$timings = [ordered]@{}
function Measure-Step([string]$name, [scriptblock]$block) {
    Write-Host "==> $name" -ForegroundColor Cyan
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    & $block
    $sw.Stop()
    $timings[$name] = [math]::Round($sw.Elapsed.TotalSeconds, 1)
}

function Find-Python {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.12', '3.13', '3.14') { $candidates += , @('py', "-$v") }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) { $candidates += , @('python') }
    foreach ($c in $candidates) {
        $exe = $c[0]; $rest = @($c | Select-Object -Skip 1)
        $out = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out -in @('3.12', '3.13', '3.14')) { return , $c }
    }
    throw 'Nenhum Python entre 3.12 e 3.14 encontrado. Instale o Python 3.12 ou 3.13 (python.org ou winget install Python.Python.3.13).'
}

function New-Secret([int]$length, [string]$alphabet) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] $length
    $rng.GetBytes($bytes)
    -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

Measure-Step 'venv e requirements' {
    if (-not (Test-Path $VenvPython)) {
        $py = Find-Python
        $exe = $py[0]; $rest = @($py | Select-Object -Skip 1)
        Write-Host "Criando venv com: $($py -join ' ')"
        & $exe @rest -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o venv.' }
    }
    if (-not $SkipInstall) {
        $env:PYTHONDONTWRITEBYTECODE = '1'
        & $VenvPython -m pip install --upgrade pip
        & $VenvPython -m pip install --no-compile -r (Join-Path $UpstreamDir 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'pip install falhou.' }
    }
}

Measure-Step '.env local' {
    if (-not (Test-Path $EnvFile)) {
        $hex = '0123456789abcdef'
        $any = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#%^*-_=+'
        $text = Get-Content -LiteralPath (Join-Path $DockerDir '.env.example') -Raw -Encoding UTF8
        $text = $text -replace '(?m)^SECRET_KEY=gerar', ('SECRET_KEY=' + (New-Secret 60 $any))
        $text = $text -replace '(?m)^DB_INIT_PASSWORD=gerar', ('DB_INIT_PASSWORD=' + (New-Secret 48 $hex))
        [System.IO.File]::WriteAllText($EnvFile, $text, (New-Object System.Text.UTF8Encoding $false))
        Write-Host "Criado $EnvFile (segredos locais gerados; o arquivo fica fora do git)."
    } else {
        Write-Host "$EnvFile ja existe; mantido."
    }
    Import-HorillaEnv
}

Measure-Step 'Mailpit' {
    $dir = Get-RuntimeDir 'bin\mailpit'
    $exe = Join-Path $dir 'mailpit.exe'
    if (-not (Test-Path $exe)) {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $zip = Join-Path $dir 'mailpit-windows-amd64.zip'
        Invoke-WebRequest -UseBasicParsing -Uri $MailpitUrl -OutFile $zip
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLower()
        if ($hash -ne $MailpitSha256) { Remove-Item $zip; throw "SHA256 do Mailpit nao confere ($hash)." }
        Expand-Archive -LiteralPath $zip -DestinationPath $dir -Force
    }
    & $exe version
}

Measure-Step 'traducoes (.po copiados para runtime\locale)' {
    $dest = Get-RuntimeDir 'locale'
    Get-ChildItem -LiteralPath $dest -Directory | Remove-Item -Recurse -Force
    $localeDirs = Get-ChildItem -LiteralPath $UpstreamDir -Directory -Recurse -Filter 'locale' |
        Where-Object { $_.FullName -notmatch '\\(node_modules|\.git)\\' }
    foreach ($ld in $localeDirs) {
        $rel = $ld.Parent.FullName.Substring($UpstreamDir.Length).Trim('\') -replace '\\', '__'
        foreach ($po in Get-ChildItem -LiteralPath $ld.FullName -Recurse -Filter '*.po') {
            $target = Join-Path (Join-Path $dest $rel) $po.FullName.Substring($ld.FullName.Length).Trim('\')
            New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
            Copy-Item -LiteralPath $po.FullName -Destination $target
        }
        Write-Host "  $rel <- $($ld.FullName.Substring($UpstreamDir.Length + 1))"
    }
    # Catalogo proprio (spike S14). native_settings.py poe runtime\locale\custom primeiro.
    $customLocale = Join-Path $HorillaDir 'custom\locale'
    if (Test-Path $customLocale) {
        foreach ($po in Get-ChildItem -LiteralPath $customLocale -Recurse -Filter '*.po') {
            $target = Join-Path (Join-Path $dest 'custom') $po.FullName.Substring($customLocale.Length).Trim('\')
            New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
            Copy-Item -LiteralPath $po.FullName -Destination $target
        }
        Write-Host '  custom <- custom\locale'
    }
}

foreach ($sub in 'db', 'media', 'staticfiles', 'logs') { Get-RuntimeDir $sub | Out-Null }

Measure-Step 'migrate' { Invoke-Manage migrate --noinput }
Measure-Step 'collectstatic' { Invoke-Manage collectstatic --noinput }
Measure-Step 'compilemessages' {
    if (-not (Get-Command msgfmt -ErrorAction SilentlyContinue)) {
        throw 'compilemessages precisa do msgfmt (GNU gettext), que nao esta no PATH. Instale o gettext para Windows e rode setup.ps1 -SkipInstall de novo. Veja docker\README.md.'
    }
    # cwd = runtime\ (Invoke-Manage): so compila o que esta em LOCALE_PATHS, fora de upstream\.
    Invoke-Manage compilemessages
}
Measure-Step 'tours em pt-BR (custom\tours)' {
    # Idempotente: so troca o texto que ainda esta igual ao ingles do upstream.
    $toursScript = Join-Path $HorillaDir 'custom\tours\apply_tours_ptbr.py'
    $toursJson = Join-Path $HorillaDir 'custom\tours\tours_pt_BR.json'
    if ((Test-Path $toursScript) -and (Test-Path $toursJson)) {
        Push-Location (Get-RuntimeDir '')
        try {
            & $VenvPython $toursScript $UpstreamDir $toursJson
            if ($LASTEXITCODE -ne 0) { throw 'apply_tours_ptbr.py falhou.' }
        } finally { Pop-Location }
    }
}

Write-Host ''
Write-Host 'Tempos (s):' -ForegroundColor Green
$timings.GetEnumerator() | ForEach-Object { '{0,-48} {1,7}' -f $_.Key, $_.Value } | Write-Host
Write-Host 'Pronto. Suba com: powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 up'
