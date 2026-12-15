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

        $uv = Get-Command uv -ErrorAction SilentlyContinue
        if (-not $uv) {
            Say "  Installing uv (an isolated Python manager from Astral)"
            Invoke-RestMethod -UseBasicParsing -Uri "https://astral.sh/uv/install.ps1" | Invoke-Expression
            $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
            $uv = Get-Command uv -ErrorAction SilentlyContinue
            if (-not $uv) { throw "uv didn't install. Open a new terminal and run this installer again." }
        }

        $python = if ($release.python) { $release.python } else { "3.12" }
        Say "  Installing the tiberius command (Python $python, kept separate from any other Python)"
        & $uv.Source tool install --quiet --force --python $python $wheel
        if ($LASTEXITCODE -ne 0) { throw "Install failed (uv exit code $LASTEXITCODE)." }
        & $uv.Source tool update-shell *> $null
        $bin = (& $uv.Source tool dir --bin).Trim()
        if ($bin -and ($env:Path -split ";") -notcontains $bin) { $env:Path = "$bin;$env:Path" }
    }
    finally {
        Remove-Item -Recurse -Force -Path $work -ErrorAction SilentlyContinue
    }

    if ($site -ne "https://tiberius.vercel.app") {
        [Environment]::SetEnvironmentVariable("TIBERIUS_SITE", $site, "User")
    }

    Say ""
    Say "  Done. Run this to start (in a new window if it isn't found):" "Green"
    Say ""
    Say "      tiberius" "Yellow"
    Say ""
    Say "  Sign in with the access code from the latest tiberius email." "DarkGray"
    Say "  Windows Terminal gives the best colours: https://aka.ms/terminal" "DarkGray"
    Say ""
}
