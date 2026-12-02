[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$sourceRuntime = Join-Path $source '.runtime'
$local = [Environment]::GetFolderPath('LocalApplicationData')
$destination = Join-Path $local 'LocalAIWorkbench'
if (Test-Path -LiteralPath $destination) {
  throw "The standalone directory already exists at $destination. This installer leaves existing installations in place."
}
$required = 'cdesktop/server.exe','cdesktop-data/db.v2.sqlite','tools/node_modules/.bin/qwen.cmd',
            'node-v26.12.1-win-x64/node.exe','manager-preferences.json'
foreach ($relative in $required) {
  if (!(Test-Path -LiteralPath (Join-Path $sourceRuntime $relative) -PathType Leaf)) {
    throw "The existing Workbench is missing .runtime/$relative."
  }
}

$active = Get-CimInstance Win32_Process | Where-Object {
  ($_.Name -in 'server.exe','pythonw.exe','Code.exe','node.exe','opencode.exe') -and
  ($_.ExecutablePath -like "$source\*" -or $_.CommandLine -like "*$source*")
}
if ($active) { throw 'Finish active work and exit the source Workbench apps before copying their session data.' }

$stage = Join-Path $local ('LocalAIWorkbench.install-' + [guid]::NewGuid().ToString('N'))
$stageRuntime = Join-Path $stage '.runtime'
$null = New-Item -ItemType Directory -Path $stageRuntime
function Copy-Directory([string]$From, [string]$To) {
  $log = Join-Path $stageRuntime 'standalone-install.log'
  & (Join-Path $env:SystemRoot 'System32/robocopy.exe') $From $To /E /XJ /R:2 /W:1 /MT:8 /J /COPY:DAT /DCOPY:DAT /NFL /NDL /NJH /NJS /NP "/LOG+:$log" | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "Copy failed for $From. See $log." }
}
foreach ($folder in 'editor','scripts','patches','tools','evidence') {
  Copy-Directory (Join-Path $source $folder) (Join-Path $stage $folder)
}
Get-ChildItem -LiteralPath $source -File -Force | Where-Object {
  $_.Extension -in '.md','.ps1','.py','.json' -or $_.Name -in '.gitignore','VERSION'
} | Copy-Item -Destination $stage
foreach ($folder in 'models','tools','node-v26.12.1-win-x64','cdesktop','cdesktop-data',
                    'qwen','pi','pi-integrations') {
  $from = Join-Path $sourceRuntime $folder
  if (Test-Path -LiteralPath $from -PathType Container) {
    Copy-Directory $from (Join-Path $stageRuntime $folder)
  }
}
foreach ($name in 'manager-preferences.json','opencode.json') {
  $file = Join-Path $sourceRuntime $name
  if (Test-Path -LiteralPath $file -PathType Leaf) { Copy-Item -LiteralPath $file -Destination $stageRuntime }
}
foreach ($relative in $required) {
  $original = Join-Path $sourceRuntime $relative
  $copied = Join-Path $stageRuntime $relative
  if (!(Test-Path -LiteralPath $copied -PathType Leaf)) { throw "Copy omitted .runtime/$relative." }
  if ((Get-FileHash -LiteralPath $original).Hash -ne (Get-FileHash -LiteralPath $copied).Hash) {
    throw "Copy of .runtime/$relative did not match its source."
  }
}
if ((Split-Path -Parent (Resolve-Path -LiteralPath $stage).Path) -ne $local -or
    (Split-Path -Parent $destination) -ne $local) { throw 'Unexpected standalone installation path.' }
[IO.Directory]::Move($stage, $destination)
& (Join-Path $destination 'scripts/Install-Shortcuts.ps1')
"Installed Local AI Workbench at $destination"
