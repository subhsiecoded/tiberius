& {
    $ErrorActionPreference = "Stop"
    $ProgressPreference = "SilentlyContinue"
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $site = if ($env:TIBERIUS_SITE) { $env:TIBERIUS_SITE.TrimEnd("/") } else { "https://tiberius.vercel.app" }
    if ($site -notmatch "^https://") { throw "TIBERIUS_SITE must start with https://" }

    function Say($text, $color = "Gray") { Write-Host $text -ForegroundColor $color }

    Say ""
    Say "  tiberius terminal" "Yellow"
    Say "  Installing from $site" "DarkGray"
    Say ""

    $release = Invoke-RestMethod -UseBasicParsing -Uri "$site/terminal/latest.json" -Headers @{ "Cache-Control" = "no-cache" }
    if ($release.wheel -notmatch "^tiberius_terminal-[0-9A-Za-z.]+-py3-none-any\.whl$") { throw "The site returned an unexpected package name." }
    if ($release.sha256 -notmatch "^[0-9a-f]{64}$") { throw "The site returned an unexpected checksum." }

    $work = Join-Path ([IO.Path]::GetTempPath()) ("tiberius-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $work | Out-Null
    try {
        $wheel = Join-Path $work $release.wheel
        Say "  Downloading tiberius terminal $($release.version)"
        Invoke-WebRequest -UseBasicParsing -Uri "$site/terminal/$($release.wheel)" -OutFile $wheel
        $actual = (Get-FileHash -Algorithm SHA256 -Path $wheel).Hash.ToLowerInvariant()
        if ($actual -ne $release.sha256) { throw "Checksum mismatch: the download was changed or corrupted. Nothing was installed." }
        Say "  Checksum verified" "DarkGreen"

        function Run-Native([string]$exe, [string[]]$arguments) {
            $previous = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            try { $output = & $exe @arguments 2>&1 | ForEach-Object { "$_" } }
            finally { $ErrorActionPreference = $previous }
            return @{ Code = $LASTEXITCODE; Output = ($output -join "`n") }
        }

        $uvExe = $null
        $found = Get-Command uv -ErrorAction SilentlyContinue
        if ($found) { $uvExe = $found.Source }
        if (-not $uvExe) {
            Say "  Installing uv (an isolated Python manager from Astral)"
            $previous = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            try { Invoke-RestMethod -UseBasicParsing -Uri "https://astral.sh/uv/install.ps1" | Invoke-Expression *> $null }
            finally { $ErrorActionPreference = $previous }
            $candidate = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
            if (Test-Path $candidate) { $uvExe = $candidate }
            if (-not $uvExe) { throw "uv didn't install. Open a new terminal and run this installer again." }
        }

        $python = if ($release.python) { $release.python } else { "3.12" }
        Say "  Installing the tiberius command (Python $python, kept separate from any other Python)"
        $result = Run-Native $uvExe @("tool", "install", "--quiet", "--force", "--python", $python, $wheel)
        if ($result.Code -ne 0) { throw "Install failed: $($result.Output)" }

        $binResult = Run-Native $uvExe @("tool", "dir", "--bin")
        $bin = if ($binResult.Code -eq 0 -and $binResult.Output.Trim()) { $binResult.Output.Trim() } else { Join-Path $env:USERPROFILE ".local\bin" }
        $tiberiusExe = Join-Path $bin "tiberius.exe"
        if (-not (Test-Path $tiberiusExe)) { throw "The tiberius command wasn't created in $bin." }

        $works = $false
        try {
            $check = Run-Native $tiberiusExe @("--version")
            $works = ($check.Code -eq 0) -and ($check.Output -match "tiberius terminal")
        }
        catch { $works = $false }
        if (-not $works) {
            Say "  Windows blocked the tiberius program on this computer, so using your own Python instead" "Yellow"
            $py = Get-Command py -ErrorAction SilentlyContinue
            $pyArgs = @("-3")
            if (-not $py) {
                $py = Get-Command python -ErrorAction SilentlyContinue
                $pyArgs = @()
            }
            if (-not $py) { throw "Windows blocked tiberius.exe and no Python was found. Install Python from python.org, then run this installer again." }
            $pip = Run-Native $py.Source ($pyArgs + @("-m", "pip", "install", "--user", "--upgrade", "--force-reinstall", "--quiet", "--disable-pip-version-check", $wheel))
            if ($pip.Code -ne 0) { throw "Install with Python failed: $($pip.Output)" }
            Run-Native $uvExe @("tool", "uninstall", "tiberius-terminal") | Out-Null
            $tiberiusExe = Join-Path $bin "tiberius.cmd"
            $line = "@`"$($py.Source)`" $($pyArgs -join ' ') -m tiberius_terminal %*"
            Set-Content -Path $tiberiusExe -Value $line -Encoding ASCII
            $check = Run-Native $tiberiusExe @("--version")
            if ($check.Code -ne 0) { throw "tiberius didn't start: $($check.Output)" }
            Say "  $($check.Output.Trim())" "DarkGreen"
        }

        Run-Native $uvExe @("tool", "update-shell") | Out-Null
        if (($env:Path -split ";") -notcontains $bin) { $env:Path = "$bin;$env:Path" }
    }
    finally {
        Remove-Item -Recurse -Force -Path $work -ErrorAction SilentlyContinue
    }

    if ($site -ne "https://tiberius.vercel.app") {
        [Environment]::SetEnvironmentVariable("TIBERIUS_SITE", $site, "User")
    }

    Say ""
    Say "  Done. tiberius is installed." "Green"
    Say ""
    Say "  Open a NEW Command Prompt or PowerShell window and run:" "Gray"
    Say ""
    Say "      tiberius" "Yellow"
    Say ""
    Say "  Or start it right now in this window with:" "DarkGray"
    Say "      `"$tiberiusExe`"" "DarkGray"
    Say ""
    Say "  Sign in with the access code from the latest tiberius email." "DarkGray"
    Say "  Windows Terminal gives the best colours: https://aka.ms/terminal" "DarkGray"
    Say ""
}
