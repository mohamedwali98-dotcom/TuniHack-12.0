# One-command install of Defendet with Docker. Usage: .\install.ps1 [-DryRun]
# -DryRun prints what would happen and changes nothing.
param([switch]$DryRun)

$ErrorActionPreference = 'Continue'
Set-Location -Path $PSScriptRoot

function Say([string]$m) { Write-Host $m }

# 1. Docker
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Say 'Docker is not installed. Install Docker Desktop, then run this again.'
    exit 1
}
& docker compose version *> $null
if ($LASTEXITCODE -ne 0) {
    Say "The 'docker compose' command is missing. Update Docker Desktop, then run this again."
    exit 1
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Say 'Docker is installed but not running. Start Docker Desktop, wait until it is ready, then run this again.'
    exit 1
}
Say 'Docker is ready.'

# 2. .env
$envPath = Join-Path $PSScriptRoot '.env'
if (-not (Test-Path $envPath)) {
    if (-not (Test-Path (Join-Path $PSScriptRoot '.env.example'))) {
        Say 'Cannot find .env.example. Run this from the Defendet folder.'
        exit 1
    }
    if ($DryRun) { Say '[dry run] would create .env from .env.example' }
    else { Copy-Item (Join-Path $PSScriptRoot '.env.example') $envPath; Say 'Created .env from .env.example' }
}
else {
    Say '.env already exists, leaving it as it is.'
}

# 3. owner key (never printed)
$hasKey = $false
if (Test-Path $envPath) {
    foreach ($line in (Get-Content $envPath)) { if ($line -match '^DEFENDET_OWNER_KEY=\S+') { $hasKey = $true } }
}
if ($hasKey) {
    Say 'Owner key already set in .env.'
}
elseif ($DryRun) {
    Say '[dry run] would generate an owner key and save it in .env'
}
else {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $key = ($bytes | ForEach-Object { $_.ToString('x2') }) -join ''
    $kept = @(Get-Content $envPath | Where-Object { $_ -notmatch '^DEFENDET_OWNER_KEY=\s*$' })
    $kept += "DEFENDET_OWNER_KEY=$key"
    [System.IO.File]::WriteAllText($envPath, (($kept -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))
    $key = $null
    Say 'Owner key saved in .env (keep it secret)'
}

# 4. start
if ($DryRun) {
    Say '[dry run] would run: docker compose up -d --build'
    Say '[dry run] would wait up to 120 s for http://localhost:8400/healthz'
}
else {
    & docker compose up -d --build
    if ($LASTEXITCODE -ne 0) {
        Say 'docker compose failed. Read the messages above, fix the cause, then run this again.'
        exit 1
    }
    Say 'Waiting for the dashboard (up to 120 s)...'
    $ok = $false
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $r = Invoke-WebRequest -Uri 'http://localhost:8400/healthz' -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) { $ok = $true; break }
        }
        catch { }
        Start-Sleep -Seconds 2
    }
    if (-not $ok) {
        Say "The dashboard did not answer within 120 s. Run 'docker compose logs' to see why."
        exit 1
    }
}

Say ''
if ($DryRun) { Say '[dry run] nothing was started. After a real run, the dashboard is at http://localhost:8400' }
else { Say 'Defendet is running. Dashboard: http://localhost:8400' }
Say ''
Say "Paste these three addresses into the bank's systems (replace localhost with this server's name if they run elsewhere):"
Say '  Chatbots and RAG:  OPENAI_BASE_URL=http://localhost:8100/v1'
Say '  Agents:            TOOLS_BASE_URL=http://localhost:8200   (and send header X-Defendet-User: <customer id>)'
Say '  ML team:           HF_ENDPOINT=http://localhost:8300'

# 5. Defendet command, so IT can find and switch these addresses: defendet connect
Say ''
if (Get-Command uv -ErrorAction SilentlyContinue) {
    if ($DryRun) { Say '[dry run] would run: uv tool install --editable . --force' }
    else {
        & uv tool install --editable . --force *> $null
        if ($LASTEXITCODE -eq 0) { Say 'Or let Defendet find and switch them on this server: defendet connect' }
        else { Say 'Could not install Defendet command. To try again: uv tool install --editable .' }
    }
}
else {
    Say "To let Defendet find and switch them on this server, install uv, run 'uv tool install --editable .' here, then: defendet connect"
}
exit 0
