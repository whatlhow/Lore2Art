$ErrorActionPreference = 'Stop'
try {
    $workspace = Split-Path -Parent $PSScriptRoot
    $launcher = Join-Path $workspace 'skills\lore2art\start-ui.py'
    $legacy = Join-Path $workspace 'skills\lore2art\scripts\lore.py'
    $listeners = @(Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue)
    if (-not $listeners.Count) {
        Write-Host 'Lore2Art is already stopped.'
        exit 0
    }
    foreach ($processId in ($listeners.OwningProcess | Select-Object -Unique)) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$processId"
        $command = [string]$process.CommandLine
        $normalized = $command.Replace('/', '\')
        $isPython = $process.Name -match '^python(?:w|[0-9.]*)?\.exe$'
        $isLauncher = $normalized.Contains($launcher) -or
            ($normalized.Contains('skills\lore2art\start-ui.py') -and $normalized.Contains($workspace))
        $isLegacy = ($normalized.Contains($legacy) -or
            ($normalized.Contains('skills\lore2art\scripts\lore.py') -and $normalized.Contains($workspace))) -and
            $command -match '\bserve\b'
        if (-not $isPython -or -not ($isLauncher -or $isLegacy)) {
            throw 'Port 8765 belongs to an unrecognized process. It was NOT stopped.'
        }
        Stop-Process -Id $processId
        Write-Host "Stopped Lore2Art (PID $processId). Your library files are retained."
    }
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
