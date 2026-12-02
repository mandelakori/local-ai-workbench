param([switch]$StartAtLogin)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.runtime'
$programs = Join-Path ([Environment]::GetFolderPath('Programs')) 'Local AI Workbench'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$null = New-Item -ItemType Directory -Path $programs, (Join-Path $runtime 'shortcut-backups') -Force
$shell = New-Object -ComObject WScript.Shell
$powershell = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
$entry = Join-Path $root 'Open-Workbench.ps1'
function Set-WorkbenchShortcut([string]$Folder, [string]$Name, [string]$Arguments, [bool]$Hide) {
  $file = Join-Path $Folder "$Name.lnk"
  if (Test-Path -LiteralPath $file) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-ffff'
    Copy-Item -LiteralPath $file -Destination (Join-Path $runtime "shortcut-backups/$stamp-$Name.lnk")
  }
  $link = $shell.CreateShortcut($file)
  $link.TargetPath = $powershell
  $window = if ($Hide) { '-WindowStyle Hidden ' } else { '' }
  $errors = if ($Hide) { ' -ShowErrors' } else { '' }
  $link.Arguments = "-NoProfile ${window}-File `"$entry`" $Arguments$errors"
  if ($Hide) { $link.WorkingDirectory = $root }
  else { $link.WorkingDirectory = [Environment]::GetFolderPath('MyDocuments') }
  $link.Save()
}
Set-WorkbenchShortcut $desktop 'Local AI Workbench' '-App Manager -AutoStart' $true
Set-WorkbenchShortcut $programs 'Local AI Workbench' '-App Manager -AutoStart' $true
Set-WorkbenchShortcut $programs 'Local AI Manager' '-App Manager' $true
Set-WorkbenchShortcut $programs 'Local AI VS Code' '-App Editor' $true
Set-WorkbenchShortcut $programs 'Pi Coding Terminal' '-App Pi' $false
Set-WorkbenchShortcut $programs 'Qwen Code Terminal' '-App Qwen' $false
Set-WorkbenchShortcut $programs 'Qwen Code Desktop' '-App QwenDesktop' $true
if (Test-Path -LiteralPath (Join-Path $runtime 'cdesktop/server.exe')) {
  Set-WorkbenchShortcut $programs 'Local AI cdesktop' '-App Cdesktop' $true
}
if ($StartAtLogin) {
  Set-WorkbenchShortcut ([Environment]::GetFolderPath('Startup')) 'Local AI Workbench' '-App Manager -AutoStart' $true
}
