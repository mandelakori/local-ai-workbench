[CmdletBinding()]
param([switch]$SkipTools, [switch]$SkipEditor, [switch]$StartAtLogin, [switch]$SkipShortcuts,
      [switch]$OfflineTools)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$runtime = Join-Path $root '.runtime'
$null = New-Item -ItemType Directory -Path $runtime -Force
& (Join-Path $root 'scripts/Initialize-Profiles.ps1') -Root $root

if (!$SkipTools) {
  $tools = Join-Path $runtime 'tools'
  $null = New-Item -ItemType Directory -Path $tools -Force
  Copy-Item -LiteralPath (Join-Path $root 'tools/package.json'), (Join-Path $root 'tools/package-lock.json') -Destination $tools
  $npmArgs = @('--prefix', $tools, 'ci', '--no-audit', '--no-fund')
  if ($OfflineTools) { $npmArgs += '--offline' }
  npm.cmd @npmArgs
  if ($LASTEXITCODE) { throw 'The pinned npm installation failed.' }
  if (!$OfflineTools) { $null = & (Join-Path $root 'scripts/Install-QwenRuntime.ps1') }
}
if (!$SkipEditor) {
  $version = '0.0.79'
  $sha256 = 'D8AEE0F1E87C2ACF4D5BB3242C3E1C04EA029F0E37F6E473E044903F9F8B084C'
  $vsix = Join-Path $runtime "llama-vscode-$version.vsix"
  if (!(Test-Path -LiteralPath $vsix)) {
    $marketplace = 'https://marketplace.visualstudio.com/_apis/public/gallery'
    Invoke-WebRequest "$marketplace/publishers/ggml-org/vsextensions/llama-vscode/$version/vspackage" -OutFile $vsix
  }
  if ((Get-FileHash -LiteralPath $vsix).Hash -ne $sha256) { throw 'Unexpected llama.vscode VSIX hash.' }
  $editorExtensions = Join-Path $runtime 'editor-extensions'
  code.cmd --user-data-dir (Join-Path $runtime 'editor-user') --extensions-dir $editorExtensions --install-extension $vsix
  if ($LASTEXITCODE) { throw 'VS Code rejected the pinned VSIX.' }
  $editorRoot = Join-Path $env:USERPROFILE '.vscode/extensions'
  if (Test-Path -LiteralPath $editorRoot) {
    $languages = Get-ChildItem -LiteralPath $editorRoot -Directory | Where-Object {
      $_.Name -match '^(ms-python\.(python-|debugpy-|vscode-pylance-|vscode-python-envs-)|ms-vscode\.(cpptools-[0-9]|cmake-tools-))'
    }
    $userRegistry = Join-Path $editorRoot 'extensions.json'
    $workbenchRegistry = Join-Path $editorExtensions 'extensions.json'
    $registered = @(Get-Content -LiteralPath $workbenchRegistry -Raw | ConvertFrom-Json)
    $existing = if (Test-Path -LiteralPath $userRegistry) { Get-Content -LiteralPath $userRegistry -Raw | ConvertFrom-Json } else { @() }
    foreach ($extension in $languages) {
      $destination = Join-Path $editorExtensions $extension.Name
      if (!(Test-Path -LiteralPath $destination)) {
        $null = New-Item -ItemType Junction -Path $destination -Target $extension.FullName
      }
      $registration = $existing | Where-Object relativeLocation -eq $extension.Name | Select-Object -First 1
      if ($registration -and $registration.identifier.id -notin $registered.identifier.id) {
        $registration.location.path = '/' + $destination.Replace('\','/')
        $registration.metadata.pinned = $true
        $registered += $registration
      }
    }
    $backup = Join-Path $runtime ('editor-extensions-' + (Get-Date -Format 'yyyyMMdd-HHmmss-ffff') + '.json')
    Copy-Item -LiteralPath $workbenchRegistry -Destination $backup
    [IO.File]::WriteAllText($workbenchRegistry, (ConvertTo-Json -InputObject $registered -Depth 12), [Text.UTF8Encoding]::new($false))
  }
}

if (!$SkipShortcuts) {
  & (Join-Path $root 'scripts/Install-Shortcuts.ps1') -StartAtLogin:$StartAtLogin
}
