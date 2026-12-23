# Installs or updates Angel. In PowerShell:
#   irm https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.ps1 | iex
# No administrator rights are needed for Angel herself. Everything of hers goes in one folder.
# Options: $env:ANGEL_HOME = another folder, $env:ANGEL_BRAIN = 'yes' or 'no' (skips the question).

function Install-Angel {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'            # downloads are much faster without the bar
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072
    $repo = 'https://github.com/reshamkumar8899-droid/ANGEL-V1'
    $folder = if ($env:ANGEL_HOME) { $env:ANGEL_HOME } else { Join-Path $env:LOCALAPPDATA 'Programs\Angel' }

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
        cmd /c "$command >nul 2>&1"
        return $LASTEXITCODE -eq 0
    }
    function Test-Python {
        foreach ($v in '3.12', '3.13', '3.11', '3.10') { if (Test-Run "py -$v -c pass") { return $true } }
        return Test-Run 'python -c "import sys; sys.exit(sys.version_info < (3, 10))"'
    }
    function Get-Program($id, $name, $page, $more) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            throw "$name is missing. Install it from $page and run this again."
        }
        Say "Installing $name..."
        $arguments = @('install', '--id', $id, '-e', '--silent', '--accept-package-agreements',
            '--accept-source-agreements', '--disable-interactivity') + $more
        & winget @arguments | Out-Null
        Update-Path
    }

    Write-Host "`n  A.N.G.E.L`n" -ForegroundColor Magenta
    if (Test-Path (Join-Path $folder '.git')) {
        throw "$folder is a developer copy (git). Set `$env:ANGEL_HOME to another folder."
    }
    if ((Test-Path $folder) -and (Get-ChildItem $folder -Force | Select-Object -First 1) -and
        -not (Test-Path (Join-Path $folder 'angel.py'))) {
        throw "$folder already has other files in it. Set `$env:ANGEL_HOME to an empty folder."
    }
    if (Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("$folder\", 'OrdinalIgnoreCase') }) {
        throw 'Angel is open. Right-click her, choose "Close Angel", then run this again.'
    }

    Update-Path
    if (-not (Test-Python)) {
        Get-Program 'Python.Python.3.12' 'Python' 'https://www.python.org/downloads/' @('--scope', 'user')
        if (-not (Test-Python)) {
            throw 'Python did not install. Get it from https://www.python.org/downloads/ and run this again.'
        }
    }
    if (-not (Test-Run 'npm --version')) {
        try { Get-Program 'OpenJS.NodeJS.LTS' 'Node.js' 'https://nodejs.org/' @() } catch { }
        if (-not (Test-Run 'npm --version')) { Say 'Node.js did not install. Angel will open in a window for now.' }
    }

    Say 'Downloading Angel...'
    $temp = Join-Path ([IO.Path]::GetTempPath()) ('angel-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory $temp | Out-Null
    try {
        $zip = Join-Path $temp 'angel.zip'
        if ($env:ANGEL_ZIP) { Copy-Item $env:ANGEL_ZIP $zip }
        else { Invoke-WebRequest "$repo/archive/refs/heads/master.zip" -OutFile $zip -UseBasicParsing }
        Expand-Archive $zip (Join-Path $temp 'new')
        $new = (Get-ChildItem (Join-Path $temp 'new') -Directory | Select-Object -First 1).FullName
        if (-not (Test-Path (Join-Path $new 'angel.py'))) { throw 'The download was not complete. Run this again.' }
        # Settings (.env), chats and her apps are not in the download, so an update keeps them.
        New-Item -ItemType Directory $folder -Force | Out-Null
        Copy-Item (Join-Path $new '*') $folder -Recurse -Force
    }
    finally { Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue }

    Say 'Setting her up. The first time takes a few minutes...'
    $start = Join-Path $folder 'ANGEL.bat'
    $setup = Start-Process $env:ComSpec "/d /c call `"$start`" setup" -WorkingDirectory $folder -NoNewWindow -Wait -PassThru
    if ($setup.ExitCode -ne 0) { throw 'Setup did not finish. Check your internet and run this again.' }

    $places = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
    if ($env:ANGEL_SHORTCUTS) { $places = @($env:ANGEL_SHORTCUTS) }
    # Not WScript.Shell: it can't make shortcuts in folders with Hindi, Urdu or other letters
    $shell = New-Object -ComObject Shell.Application
    foreach ($place in $places) {
        [IO.File]::WriteAllBytes((Join-Path $place 'Angel.lnk'), @())
        $link = $shell.NameSpace($place).ParseName('Angel.lnk').GetLink
        $link.Path = $start
        $link.WorkingDirectory = $folder
        $link.ShowCommand = 7
        $link.Description = 'Angel, your desktop companion'
        $link.Save()
    }

    $ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    $hasBrain = Test-Path (Join-Path $HOME '.ollama\models\manifests\registry.ollama.ai\library\gemma3\4b')
    if (-not $hasBrain) {
        $answer = $env:ANGEL_BRAIN
        if (-not $answer) {
            $answer = Read-Host '  Give her a free brain too, so she can chat and work out bigger jobs? About 4 GB to download. (Y/n)'
        }
        if ($answer -notmatch '^\s*n') {
            try {
                if (-not (Test-Path $ollama)) { Get-Program 'Ollama.Ollama' 'Ollama' 'https://ollama.com/download' @() }
                Say 'Downloading her brain. You can keep using your computer...'
                & $ollama pull gemma3:4b
                if ($LASTEXITCODE -ne 0) { throw }
            } catch { Say 'Her brain did not download. Run this again later to finish it.' }     # she works without it
        }
    }

    Write-Host "`n  Done! Next time, open the Angel shortcut on your desktop.`n" -ForegroundColor Green
    if (-not $env:ANGEL_NO_START) { Start-Process $start -WorkingDirectory $folder -WindowStyle Minimized }
}

try { Install-Angel } catch { Write-Host "`n  $($_.Exception.Message)`n" -ForegroundColor Yellow }
