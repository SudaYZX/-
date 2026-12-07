[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = 'Stop'
$listener = Get-NetTCPConnection -State Listen -LocalPort 18100 -LocalAddress '127.0.0.1' -ErrorAction SilentlyContinue
if (-not $listener) {
    Write-Output 'No demo listener on 127.0.0.1:18100.'
    return
}

# The venv redirector can sit between the worker and the demo launcher on Windows.
$expectedPython = (Resolve-Path (Join-Path $PSScriptRoot '..\customer-service\.venv\Scripts\python.exe')).Path
$processes = @{}
foreach ($process in Get-CimInstance Win32_Process) {
    $processes[$process.ProcessId] = $process
}
$current = $processes[[uint32]$listener.OwningProcess]
$seenService = $false
while ($current) {
    if ($current.ExecutablePath -eq $expectedPython -and $current.CommandLine -match '-m\s+src\.main') {
        $seenService = $true
    }
    if ($seenService -and $current.Name -eq 'python.exe' -and $current.CommandLine -match '\s+"?dev\.py"?(?:\s+--preview)?\s*$') {
        if ($PSCmdlet.ShouldProcess("Education demo launcher PID $($current.ProcessId)", 'Stop launcher and child services')) {
            taskkill.exe /PID $current.ProcessId /T /F
            if ($LASTEXITCODE -ne 0) { throw 'Failed to stop demo services.' }
        }
        return
    }
    $parent = $processes[$current.ParentProcessId]
    if (-not $parent -or $parent.CreationDate -gt $current.CreationDate) { break }
    $current = $parent
}
throw 'Port 18100 could not be matched to this project demo launcher.'
