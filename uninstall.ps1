# Removes Angel from Windows. It is what "Uninstall" in Settings, Apps, Installed apps runs.
# -Quiet asks nothing and keeps chats and settings. -Everything deletes those too.
param([switch]$Quiet, [switch]$Everything)
$ErrorActionPreference = 'Continue'
$folder = $PSScriptRoot
# Opened from PowerShell 7, the older one that is part of Windows would find the wrong tools
if ($PSVersionTable.PSVersion.Major -lt 6) { $env:PSModulePath = [Environment]::GetEnvironmentVariable('PSModulePath', 'Machine') }
Set-Location ([IO.Path]::GetTempPath())                 # a folder that somebody is in can't be removed
Add-Type -AssemblyName System.Windows.Forms

function Ask($text, $buttons, $picture) {
    $top = New-Object Windows.Forms.Form -Property @{ TopMost = $true }
    try { return [Windows.Forms.MessageBox]::Show($top, $text, 'Remove Angel', $buttons, $picture) } finally { $top.Dispose() }
}
function Test-There($name) { return Test-Path -LiteralPath (Join-Path $folder $name) }
function Remove-Hers($name) {
    if (Test-There $name) { Remove-Item -LiteralPath (Join-Path $folder $name) -Recurse -Force -ErrorAction SilentlyContinue }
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
    $open = @(Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("$folder\", 'OrdinalIgnoreCase') })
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
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder' 'Angel.lnk' -ErrorAction SilentlyContinue
$entry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Angel'
if ((Get-ItemProperty $entry -ErrorAction SilentlyContinue).InstallLocation -eq $folder) { Remove-Item $entry -Recurse -Force }

# Her files are in FILES.txt. Everything else in the folder was made while she ran, or belongs to the user.
$mine = @()
if (Test-There 'FILES.txt') {
    $mine = @(Get-Content -LiteralPath (Join-Path $folder 'FILES.txt') -Encoding UTF8 | Where-Object { $_ -match '^[0-9a-f]{64}  ' } | ForEach-Object { $_.Substring(66) })
}
$avatar = Join-Path $folder 'web\angel.vrm'
if ((Test-Path -LiteralPath $avatar) -and -not (Select-String -LiteralPath (Join-Path $folder 'FILES.txt') -Pattern (Get-FileHash -LiteralPath $avatar -Algorithm SHA256).Hash -Quiet -ErrorAction SilentlyContinue)) {
    $mine = @($mine | Where-Object { $_ -ne 'web/angel.vrm' })      # the user's own avatar
}
foreach ($file in $mine) {
    if ($file -notmatch '(^|/)\.\.(/|$)' -and $file -notmatch '^[/\\]|:') { Remove-Hers ($file -replace '/', '\') }
}
foreach ($made in '.venv', '.update', 'overlay\node_modules', '.pytest_cache', 'angel.log', 'angel.old.log', 'FILES.txt') { Remove-Hers $made }
Get-ChildItem -LiteralPath $folder -Recurse -Directory -Force -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
if ($Everything) {
    foreach ($own in '.env', '.env.new', 'my_languages.json') { Remove-Hers $own }
    Get-ChildItem -LiteralPath $folder -Filter 'angel_memory.db*' -Force -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
}
foreach ($cache in (Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'angel-overlay'), (Join-Path ([IO.Path]::GetTempPath()) 'angel_voice')) {
    if (Test-Path -LiteralPath $cache) { Remove-Item -LiteralPath $cache -Recurse -Force -ErrorAction SilentlyContinue }
}

# Folders that are empty now, the deepest first
Get-ChildItem -LiteralPath $folder -Recurse -Directory -Force -ErrorAction SilentlyContinue | Sort-Object { $_.FullName.Length } -Descending |
    Where-Object { -not (Get-ChildItem -LiteralPath $_.FullName -Force | Select-Object -First 1) } | Remove-Item -Force -ErrorAction SilentlyContinue
$left = @(Get-ChildItem -LiteralPath $folder -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
if (-not $left) { Remove-Item -LiteralPath $folder -Force -ErrorAction SilentlyContinue }

$words = "Angel is gone. Bye bye!`n"
if ($left) { $words += "`nThese files are yours, so I left them in $folder`n  " + (($left | Select-Object -First 8) -join ', ') + "`n" }
$words += "`nWhat stays, because other programs may use it: Python, Ollama and its AI, the speech model in .cache\huggingface, and the `"Angel apps`" folder with the programs she made for you."
Write-Host "  $($words -replace "`n", "`n  ")`n"
if (-not $Quiet) { Ask $words 'OK' 'Information' | Out-Null }
exit 0
