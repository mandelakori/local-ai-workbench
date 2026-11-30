[CmdletBinding(SupportsShouldProcess)]
param([Parameter(Mandatory)][string]$Backup, [string]$Root = (Split-Path -Parent $PSScriptRoot))
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $Root).Path
$manifest = @(Get-Content -LiteralPath (Join-Path $Backup 'manifest.json') -Raw | ConvertFrom-Json)
$known = & (Join-Path $PSScriptRoot 'Configuration-Files.ps1')
if (!$manifest.Count -or @($manifest.path | Sort-Object -Unique).Count -ne $manifest.Count) {
  throw 'The backup manifest is empty or repeats a configuration path.'
}
foreach ($record in $manifest) {
  if ($record.path -cnotin $known) { throw "Unexpected backup path: $($record.path)" }
  if ((Get-FileHash -LiteralPath (Join-Path $Backup $record.path)).Hash -ne $record.sha256) {
    throw "Backup hash mismatch: $($record.path)"
  }
}
if ($PSCmdlet.ShouldProcess($root, 'Back up current configuration and apply the verified snapshot')) {
  $current = & (Join-Path $PSScriptRoot 'Backup-Configuration.ps1') -Root $root
  foreach ($record in $manifest) {
    $destination = Join-Path $root $record.path
    $null = New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force
    Copy-Item -LiteralPath (Join-Path $Backup $record.path) -Destination $destination -Force
  }
  "Pre-restore snapshot saved to $current"
}
