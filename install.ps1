# Installs or updates Angel. In PowerShell:
#   irm https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.ps1 | iex
# No administrator rights are needed. Everything of hers goes in one folder.
# Options: $env:ANGEL_HOME = another folder, $env:ANGEL_BRAIN = 'yes' or 'no' (skips the question).

function Install-Angel {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'            # downloads are much faster without the bar
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072
    # Opened from PowerShell 7, the older one that is part of Windows would find the wrong tools
    if ($PSVersionTable.PSVersion.Major -lt 6) { $env:PSModulePath = [Environment]::GetEnvironmentVariable('PSModulePath', 'Machine') }
    $repo = 'https://github.com/reshamkumar8899-droid/ANGEL-V1'
    $folder = if ($env:ANGEL_HOME) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($env:ANGEL_HOME).TrimEnd('\', '/') } else { Join-Path $env:LOCALAPPDATA 'Programs\Angel' }
    # The versions of Python all her parts exist for, 64-bit, and not the one from the Store: that one can't put files in her folder
    $good = "import sys; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 13) and sys.maxsize > 2**32 and 'WindowsApps' not in sys.base_prefix))"

    function Say($text) { Write-Host "  $text" -ForegroundColor Cyan }
    function Update-Path {
        # Each folder once: cmd finds no programs at all when this gets longer than 8191 letters
        $all = (@([Environment]::GetEnvironmentVariable('Path', 'Machine'),
            [Environment]::GetEnvironmentVariable('Path', 'User'), $env:Path) -join ';') -split ';'
        $seen = @{}
        $env:Path = @($all | Where-Object { $_ -and -not $seen[$_.TrimEnd('\')] -and ($seen[$_.TrimEnd('\')] = $true) }) -join ';'
    }
    function Test-Run($command) {
        # cmd keeps the error text of missing programs away from PowerShell
        cmd /d /c "$command >nul 2>&1"
        return $LASTEXITCODE -eq 0
    }
    function Find-Python {
        foreach ($v in '3.12', '3.13', '3.11', '3.10') { if (Test-Run "py -$v -c `"$good`"") { return @('py', "-$v") } }
        if (Test-Run "python -c `"$good`"") { return @('python') }
        foreach ($v in '312', '313', '311', '310') {
            $exe = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
            if ((Test-Path -LiteralPath $exe) -and (Test-Run "call `"$exe`" -c `"$good`"")) { return @($exe) }
        }
    }
    function Get-File($url, $to) {
        # A slow or shaky line gets some more tries. Gives $false for a file that doesn't exist
        for ($turn = 1; ; $turn++) {
            try { Invoke-WebRequest $url -OutFile $to -UseBasicParsing; return $true }
            catch {
                if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { return $false }
                if ($turn -ge 5) { throw 'The download did not work. Check your internet and run this again.' }
                if ($turn -eq 1) { Say 'The internet was gone for a moment. Trying again...' }
                Start-Sleep -Seconds (3 * $turn)
            }
        }
    }
    function Get-Program($id, $name, $more, $url, $maker, $silent) {
        # winget is a part of Windows, but on some computers it is missing or broken.
        # Then the program comes from its maker, and only runs when the maker signed it.
        Say "Installing $name..."
        if (-not $env:ANGEL_NO_WINGET -and (Get-Command winget -ErrorAction SilentlyContinue)) {
            $arguments = @('install', '--id', $id, '-e', '--silent', '--accept-package-agreements',
                '--accept-source-agreements', '--disable-interactivity') + $more
            try {
                & winget @arguments | Out-Null
                if ($LASTEXITCODE -eq 0) { Update-Path; return }
            } catch { }
        }
        $setup = Join-Path ([IO.Path]::GetTempPath()) ('angel-' + [Guid]::NewGuid().ToString('N') + '.exe')
        try {
            if (-not (Get-File $url $setup)) { return }
            $signed = Get-AuthenticodeSignature -LiteralPath $setup
            if ($signed.Status -eq 'Valid' -and $signed.SignerCertificate.Subject -match $maker) { Start-Process $setup $silent -Wait }
        }
        finally { Remove-Item -LiteralPath $setup -Force -ErrorAction SilentlyContinue }
        Update-Path
    }
    function Close-Angel {
        $python = Join-Path $folder '.venv\Scripts\python.exe'
        if ((Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath (Join-Path $folder 'starting.py'))) {
            & $python (Join-Path $folder 'starting.py') close
        }
        for ($i = 0; $i -lt 40; $i++) {
            $open = @(Get-Process | Where-Object { $_.Path -and ($_.Path.StartsWith("$folder\.venv\", 'OrdinalIgnoreCase') -or $_.Path.StartsWith("$folder\overlay\", 'OrdinalIgnoreCase')) })
            if (-not $open) { return }
            if ($i -ge 6) { $open | Stop-Process -Force -ErrorAction SilentlyContinue }
            Start-Sleep -Milliseconds 400
        }
        throw 'Angel is still open. Right-click her, choose "Close Angel", then run this again.'
    }

    Write-Host "`n  A.N.G.E.L`n" -ForegroundColor Magenta
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Angel needs a 64-bit Windows.' }
    if (Test-Path -LiteralPath (Join-Path $folder '.git')) {
        throw "$folder is a developer copy (git). Set `$env:ANGEL_HOME to another folder."
    }
    # A folder of her own: not a whole drive, and not one that Windows or the user needs for other things
    $taken = @($HOME, (Split-Path $HOME), $env:SystemRoot, $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:ProgramData, $env:LOCALAPPDATA, $env:APPDATA, (Join-Path $env:LOCALAPPDATA 'Programs')) +
        @('Desktop', 'MyDocuments', 'MyMusic', 'MyPictures', 'MyVideos' | ForEach-Object { [Environment]::GetFolderPath($_) }) + (Join-Path $HOME 'Downloads')
    if ($folder -match '^\w:$' -or $folder -match '^\\\\[^\\]+\\[^\\]+$' -or @($taken | Where-Object { $_ -and $_.TrimEnd('\') -eq $folder })) {
        throw "Angel needs a folder of her own. Set `$env:ANGEL_HOME to a new folder, for example $folder\Angel"
    }
    $there = Test-Path -LiteralPath (Join-Path $folder 'angel.py')
    # Whatever isn't from an earlier Angel belongs to the user or to another program
    if (-not $there -and -not (Test-Path -LiteralPath (Join-Path $folder 'angel_memory.db')) -and (Test-Path -LiteralPath $folder)) {
        $others = @(Get-ChildItem -LiteralPath $folder -Force | Where-Object { $_.Name -notmatch '^(\.env(\.new|\.example)?|avatars|my_languages\.json|angel(\.old)?\.log|\.venv|\.update|overlay)$' })
        if ($others -and ($env:ANGEL_HOME -or ($others | Where-Object { $_.Extension -eq '.exe' }))) {
            throw "$folder already has other files in it. Set `$env:ANGEL_HOME to an empty folder."
        }
    }
    $drive = [IO.Path]::GetPathRoot($folder)
    if (-not $there -and $drive -match '^\w:' -and (New-Object IO.DriveInfo $drive).AvailableFreeSpace -lt 2.5GB) {
        throw "Angel needs about 2.5 GB of free room on $drive Make some room, then run this again."
    }

    Update-Path
    $python = @(Find-Python)
    if (-not $python) {
        Get-Program 'Python.Python.3.12' 'Python' @('--scope', 'user') 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' 'Python Software Foundation' '/quiet InstallAllUsers=0 PrependPath=1 Include_test=0'
        $python = @(Find-Python)
        if (-not $python) { throw 'Python did not install. Get Python 3.12 from https://www.python.org/downloads/ and run this again.' }
    }

    Say 'Downloading Angel...'
    $temp = Join-Path ([IO.Path]::GetTempPath()) ('angel-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory $temp | Out-Null
    try {
        $zip = Join-Path $temp 'angel.zip'
        if ($env:ANGEL_ZIP) { Copy-Item -LiteralPath $env:ANGEL_ZIP $zip }
        elseif ($env:ANGEL_REF) { if (-not (Get-File "$repo/archive/$env:ANGEL_REF.zip" $zip)) { throw 'There is no such version.' } }
        elseif (Get-File "$repo/releases/latest/download/angel.zip" $zip) {
            $sums = Join-Path $temp 'sums.txt'
            $have = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
            if (-not (Get-File "$repo/releases/latest/download/SHA256SUMS.txt" $sums) -or
                -not (Select-String -LiteralPath $sums -Pattern "^$have [ *]angel\.zip\s*$" -Quiet)) { throw 'The download was damaged. Run this again.' }
        }
        elseif (-not (Get-File "$repo/archive/refs/heads/master.zip" $zip)) { throw 'The download did not work. Run this again later.' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, (Join-Path $temp 'new'))
        $new = (Get-ChildItem -LiteralPath (Join-Path $temp 'new') -Directory | Select-Object -First 1).FullName
        if (-not (Test-Path -LiteralPath (Join-Path $new 'angel.py'))) { throw 'The download was not complete. Run this again.' }
        Close-Angel
        # Settings, chats, her apps and files the user added are left alone.
        New-Item -ItemType Directory $folder -Force | Out-Null
        $more = @($python | Select-Object -Skip 1) + @((Join-Path $new 'update.py'), 'put', $new, $folder)
        & $python[0] @more
        if ($LASTEXITCODE -ne 0) { throw "I could not write to $folder. Close other programs that use it, then run this again." }
    }
    finally { Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue }

    if ($there) { Say 'Setting her up...' }
    else { Say 'Setting her up. The first time this takes 3 to 10 minutes, longer with a slow internet.' }
    $start = Join-Path $folder 'ANGEL.bat'
    $setup = Start-Process $env:ComSpec "/d /c call `"$start`" setup" -NoNewWindow -Wait -PassThru
    if ($setup.ExitCode -ne 0) { throw 'Setup did not finish. Check your internet and run this again: it goes on where it stopped.' }

    & (Join-Path $folder '.venv\Scripts\python.exe') (Join-Path $folder 'starting.py') settle
    if ($LASTEXITCODE -ne 0) { Say "The shortcut on your desktop did not work. You can open her with $start" }

    $ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    $hasBrain = Test-Path (Join-Path $HOME '.ollama\models\manifests\registry.ollama.ai\library\gemma3\4b')
    if (-not $hasBrain) {
        $answer = $env:ANGEL_BRAIN
        if (-not $answer) {
            $answer = Read-Host '  Give her a free brain too, so she can chat and work out bigger jobs? About 5 GB to download. (Y/n)'
        }
        if ($answer -notmatch '^\s*n') {
            try {
                if (-not (Test-Path -LiteralPath $ollama)) { Get-Program 'Ollama.Ollama' 'Ollama' @() 'https://ollama.com/download/OllamaSetup.exe' 'Ollama' '/VERYSILENT /NORESTART' }
                Say 'Downloading her brain. You can keep using your computer...'
                & $ollama pull gemma3:4b
                if ($LASTEXITCODE -ne 0) { throw }
            } catch { Say 'Her brain did not download. Run this again later to finish it.' }     # she works without it
        }
    }

    Write-Host "`n  Done! Next time, open the Angel shortcut on your desktop." -ForegroundColor Green
    Write-Host "  To remove her: Windows Settings, Apps, Installed apps, Angel.`n"
    if (-not $env:ANGEL_NO_START) {
        # Not Start-Process: in the PowerShell of Windows it takes [ and ] in a folder's name for a pattern
        $open = New-Object Diagnostics.ProcessStartInfo (Join-Path $folder '.venv\Scripts\pythonw.exe'), "`"$(Join-Path $folder 'start.pyw')`""
        $open.WorkingDirectory = $folder
        [Diagnostics.Process]::Start($open) | Out-Null
    }
}

try { Install-Angel } catch { Write-Host "`n  $($_.Exception.Message)`n" -ForegroundColor Yellow }
