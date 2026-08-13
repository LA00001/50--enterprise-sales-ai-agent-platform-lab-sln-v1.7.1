param(
    [string]$ProjectRoot = $PSScriptRoot
)

$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"

function Write-Section([string]$Text) {
    Write-Host ""
    Write-Host ("=" * 72)
    Write-Host $Text
    Write-Host ("=" * 72)
}

function Save-Command {
    param(
        [Parameter(Mandatory=$true)][string]$Name,
        [Parameter(Mandatory=$true)][scriptblock]$Command,
        [Parameter(Mandatory=$true)][string]$OutputFile
    )

    $started = Get-Date
    Write-Host ("  -> {0}..." -f $Name)

    try {
        & $Command 2>&1 | Out-String -Width 500 | Set-Content -Path $OutputFile -Encoding UTF8
        $elapsed = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
        Write-Host ("     OK: {0} sec -> {1}" -f $elapsed, (Split-Path -Leaf $OutputFile))
    }
    catch {
        $elapsed = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
        ("ERROR running {0}: {1}" -f $Name, $_.Exception.Message) |
            Set-Content -Path $OutputFile -Encoding UTF8
        Write-Host ("     ERROR after {0} sec: {1}" -f $elapsed, $_.Exception.Message)
    }
}

function Copy-RecentFiles {
    param(
        [string]$Source,
        [string]$Destination,
        [int]$Limit = 250
    )
    if (-not (Test-Path $Source)) { return }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null

    Get-ChildItem -Path $Source -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object {
            ($_.Length -lt 100MB) -and
            ($_.FullName -notmatch "\\(\.venv|venv|node_modules|\.git)\\")
        } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First $Limit |
        ForEach-Object {
            try {
                $relative = $_.FullName.Substring($Source.Length).TrimStart('\')
                $target = Join-Path $Destination $relative
                $targetDir = Split-Path -Parent $target
                New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
                Copy-Item -LiteralPath $_.FullName -Destination $target -Force
            } catch {
                Add-Content -Path (Join-Path $Destination "_copy-errors.txt") -Value $_.Exception.Message
            }
        }
}

function Copy-CompleteTree {
    param(
        [Parameter(Mandatory=$true)][string]$Source,
        [Parameter(Mandatory=$true)][string]$Destination
    )
    if (-not (Test-Path $Source)) { return }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    Get-ChildItem -LiteralPath $Source -Recurse -File -Force -ErrorAction SilentlyContinue |
        ForEach-Object {
            try {
                $relative = $_.FullName.Substring($Source.Length).TrimStart('\')
                $target = Join-Path $Destination $relative
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
                Copy-Item -LiteralPath $_.FullName -Destination $target -Force
            } catch {
                Add-Content -Path (Join-Path $Destination "_copy-errors.txt") -Value ("{0}: {1}" -f $_.FullName, $_.Exception.Message)
            }
        }
}

function Redact-TextFile {
    param([string]$Path)
    try {
        if ((Get-Item $Path).Length -gt 30MB) { return }
        # Windows PowerShell 5.1 treats UTF-8 without BOM as the active ANSI
        # code page when Get-Content has no explicit encoding. Most application
        # JSONL files are BOM-less UTF-8, so that path corrupted Cyrillic before
        # redaction. .NET detects BOMs and otherwise uses UTF-8 here.
        $text = [System.IO.File]::ReadAllText($Path)
        $text = $text -replace '(?im)(authorization\s*:\s*bearer\s+)[^\s"]+', '$1<REDACTED>'
        $text = $text -replace '(?im)((?:api[_-]?key|gateway[_-]?api[_-]?key|remote[_-]?api[_-]?key|token|secret)\s*["'']?\s*[:=]\s*["'']?)[^"''\s,}]+', '$1<REDACTED>'
        $text = $text -replace '\bhf_[A-Za-z0-9]{12,}\b', '<REDACTED_HF_TOKEN>'
        $text = $text -replace '\bsk-[A-Za-z0-9_-]{12,}\b', '<REDACTED_API_KEY>'
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($Path, $text, $utf8NoBom)
    } catch {}
}

function Resolve-LmsCli {
    $command = Get-Command lms -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($candidate in @(
        (Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"),
        (Join-Path $env:USERPROFILE ".lmstudio\bin\lms.cmd")
    )) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$logsRoot = Join-Path $env:LOCALAPPDATA "EnterpriseSalesAIAgentLab\logs"
$diagnosticsDestination = Join-Path $logsRoot "diagnostics\v1.7.1"
$root = Join-Path ([System.IO.Path]::GetTempPath()) ("SalesAI-Diagnostics-v1.7.1-" + $stamp)
New-Item -ItemType Directory -Force -Path $diagnosticsDestination | Out-Null
New-Item -ItemType Directory -Force -Path $root | Out-Null

$collectorLog = Join-Path $root "collector.log"
try { Start-Transcript -Path $collectorLog -Force | Out-Null } catch {}

Write-Section "1/10 Windows and hardware"
Save-Command -Name "systeminfo" -OutputFile (Join-Path $root "windows-systeminfo.txt") -Command { systeminfo }
Save-Command -Name "computer system" -OutputFile (Join-Path $root "windows-memory.txt") -Command {
    Get-CimInstance Win32_ComputerSystem |
        Select-Object Manufacturer,Model,TotalPhysicalMemory,NumberOfLogicalProcessors
    Get-CimInstance Win32_OperatingSystem |
        Select-Object Caption,Version,BuildNumber,LastBootUpTime,FreePhysicalMemory,TotalVisibleMemorySize,SizeStoredInPagingFiles,FreeSpaceInPagingFiles
    Get-CimInstance Win32_PageFileUsage |
        Select-Object Name,AllocatedBaseSize,CurrentUsage,PeakUsage
}
Save-Command -Name "GPU" -OutputFile (Join-Path $root "windows-gpu.txt") -Command {
    Get-CimInstance Win32_VideoController |
        Select-Object Name,AdapterRAM,DriverVersion,Status
}
Save-Command -Name "CPU RAM disk and network counters" -OutputFile (Join-Path $root "windows-resource-counters.txt") -Command {
    "=== CPU ==="
    Get-CimInstance Win32_Processor | Select-Object Name,LoadPercentage,NumberOfCores,NumberOfLogicalProcessors
    "=== RAM and page file ==="
    Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize,FreePhysicalMemory,SizeStoredInPagingFiles,FreeSpaceInPagingFiles
    "=== Disk capacity ==="
    Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | Select-Object DeviceID,VolumeName,Size,FreeSpace
    "=== Disk IO rate ==="
    Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk | Where-Object { $_.Name -eq '_Total' } |
        Select-Object DiskBytesPersec,DiskReadBytesPersec,DiskWriteBytesPersec,PercentDiskTime
    "=== Network cumulative ==="
    Get-NetAdapterStatistics -ErrorAction SilentlyContinue | Select-Object Name,ReceivedBytes,SentBytes,ReceivedUnicastPackets,SentUnicastPackets
    "=== Network rate ==="
    Get-CimInstance Win32_PerfFormattedData_Tcpip_NetworkInterface |
        Select-Object Name,BytesTotalPersec,BytesReceivedPersec,BytesSentPersec
    "=== GPU engine sample ==="
    try {
        (Get-Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval 1 -MaxSamples 1).CounterSamples |
            Sort-Object CookedValue -Descending | Select-Object -First 30 Path,CookedValue
    } catch { "GPU performance counters unavailable: $($_.Exception.Message)" }
}
Save-Command -Name "installation roots and ownership" -OutputFile (Join-Path $root "installation-roots.txt") -Command {
    $managed = Join-Path $env:LOCALAPPDATA "EnterpriseSalesAIAgentLab"
    "project_root=$ProjectRoot"
    "managed_windows_root=$managed"
    "managed_python_venv=$(Join-Path $managed 'runtime\python-venv')"
    "managed_logs=$(Join-Path $managed 'logs')"
    "managed_state=$(Join-Path $managed 'state')"
    "wsl_runtime=`$HOME/.enterprise-sales-ai/vllm-cpu"
    "=== executable resolution ==="
    Get-Command python,py,wsl,ollama,lms -ErrorAction SilentlyContinue | Select-Object Name,Source,Version
    "=== managed root files ==="
    Get-ChildItem -LiteralPath $managed -Force -ErrorAction SilentlyContinue |
        Select-Object FullName,PSIsContainer,Length,CreationTimeUtc,LastWriteTimeUtc
    "NOTE: Windows/WSL, Ollama, LM Studio and Docker are externally managed components; see installation receipts under logs\v1.7.1\installations."
}

Write-Section "2/10 WSL status"
Save-Command -Name "wsl version" -OutputFile (Join-Path $root "wsl-version.txt") -Command { wsl.exe --version }
Save-Command -Name "wsl status" -OutputFile (Join-Path $root "wsl-status.txt") -Command { wsl.exe --status }
Save-Command -Name "wsl list" -OutputFile (Join-Path $root "wsl-list.txt") -Command { wsl.exe -l -v }

$distroNames = @()
try {
    $distroNames = @(wsl.exe -l -q 2>$null | ForEach-Object { $_.Trim([char]0).Trim() } | Where-Object { $_ })
} catch {}
$distro = if ($distroNames -contains "Ubuntu-24.04") { "Ubuntu-24.04" } elseif ($distroNames.Count -gt 0) { $distroNames[0] } else { "" }
("selected_distro={0}" -f $distro) | Set-Content -Path (Join-Path $root "selected-distro.txt") -Encoding UTF8

Write-Section "3/10 Windows processes and ports"
Save-Command -Name "processes" -OutputFile (Join-Path $root "windows-processes.txt") -Command {
    Get-Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessName -match 'wsl|vmmem|python|vllm|ollama|lmstudio|node|uvicorn|dotnet' } |
        Select-Object ProcessName,Id,CPU,WorkingSet64,PrivateMemorySize64,StartTime
}
Save-Command -Name "process command lines" -OutputFile (Join-Path $root "windows-process-command-lines.txt") -Command {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match 'vmmem|wsl|vllm|ollama|lmstudio|llama|llmster|python' } |
        Select-Object Name,ProcessId,ParentProcessId,ExecutablePath,CommandLine,CreationDate
}
Save-Command -Name "ports" -OutputFile (Join-Path $root "windows-ports.txt") -Command {
    Get-NetTCPConnection -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalPort -in 8000,8080,8144,8244,11434,1234 } |
        Sort-Object LocalPort |
        Select-Object LocalAddress,LocalPort,RemoteAddress,RemotePort,State,OwningProcess
    netstat -ano | Select-String -Pattern ':8000|:8080|:8144|:8244|:11434|:1234'
}

Write-Section "4/10 Provider lifecycle state"
$lmsCli = Resolve-LmsCli
Save-Command -Name "Ollama loaded models" -OutputFile (Join-Path $root "ollama-ps.txt") -Command {
    if (Get-Command ollama -ErrorAction SilentlyContinue) { ollama ps; ollama list }
    else { "ollama CLI not found" }
}
Save-Command -Name "LM Studio loaded models" -OutputFile (Join-Path $root "lmstudio-ps.json") -Command {
    if ($lmsCli) { & $lmsCli ps --json }
    else { "lms CLI not found" }
}
Save-Command -Name "LM Studio server and daemon" -OutputFile (Join-Path $root "lmstudio-runtime-status.txt") -Command {
    if ($lmsCli) {
        "=== lms server status ==="; & $lmsCli server status
        "=== lms daemon status ==="; & $lmsCli daemon status
    } else { "lms CLI not found" }
}
Save-Command -Name "Ollama native API" -OutputFile (Join-Path $root "ollama-api-ps.json") -Command {
    try { (Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:11434/api/ps" -TimeoutSec 5).Content }
    catch { "ERROR: $($_.Exception.Message)" }
}

Write-Section "5/10 Application control-plane logs"
$appBase = Join-Path $env:LOCALAPPDATA "EnterpriseSalesAIAgentLab"
Write-Host "  -> Copying the COMPLETE versioned log catalog (no file-count limit)..."
Copy-CompleteTree -Source $logsRoot -Destination (Join-Path $root "full-log-catalog")
Get-ChildItem -LiteralPath $logsRoot -Recurse -File -Force -ErrorAction SilentlyContinue |
    Select-Object FullName,Length,CreationTimeUtc,LastWriteTimeUtc |
    Export-Csv -Path (Join-Path $root "full-log-catalog-inventory.csv") -NoTypeInformation -Encoding UTF8
Write-Host "     OK: complete logs catalog copied"
Write-Host "  -> Copying recent run store, control jobs, state and evaluations..."
foreach ($name in @("runs","control_jobs","state","evaluations","exports")) {
    $source = Join-Path $appBase $name
    Copy-RecentFiles -Source $source -Destination (Join-Path (Join-Path $root "app-localdata") $name) -Limit 1000
}
Write-Host "     OK: supporting application state copied"

Write-Section "6/10 Project logs"
if (Test-Path $ProjectRoot) {
    $projectDest = Join-Path $root "project-logs"
    New-Item -ItemType Directory -Force -Path $projectDest | Out-Null

    # IMPORTANT: the whole condition is grouped; PowerShell 5.1 must not see
    # a new pipeline statement beginning with "-and".
    Write-Host "  -> Scanning project logs..."
    $projectCandidates = Get-ChildItem -Path $ProjectRoot -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object {
            (
                ($_.Length -lt 100MB) -and
                ($_.FullName -notmatch "\\(\.venv|venv|node_modules|\.git)\\") -and
                ($_.Extension -in ".log",".json",".txt",".md",".yaml",".yml") -and
                ($_.Name -match "log|status|diagnostic|error|result|job|trace|gateway|server|run")
            )
        } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 250

    Write-Host ("     Found {0} candidate files" -f @($projectCandidates).Count)
    foreach ($f in $projectCandidates) {
        try {
            $relative = $f.FullName.Substring($ProjectRoot.Length).TrimStart('\')
            $target = Join-Path $projectDest $relative
            $targetDir = Split-Path -Parent $target
            New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
            Copy-Item -LiteralPath $f.FullName -Destination $target -Force
        } catch {
            Add-Content -Path (Join-Path $projectDest "_copy-errors.txt") -Value $_.Exception.Message
        }
    }
}

Write-Section "7/10 Deep WSL diagnostics"
Write-Host "This is the longest stage. Visible substeps:"
Write-Host "  7.1 Linux baseline: OS, RAM, swap, disk, CPU, limits"
Write-Host "  7.2 vLLM environment: Python, Torch, vLLM, pip, compiler"
Write-Host "  7.3 Linux processes and listening ports"
Write-Host "  7.4 Kernel, OOM, killed-process and segfault events"
Write-Host "  7.5 Full vLLM server.log"
Write-Host "  7.6 Targeted HTTP 400/context/token errors"
Write-Host "  7.7 Runtime file inventory"
Write-Host ""
if ($distro) {
    $wslDir = Join-Path $root "wsl"
    New-Item -ItemType Directory -Force -Path $wslDir | Out-Null

    Save-Command -Name "linux baseline" -OutputFile (Join-Path $wslDir "linux-baseline.txt") -Command {
        wsl.exe -d $distro -- bash -lc 'set +e; echo "=== uname ==="; uname -a; echo "=== os-release ==="; cat /etc/os-release; echo "=== memory ==="; free -h; cat /proc/meminfo; echo "=== swap ==="; cat /proc/swaps; echo "=== disk ==="; df -hT; echo "=== cpu ==="; lscpu; echo "=== limits ==="; ulimit -a'
    }

    Save-Command -Name "vllm environment" -OutputFile (Join-Path $wslDir "vllm-environment.txt") -Command {
        wsl.exe -d $distro -- bash -lc 'set +e; V="$HOME/.enterprise-sales-ai/vllm-cpu/venv"; echo "=== files ==="; ls -la "$HOME/.enterprise-sales-ai/vllm-cpu" 2>&1; echo "=== python ==="; "$V/bin/python" --version 2>&1; echo "=== vllm ==="; "$V/bin/python" -c "import vllm,torch,setuptools; print(\"vllm\",vllm.__version__); print(\"torch\",torch.__version__); print(\"setuptools\",setuptools.__version__)" 2>&1; echo "=== pip check ==="; "$V/bin/pip" check 2>&1; echo "=== compiler ==="; gcc --version 2>&1; g++ --version 2>&1; ninja --version 2>&1'
    }

    Save-Command -Name "linux processes" -OutputFile (Join-Path $wslDir "linux-processes.txt") -Command {
        wsl.exe -d $distro -- bash -lc 'set +e; ps -eo pid,ppid,pgid,sid,stat,%cpu,%mem,rss,vsz,etime,cmd --sort=-rss | head -n 300; echo "=== ports ==="; ss -lntp 2>&1 | grep -E ":8000|:8080|:8144|:11434|:1234" || true'
    }

    Save-Command -Name "kernel and OOM" -OutputFile (Join-Path $wslDir "kernel-oom.txt") -Command {
        wsl.exe -d $distro -u root -- bash -lc 'set +e; echo "=== dmesg OOM/errors ==="; dmesg -T 2>&1 | grep -Ei "oom|out of memory|killed process|segfault|general protection|memory cgroup" | tail -n 1000; echo "=== recent kernel ==="; dmesg -T 2>&1 | tail -n 1000; echo "=== journal kernel ==="; journalctl -k --no-pager -n 1000 2>&1'
    }

    Save-Command -Name "server log" -OutputFile (Join-Path $wslDir "server.log") -Command {
        wsl.exe -d $distro -- bash -lc 'cat "$HOME/.enterprise-sales-ai/vllm-cpu/server.log" 2>/dev/null || true'
    }

    Write-Host "  -> server log targeted errors..."
    $serverLogPath = Join-Path $wslDir "server.log"
    $serverErrorsPath = Join-Path $wslDir "server-errors.txt"
    try {
        if (Test-Path $serverLogPath) {
            Select-String -Path $serverLogPath -Pattern '400|bad request|context|token|max_model_len|max_tokens|prompt|error|exception|traceback' -AllMatches |
                Select-Object -Last 1000 | Out-String -Width 500 | Set-Content -Path $serverErrorsPath -Encoding UTF8
        } else {
            'server.log was not collected' | Set-Content -Path $serverErrorsPath -Encoding UTF8
        }
        Write-Host "     OK: server-errors.txt"
    } catch {
        ("ERROR: " + $_.Exception.Message) | Set-Content -Path $serverErrorsPath -Encoding UTF8
        Write-Host ("     ERROR: " + $_.Exception.Message)
    }

    Save-Command -Name "runtime files" -OutputFile (Join-Path $wslDir "runtime-files.txt") -Command {
        wsl.exe -d $distro -- bash -lc 'set +e; find "$HOME/.enterprise-sales-ai/vllm-cpu" -maxdepth 4 -type f -printf "%TY-%Tm-%Td %TH:%TM:%TS %s %p\n" 2>/dev/null | sort'
    }
}
else {
    "No WSL distribution detected." | Set-Content -Path (Join-Path $root "wsl-not-found.txt") -Encoding UTF8
}

Write-Section "8/10 Local endpoint snapshots"
Save-Command -Name "endpoint snapshots" -OutputFile (Join-Path $root "endpoint-snapshots.txt") -Command {
    foreach ($url in @(
        "http://127.0.0.1:8144/api/health",
        "http://127.0.0.1:8144/api/status",
        "http://127.0.0.1:8000/v1/models",
        "http://127.0.0.1:8080/v1/models",
        "http://127.0.0.1:11434/api/ps",
        "http://127.0.0.1:11434/v1/models",
        "http://127.0.0.1:1234/v1/models"
    )) {
        "=== $url ==="
        try {
            $headers = @{}
            if ($url -match ":8000/") { $headers["Authorization"] = "Bearer vllm-local" }
            $r = Invoke-WebRequest -UseBasicParsing -Uri $url -Headers $headers -TimeoutSec 10
            "HTTP $($r.StatusCode)"
            $r.Content
        } catch {
            "ERROR: $($_.Exception.Message)"
        }
        ""
    }
}

Write-Section "9/10 Redacting secrets"
Get-ChildItem -Path $root -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension -in ".log",".txt",".json",".md",".yaml",".yml" } |
    ForEach-Object { Redact-TextFile -Path $_.FullName }

Write-Section "10/10 Creating ZIP"
try { Stop-Transcript | Out-Null } catch {}
$zipPath = Join-Path $diagnosticsDestination ("SalesAI-Diagnostics-v1.7.1-" + $stamp + ".zip")
try {
    Compress-Archive -Path (Join-Path $root "*") -DestinationPath $zipPath -Force
    try { Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue } catch {}
    Write-Host ""
    Write-Host "READY - diagnostics package created:"
    Write-Host $zipPath
    Write-Host ""
    Start-Process explorer.exe -ArgumentList "/select,`"$zipPath`""
    exit 0
}
catch {
    Write-Host ("Failed to create ZIP: " + $_.Exception.Message)
    Write-Host ("Raw diagnostics folder remains in TEMP: " + $root)
    exit 1
}
