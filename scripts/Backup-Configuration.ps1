param([string]$Destination)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (!$Destination) { $Destination = Join-Path $root ('.runtime/backups/' + (Get-Date -Format 'yyyyMMdd-HHmmss-ffff')) }
if (Test-Path -LiteralPath $Destination) { throw 'Use a new directory for the backup.' }
$null = New-Item -ItemType Directory -Path $Destination
$paths = @('profiles.json','profiles.local.json','.runtime/qwen/settings.json','.runtime/pi/models.json',
  '.runtime/opencode.json','.runtime/editor-user/User/settings.json','.runtime/editor-user/User/tasks.json','.runtime/cdesktop-data/config.json',
  '.runtime/cdesktop-data/profiles.json')
$records = foreach ($relative in $paths) {
  $source = Join-Path $root $relative
  if (!(Test-Path -LiteralPath $source -PathType Leaf)) { continue }
  $copy = Join-Path $Destination $relative
  $null = New-Item -ItemType Directory -Path (Split-Path -Parent $copy) -Force
  Copy-Item -LiteralPath $source -Destination $copy
  @{ path = $relative; sha256 = (Get-FileHash -LiteralPath $copy).Hash }
}
ConvertTo-Json -InputObject @($records) -Depth 4 | Set-Content -LiteralPath (Join-Path $Destination 'manifest.json')
$Destination
