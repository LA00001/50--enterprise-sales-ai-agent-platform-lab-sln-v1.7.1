param(
    [Parameter(Mandatory=$true)][string]$RepairScript,
    [Parameter(Mandatory=$true)][string]$Distro,
    [Parameter(Mandatory=$true)][string]$ResultPath
)

$ErrorActionPreference = 'Stop'
$powerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$argumentList = @(
    '-NoProfile',
    '-ExecutionPolicy', 'Bypass',
    '-File', ('"{0}"' -f $RepairScript),
    '-Distro', ('"{0}"' -f $Distro),
    '-ResultPath', ('"{0}"' -f $ResultPath)
)

try {
    $process = Start-Process -FilePath $powerShell -ArgumentList $argumentList -Verb RunAs -Wait -PassThru
    exit $process.ExitCode
}
catch {
    $payload = [ordered]@{
        ok = $false
        stage = 'elevation'
        distro = $Distro
        error = $_.Exception.Message
    }
    $parent = Split-Path -Parent $ResultPath
    if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    $payload | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $ResultPath -Encoding UTF8
    exit 1223
}
