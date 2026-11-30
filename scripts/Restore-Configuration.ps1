[CmdletBinding(SupportsShouldProcess)]
param([Parameter(Mandatory)][string]$Backup)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$manifest = Get-Content -LiteralPath (Join-Path $Backup 'manifest.json') -Raw | ConvertFrom-Json
$known = @('profiles.json','profiles.local.json','.runtime/qwen/settings.json','.runtime/pi/models.json',
  '.runtime/opencode.json','.runtime/editor-user/User/settings.json','.runtime/editor-user/User/tasks.json','.runtime/cdesktop-data/config.json',
  '.runtime/cdesktop-data/profiles.json')
foreach ($record in $manifest) {
  if ($record.path -cnotin $known) { throw "Unexpected backup path: $($record.path)" }
  if ((Get-FileHash -LiteralPath (Join-Path $Backup $record.path)).Hash -ne $record.sha256) {
    throw "Backup hash mismatch: $($record.path)"
  }
}
if ($PSCmdlet.ShouldProcess($root, 'Back up current configuration and apply the verified snapshot')) {
  $current = & (Join-Path $PSScriptRoot 'Backup-Configuration.ps1')
  foreach ($record in $manifest) {
    $destination = Join-Path $root $record.path
    $null = New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force
    Copy-Item -LiteralPath (Join-Path $Backup $record.path) -Destination $destination -Force
  }
  "Pre-restore snapshot saved to $current"
}
