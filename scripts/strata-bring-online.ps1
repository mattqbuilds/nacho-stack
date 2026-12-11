<#
.SYNOPSIS
    Bring the Strata Qwen4 runtime + Hermes desktop online. Idempotent: only
    starts the runtime if it isn't already ready, so it is safe to re-run.

.NOTES
    Profile : launch-ud-iq4_xs-128k   (runtime instance name; verified 'ready')
    Health  : http://127.0.0.1:8080/health
    Run with: powershell -ExecutionPolicy Bypass -File strata-bring-online.ps1

    Exit code: 0 = health probe ok, 1 = health probe failed.
#>
$ErrorActionPreference = "Continue"

$strata    = "$env:LOCALAPPDATA\Strata\terminal\current\bin\strata.cmd"
$profileId = "launch-ud-iq4_xs-128k"
$hermesExe = "$env:LOCALAPPDATA\hermes\hermes-agent\apps\desktop\release\win-unpacked\Hermes.exe"
$healthUri = "http://127.0.0.1:8080/health"

# --- 1. Start the runtime only if it isn't already ready -------------------
$raw    = & $strata runtime status --profile $profileId --json 2>$null
$status = $null
if ($raw) { try { $status = $raw | ConvertFrom-Json } catch { $status = $null } }

if ($status -and $status.state -eq "ready") {
    Write-Host "[strata] already ready (instance $($status.instance_id)) - skipping start."
} else {
    $prior = if ($status) { $status.state } else { "unknown" }
    Write-Host "[strata] not ready (state: $prior) - starting runtime..."
    & $strata runtime start --profile $profileId --wait 180
}

# --- 2. Report + verify ----------------------------------------------------
& $strata runtime status --profile $profileId
& $strata runtime verify  --profile $profileId

# --- 3. Confirm port 8080 is listening ------------------------------------
Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess | Format-Table -AutoSize

# --- 4. Health probe (plain URL - no paste artifacts) ---------------------
$healthy = $false
try {
    $h = Invoke-RestMethod -Uri $healthUri -TimeoutSec 10
    $healthy = ($h.status -eq "ok")
    Write-Host ("[health] status={0} loaded={1} model={2} ctx={3}" -f $h.status, $h.loaded, $h.model, $h.max_context)
} catch {
    Write-Host "[health] PROBE FAILED: $_"
}

# --- 5. Hermes desktop: launch only if not already running ----------------
if (-not (Test-Path $hermesExe)) {
    Write-Host "[hermes] WARNING: Hermes.exe not found at $hermesExe"
} elseif (Get-Process -Name "Hermes" -ErrorAction SilentlyContinue) {
    Write-Host "[hermes] already running."
} else {
    Start-Process -FilePath $hermesExe
    Write-Host "[hermes] launched."
}

# --- 6. Summary ------------------------------------------------------------
if ($healthy) {
    Write-Host "`n== ALL ONLINE ==" -ForegroundColor Green
    exit 0
} else {
    Write-Host "`n== CHECK FAILURES ABOVE ==" -ForegroundColor Yellow
    exit 1
}