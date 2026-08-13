param(
    [Parameter(Mandatory=$true)][string]$Distro,
    [Parameter(Mandatory=$true)][string]$ResultPath
)

$ErrorActionPreference = 'Stop'
$steps = New-Object System.Collections.Generic.List[object]
$started = (Get-Date).ToUniversalTime().ToString('o')
$vhd = ''

function Add-Step([string]$Name, [bool]$Ok, [string]$Detail) {
    $steps.Add([ordered]@{ name=$Name; ok=$Ok; detail=$Detail; at=(Get-Date).ToUniversalTime().ToString('o') })
}

function Save-Result([bool]$Ok, [string]$Stage, [string]$VhdPath, [string]$ErrorText='') {
    $payload = [ordered]@{
        ok = $Ok
        stage = $Stage
        distro = $Distro
        vhd_path = $VhdPath
        error = $ErrorText
        started_at = $started
        finished_at = (Get-Date).ToUniversalTime().ToString('o')
        steps = $steps
    }
    $parent = Split-Path -Parent $ResultPath
    if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    $payload | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $ResultPath -Encoding UTF8
}

function Resolve-DistroVhd([string]$Name) {
    $registryRoot = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
    if (Test-Path $registryRoot) {
        foreach ($key in Get-ChildItem $registryRoot -ErrorAction SilentlyContinue) {
            $row = Get-ItemProperty $key.PSPath -ErrorAction SilentlyContinue
            if ($row -and ([string]$row.DistributionName).Trim() -ieq $Name) {
                $base = [Environment]::ExpandEnvironmentVariables([string]$row.BasePath)
                if ($base.StartsWith('\\?\')) { $base = $base.Substring(4) }
                $candidate = Join-Path $base 'ext4.vhdx'
                if (Test-Path -LiteralPath $candidate) { return (Get-Item -LiteralPath $candidate).FullName }
            }
        }
    }

    $candidates = @()
    $modern = Join-Path $env:LOCALAPPDATA 'wsl'
    if (Test-Path $modern) {
        $candidates += @(Get-ChildItem -LiteralPath $modern -Filter 'ext4.vhdx' -Recurse -File -ErrorAction SilentlyContinue)
    }
    $packages = Join-Path $env:LOCALAPPDATA 'Packages'
    if (Test-Path $packages) {
        $candidates += @(Get-ChildItem -LiteralPath $packages -Filter 'ext4.vhdx' -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match 'CanonicalGroupLimited' })
    }
    $unique = @($candidates | Sort-Object FullName -Unique)
    if ($unique.Count -eq 1) { return $unique[0].FullName }
    throw "Cannot map WSL distribution '$Name' to one ext4.vhdx safely (candidates=$($unique.Count))."
}

function Invoke-DiskPartDetach([string]$VhdPath) {
    $scriptPath = Join-Path $env:TEMP ("enterprise-sales-ai-diskpart-{0}.txt" -f [Guid]::NewGuid().ToString('N'))
    try {
        $commands = @(
            ('select vdisk file="{0}"' -f $VhdPath),
            'detail vdisk',
            'detach vdisk noerr',
            'detail vdisk'
        )
        [System.IO.File]::WriteAllLines($scriptPath, $commands, [System.Text.Encoding]::Unicode)
        $text = (& diskpart.exe /s $scriptPath 2>&1 | Out-String)
        return $text.Trim()
    }
    finally {
        Remove-Item -LiteralPath $scriptPath -Force -ErrorAction SilentlyContinue
    }
}

try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Administrator elevation is required for WSL VHDX recovery.'
    }

    $vhd = Resolve-DistroVhd $Distro
    Add-Step 'resolve_vhdx' $true $vhd

    # Target only the selected Linux distribution first. This is safe even when it is already stopped.
    $terminateText = (& wsl.exe --terminate $Distro 2>&1 | Out-String).Trim()
    Add-Step 'terminate_distribution' ($LASTEXITCODE -eq 0) $terminateText
    Start-Sleep -Seconds 2

    # A stale HCS attachment can survive a normal WSL terminate. Stop WslService so no new mount
    # can race with DiskPart while the exact backing VHDX is being detached.
    Stop-Service -Name 'WslService' -Force -ErrorAction Stop
    $service = Get-Service -Name 'WslService'
    $service.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Stopped, [TimeSpan]::FromSeconds(15))
    Add-Step 'stop_wsl_service' $true 'WslService stopped'

    $diskpartText = Invoke-DiskPartDetach $vhd
    Add-Step 'detach_vhdx' $true $diskpartText

    Start-Service -Name 'WslService' -ErrorAction Stop
    $service = Get-Service -Name 'WslService'
    $service.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Running, [TimeSpan]::FromSeconds(15))
    Add-Step 'start_wsl_service' $true 'WslService running'
    Start-Sleep -Seconds 2

    $healthText = (& wsl.exe -d $Distro -u root -- /bin/true 2>&1 | Out-String).Trim()
    $healthy = ($LASTEXITCODE -eq 0)
    Add-Step 'healthcheck' $healthy $healthText
    if (-not $healthy) {
        Save-Result $false 'healthcheck_after_repair' $vhd $healthText
        exit 4
    }

    Save-Result $true 'completed' $vhd ''
    exit 0
}
catch {
    try {
        $service = Get-Service -Name 'WslService' -ErrorAction SilentlyContinue
        if ($service -and $service.Status -ne 'Running') { Start-Service -Name 'WslService' -ErrorAction SilentlyContinue }
    } catch {}
    $message = $_.Exception.Message
    Add-Step 'exception' $false $message
    Save-Result $false 'exception' $vhd $message
    exit 5
}
