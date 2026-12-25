# Removes Angel from Windows. It is what "Uninstall" in Settings, Apps, Installed apps runs.
# -Quiet asks nothing and keeps chats and settings. -Everything deletes those too.
# It deletes the files in FILES.txt that nobody changed, what she made while she ran, and her places in Windows. Nothing else, and it never follows a link.
param([switch]$Quiet, [switch]$Everything, [string]$Folder = $PSScriptRoot)
$ErrorActionPreference = 'Continue'
$folder = $Folder.TrimEnd('\')
# Opened from PowerShell 7, the older one that is part of Windows would find the wrong tools
if ($PSVersionTable.PSVersion.Major -lt 6) { $env:PSModulePath = [Environment]::GetEnvironmentVariable('PSModulePath', 'Machine') }
Set-Location -LiteralPath ([IO.Path]::GetTempPath())                 # a folder that somebody is in can't be removed
Add-Type -AssemblyName System.Windows.Forms

function Ask($text, $buttons, $picture) {
    $top = New-Object Windows.Forms.Form -Property @{ TopMost = $true }
    try { return [Windows.Forms.MessageBox]::Show($top, $text, 'Remove Angel', $buttons, $picture) } finally { $top.Dispose() }
}
function Test-There($name) { return Test-Path -LiteralPath "$folder\$name" }
function Test-Link($path) {
    try { if (-not ([IO.File]::GetAttributes($path) -band [IO.FileAttributes]::ReparsePoint)) { return $false } } catch { return $false }
    $kind = (Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue).LinkType       # OneDrive marks its folders in the same way
    return $kind -eq 'Junction' -or $kind -eq 'SymbolicLink'
}
function Test-Hers($name) {
    # A place in her folder, and no folder on the way to it is only a link to another place
    $parts = $name -split '[\\/]'
    if ($name -match ':' -or @($parts | Where-Object { -not $_.Trim(' .') })) { return $false }
    $at = $folder
    foreach ($part in @($parts | Select-Object -SkipLast 1)) { $at = "$at\$part"; if (Test-Link $at) { return $false } }
    return $true
}
function Remove-Place($path) {
    try {
        if ([IO.Directory]::Exists($path)) {
            if (-not (Test-Link $path)) {               # of a link only the link goes, never what it leads to
                foreach ($inside in (New-Object IO.DirectoryInfo $path).GetFileSystemInfos()) { Remove-Place $inside.FullName }
            }
            [IO.Directory]::Delete($path, $false)
        }
        elseif ([IO.File]::Exists($path)) {
            [IO.File]::SetAttributes($path, 'Normal')
            [IO.File]::Delete($path)
        }
    } catch { }                                         # something in use stays, and she says so at the end
}
function Remove-Hers($name) { if (Test-Hers $name) { Remove-Place "$folder\$name" } }

$whole = @($HOME, (Split-Path $HOME), $env:SystemRoot, $env:ProgramFiles, $env:LOCALAPPDATA, $env:APPDATA) + @('Desktop', 'MyDocuments' | ForEach-Object { [Environment]::GetFolderPath($_) })
if ($folder -match '^\w:$' -or @($whole | Where-Object { $_ -and $_.TrimEnd('\') -eq $folder })) {
    if (-not $Quiet) { Ask "This isn't a folder of her own, so I don't touch it:`n$folder" 'OK' 'Information' | Out-Null }
    exit 1
}
if ((Test-There '.git') -or -not (Test-There 'angel.py')) {
    if (-not $Quiet) { Ask "This isn't an installed Angel, so I don't touch it:`n$folder" 'OK' 'Information' | Out-Null }
    exit 1
}
if (-not $Quiet) {
    if ((Ask 'Do you want to remove Angel from this computer?' 'YesNo' 'Question') -ne 'Yes') { exit 0 }
    $keep = Ask "Should your chats, reminders and settings stay, in case she comes back?`n`nYes: they stay in $folder`nNo: they are deleted for good" 'YesNoCancel' 'Question'
    if ($keep -eq 'Cancel') { exit 0 }
    if ($keep -eq 'No') { $Everything = $true }
}

Write-Host "`n  Removing Angel...`n" -ForegroundColor Magenta
$python = Join-Path $folder '.venv\Scripts\python.exe'
if ((Test-Path -LiteralPath $python) -and (Test-There 'starting.py')) { & $python (Join-Path $folder 'starting.py') close }
for ($i = 0; $i -lt 40; $i++) {
    $open = @(Get-Process | Where-Object { $_.Path -and ($_.Path.StartsWith("$folder\.venv\", 'OrdinalIgnoreCase') -or $_.Path.StartsWith("$folder\overlay\", 'OrdinalIgnoreCase')) })
    if (-not $open) { break }
    if ($i -ge 6) { $open | Stop-Process -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 400
}

# Shortcuts, but only those that open this Angel
$shell = New-Object -ComObject Shell.Application
foreach ($place in 'Desktop', 'Programs', 'Startup') {
    $at = [Environment]::GetFolderPath($place)
    if (-not $at -or -not (Test-Path -LiteralPath (Join-Path $at 'Angel.lnk'))) { continue }
    try { $opens = $shell.NameSpace($at).ParseName('Angel.lnk').GetLink.Path } catch { $opens = '' }
    if ($opens -and $opens.StartsWith("$folder\", 'OrdinalIgnoreCase')) { Remove-Item -LiteralPath (Join-Path $at 'Angel.lnk') -Force }
}
$startup = [Environment]::GetFolderPath('Startup')
if (-not $startup -or -not (Test-Path -LiteralPath (Join-Path $startup 'Angel.lnk'))) { Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder' 'Angel.lnk' -ErrorAction SilentlyContinue }
$entry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Angel'
if ((Get-ItemProperty $entry -ErrorAction SilentlyContinue).InstallLocation -eq $folder) { Remove-Item $entry -Recurse -Force }

# Her files, but only as she brought them: what the user changed stays
$mine = @()
if (Test-There 'FILES.txt') {
    $mine = @(Get-Content -LiteralPath "$folder\FILES.txt" -Encoding UTF8 | Where-Object { $_ -match '^[0-9a-f]{64}  .' } |
        ForEach-Object { [pscustomobject]@{ Sum = $_.Substring(0, 64); Name = $_.Substring(66) } } | Where-Object { Test-Hers $_.Name })
}
foreach ($file in $mine) {
    $path = "$folder\$($file.Name -replace '/', '\')"
    if ((Test-Path -LiteralPath $path -PathType Leaf) -and (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -eq $file.Sum) { Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue }
}
foreach ($made in '.venv', '.update', 'overlay\node_modules', '.pytest_cache', '__pycache__', 'angel.log', 'angel.old.log', 'FILES.txt') { Remove-Hers $made }
if ($Everything) {
    foreach ($own in '.env', '.env.new', 'my_languages.json') { Remove-Hers $own }
    Get-ChildItem -LiteralPath $folder -Filter 'angel_memory.db*' -File -Force -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
}
foreach ($cache in (Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'angel-overlay'), (Join-Path ([IO.Path]::GetTempPath()) 'angel_voice')) {
    Remove-Place $cache
}

# The folders her files were in, the deepest first, when nothing else is there
$places = @{ 'avatars' = 1; 'overlay' = 1 }
foreach ($file in $mine) {
    $at = $file.Name -replace '/', '\'
    while ($at = Split-Path $at) { $places[$at] = 1 }
}
foreach ($place in @($places.Keys | Sort-Object Length -Descending)) {
    if (-not (Test-Hers $place) -or (Test-Link "$folder\$place") -or -not (Test-There $place)) { continue }
    Remove-Hers "$place\__pycache__"
    try { [IO.Directory]::Delete("$folder\$place", $false) } catch { }      # only works when it is empty
}
$left = @(Get-ChildItem -LiteralPath $folder -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
if (-not $left) { try { [IO.Directory]::Delete($folder, $false) } catch { } }

$words = "Angel is gone. Bye bye!`n"
if ($left) { $words += "`nThese files are yours, so I left them in $folder`n  " + (($left | Select-Object -First 8) -join ', ') + "`n" }
$words += "`nWhat stays, because other programs may use it: Python, Ollama and its AI, the speech model in .cache\huggingface, and the `"Angel apps`" folder with the programs she made for you."
Write-Host "  $($words -replace "`n", "`n  ")`n"
if (-not $Quiet) { Ask $words 'OK' 'Information' | Out-Null }
exit 0
