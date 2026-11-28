<#
.SYNOPSIS
    Fetch FIDE games, then measure, tune and re-check Alexandrite's bands on Windows.

.DESCRIPTION
    Read AGENTS.md first. Steps, in order:
      setup    uv, Python 3.14, Stockfish 19, the test suite
      fetch    FIDE-rated broadcast games into -Data (resumable)
      before   the bot against humans on held-out games, before tuning
      tune     the long part: searches every band setting and rewrites alexandrite/foresight.py
      after    the same held-out check, after tuning
      matches  the bands play each other, to confirm each still beats the one below
      test     the test suite again
    Each step logs to logs\<step>.log, and logs\summary.md collects what the pull request needs.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Smoke
    Every step on a little data, in under an hour. Run this first.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\tune.ps1
    The heavy run.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\tune.ps1 -Step after
    One step on its own, for example after fixing whatever stopped a run.
#>
param(
    [ValidateSet("all", "setup", "fetch", "before", "tune", "after", "matches", "test")]
    [string]$Step = "all",
    [switch]$Smoke,
    [int[]]$Bands = @(1600, 2000),
    [int]$Workers = [Math]::Max(1, [Environment]::ProcessorCount - 4),
    [int]$Months = 12,
    [int]$Positions = 3000,
    [int]$CheckPositions = 1500,
    [int]$Depth = 16,
    [int]$Rounds = 8,
    [double]$HoursPerBand = 10,
    [int]$MatchGames = 20,
    [string]$Data = (Join-Path (Split-Path $PSScriptRoot -Parent) "fide-games")
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # Invoke-WebRequest is many times slower with the progress bar
Set-Location $PSScriptRoot

if ($Smoke) {
    $Months, $Positions, $CheckPositions, $Depth, $Rounds, $HoursPerBand, $MatchGames = 1, 60, 40, 8, 1, 0.25, 2
}
$Logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force $Logs, $Data | Out-Null
$env:PYTHONUNBUFFERED = "1"
$env:PYTHONUTF8 = "1"

# Stay awake for the whole run, and run below normal priority so the PC stays usable.
# Child processes (Python workers, Stockfish) inherit the priority.
Add-Type -Namespace Alexandrite -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
[Alexandrite.Power]::SetThreadExecutionState([uint32]2147483649) | Out-Null  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
(Get-Process -Id $PID).PriorityClass = "BelowNormal"

$Timings = [ordered]@{}

function Invoke-Uv([string]$Name, [string[]]$Arguments) {
    $log = Join-Path $Logs "$Name.log"
    Write-Host "`n==> $Name" -ForegroundColor Cyan
    Write-Host "    uv $($Arguments -join ' ')"
    "uv $($Arguments -join ' ')" | Set-Content -Encoding utf8 $log
    $start = Get-Date
    # Python writes progress to stderr; Windows PowerShell 5.1 would treat that as an error under "Stop".
    $ErrorActionPreference = "Continue"
    & uv @Arguments 2>&1 | ForEach-Object {
        $line = "$_"
        Add-Content -LiteralPath $log -Encoding utf8 -Value $line
        $line
    }
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    $Timings[$Name] = "{0:N1} h" -f ((Get-Date) - $start).TotalHours
    if ($code -ne 0) { throw "$Name failed with exit code $code. See $log" }
}

function Tune-Args([string[]]$Extra) {
    @("run", "--python", "3.14", "python", "-m", "alexandrite.tune", $Data, "--classical",
      "--depth", "$Depth", "--workers", "$Workers", "--bands") + ($Bands | ForEach-Object { "$_" }) + $Extra
}

function Step-Setup {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw 'uv is missing. Install it with: powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"  then open a new terminal.'
    }
    Invoke-Uv "setup-sync" @("sync", "--python", "3.14")
    if (-not $env:STOCKFISH) {
        $dir = Join-Path $PSScriptRoot ".engines\stockfish"
        $exe = Get-ChildItem $dir -Recurse -Filter "stockfish*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $exe) {
            Write-Host "Downloading Stockfish 19..."
            $zip = Join-Path $env:TEMP "stockfish-19-windows.zip"
            Invoke-WebRequest "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-windows-x86-64-universal.zip" -OutFile $zip
            Expand-Archive $zip $dir -Force
            Remove-Item $zip
            $exe = Get-ChildItem $dir -Recurse -Filter "stockfish*.exe" | Select-Object -First 1
        }
        $env:STOCKFISH = $exe.FullName
    }
    $script:StockfishVersion = ("uci`nquit`n" | & $env:STOCKFISH | Select-Object -First 1)
    Write-Host "Stockfish: $env:STOCKFISH ($script:StockfishVersion)"
    Invoke-Uv "setup-test" @("run", "--python", "3.14", "pytest", "-q")
}

function Step-Fetch {
    Invoke-Uv "fetch" @("run", "--python", "3.14", "python", "-m", "alexandrite.fetch", "--fide",
                        "--months", "$Months", "--raw-dir", $Data)
}

function Step-Before { Invoke-Uv "before" (Tune-Args @("--check", "--positions", "$CheckPositions")) }
function Step-After  { Invoke-Uv "after"  (Tune-Args @("--check", "--positions", "$CheckPositions")) }

function Step-Tune {
    $timeout = [int]($HoursPerBand * 3600)
    $extra = @("--positions", "$Positions", "--min-positions", "$([Math]::Min(150, $Positions))",
               "--rounds", "$Rounds", "--timeout", "$timeout", "--every-setting")
    if (-not $Smoke) { $extra += "--apply" }  # a smoke run proves the pipeline, it doesn't change the bands
    Invoke-Uv "tune" (Tune-Args $extra)
}

function Step-Matches {
    $all = @(800, 1200) + $Bands + @(2400) | Sort-Object -Unique | ForEach-Object { "$_" }
    Invoke-Uv "matches" (@("run", "--python", "3.14", "python", "-m", "alexandrite.match") + $all +
                         @("--games", "$MatchGames", "--out", "matches"))
}

function Step-Test { Invoke-Uv "test" @("run", "--python", "3.14", "pytest", "-q") }

function Write-Summary {
    $cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1)
    $ram = [Math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    $table = { param($name) $f = Join-Path $Logs "$name.log"; if (Test-Path $f) { (Get-Content $f | Where-Object { $_ -like "|*" }) -join "`n" } else { "(not run)" } }
    @"
# Tuning run summary

- Machine: $($cpu.Name.Trim()), $($cpu.NumberOfCores) cores / $($cpu.NumberOfLogicalProcessors) threads, $ram GB RAM
- Stockfish: $script:StockfishVersion (depth $Depth)
- Workers: $Workers, bands: $($Bands -join ', '), positions per band: $Positions, held-out positions: $CheckPositions
- Months of games: $Months, smoke run: $Smoke
- Step times: $(($Timings.GetEnumerator() | ForEach-Object { "$($_.Key) $($_.Value)" }) -join ', ')

## Held-out check before tuning

$(& $table "before")

## Held-out check after tuning

$(& $table "after")

## Tuning table

$(& $table "tune")
"@ | Set-Content -Encoding utf8 (Join-Path $Logs "summary.md")
    Write-Host "`nWrote logs\summary.md" -ForegroundColor Green
}

$script:StockfishVersion = "unknown"
$steps = if ($Step -eq "all") { "setup", "fetch", "before", "tune", "after", "matches", "test" } else { , $Step }
if ($Step -ne "all" -and $Step -ne "setup") { Step-Setup }  # every step needs Stockfish on the path
try {
    foreach ($s in $steps) { & "Step-$s" }
}
finally {
    Write-Summary
    [Alexandrite.Power]::SetThreadExecutionState([uint32]2147483648) | Out-Null  # allow sleep again
}
if ($Smoke) {
    Write-Host "Smoke run done. Undo its changes before the real run: git checkout -- tuning.md matches" -ForegroundColor Yellow
} else {
    Write-Host "Done. Next: read logs\summary.md, update tuning.md and open the pull request (see AGENTS.md)." -ForegroundColor Green
}
