[CmdletBinding()]
param([Parameter(Mandatory)][string]$Scratch)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (Test-Path -LiteralPath $Scratch) { throw 'Choose a new disposable directory.' }
$Scratch = (New-Item -ItemType Directory -Path $Scratch).FullName
$copy = Join-Path $Scratch 'workbench'
$null = New-Item -ItemType Directory -Path $copy,(Join-Path $copy '.runtime'),(Join-Path $copy 'tools'),
  (Join-Path $copy 'editor'),(Join-Path $copy 'scripts')
foreach ($relative in 'Install.ps1','profiles.json','tools/package.json','tools/package-lock.json',
         'editor/settings.json','scripts/Initialize-Profiles.ps1') {
  Copy-Item -LiteralPath (Join-Path $root $relative) -Destination (Join-Path $copy $relative)
}
Copy-Item -LiteralPath (Join-Path $root '.runtime/llama-vscode-0.0.79.vsix') -Destination (Join-Path $copy '.runtime')
$oldCache = $env:npm_config_cache
$env:npm_config_cache = Join-Path $Scratch 'npm-cache'
try {
  & (Join-Path $copy 'Install.ps1') -SkipShortcuts
  & (Join-Path $copy 'Install.ps1') -SkipShortcuts -SkipEditor -OfflineTools
} finally { $env:npm_config_cache = $oldCache }
$lock = 'tools/package-lock.json'
if ((Get-FileHash -LiteralPath (Join-Path $root $lock)).Hash -ne
    (Get-FileHash -LiteralPath (Join-Path $copy ".runtime/$lock")).Hash) { throw 'Installation changed the lockfile.' }
$pi = Join-Path $copy '.runtime/tools/node_modules/@earendil-works/pi-coding-agent/package.json'
$qwen = Join-Path $copy '.runtime/tools/node_modules/@qwen-code/qwen-code/package.json'
$extensions = Get-ChildItem (Join-Path $copy '.runtime/editor-extensions') -Directory -Filter 'ggml-org.llama-vscode-0.0.79'
if (!(Test-Path $pi) -or !(Test-Path $qwen) -or !$extensions) { throw 'Isolated installation did not provide the expected tools.' }
$backup = Join-Path $Scratch 'snapshot'
$null = & (Join-Path $PSScriptRoot 'Backup-Configuration.ps1') -Destination $backup
$sourceHash = (Get-FileHash -LiteralPath (Join-Path $root 'profiles.json')).Hash
& (Join-Path $PSScriptRoot 'Restore-Configuration.ps1') -Root $copy -Backup $backup -WhatIf
& (Join-Path $PSScriptRoot 'Restore-Configuration.ps1') -Root $copy -Backup $backup -Confirm:$false
$manifest = @(Get-Content -LiteralPath (Join-Path $backup 'manifest.json') -Raw | ConvertFrom-Json)
foreach ($row in $manifest) {
  if ((Get-FileHash -LiteralPath (Join-Path $copy $row.path)).Hash -ne $row.sha256) {
    throw "Restored hash mismatch: $($row.path)"
  }
}
if ((Get-FileHash -LiteralPath (Join-Path $root 'profiles.json')).Hash -ne $sourceHash) { throw 'Production config changed.' }
$invalid = Join-Path $Scratch 'invalid'
Copy-Item -LiteralPath $backup -Destination $invalid -Recurse
Add-Content -LiteralPath (Join-Path $invalid 'profiles.json') -Value 'tamper'
$rejected = $false
try { & (Join-Path $PSScriptRoot 'Restore-Configuration.ps1') -Root $copy -Backup $invalid -Confirm:$false }
catch { $rejected = $_.Exception.Message -match 'Backup hash mismatch' }
if (!$rejected) { throw 'Restore did not reject an invalid snapshot.' }
$record = [ordered]@{fresh_public_registry_npm_install=$true;offline_cached_npm_reinstall=$true;editor_vsix='0.0.79';
  pi=(Get-Content $pi -Raw | ConvertFrom-Json).version;qwen=(Get-Content $qwen -Raw | ConvertFrom-Json).version;
  configuration_files_restored=$manifest.Count;hashes_verified=$true;corruption_rejected=$true;
  production_configuration_untouched=$true}
$record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'evidence/restore-hardening.json') -Encoding utf8
$record | ConvertTo-Json -Compress
