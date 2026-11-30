param([ValidateSet('Windows','SolidWorks','Both')][string]$Integration = 'Both')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.runtime'
$directory = Join-Path $runtime 'pi-integrations'
$null = New-Item -ItemType Directory -Path $directory -Force
& (Join-Path $PSScriptRoot 'Initialize-Profiles.ps1') -Root $root
$modelFile = Join-Path $directory 'models.json'
if (!(Test-Path -LiteralPath $modelFile)) { Copy-Item -LiteralPath (Join-Path $runtime 'pi/models.json') -Destination $modelFile }

$config = Join-Path $directory 'mcp.json'
$data = if (Test-Path -LiteralPath $config) { Get-Content -LiteralPath $config -Raw | ConvertFrom-Json -AsHashtable } else { @{mcpServers = @{}} }
$homeDir = $env:USERPROFILE
if ($Integration -in 'Windows','Both') {
  $windows = Join-Path $homeDir 'Downloads/windows-mcp-server-1.3.28-win-x64/Sbroenne.WindowsMcp.exe'
  if (!(Test-Path -LiteralPath $windows)) { throw 'The inventoried Windows MCP executable is missing.' }
  $data.mcpServers.windows = @{command=$windows; timeout=20}
}
if ($Integration -in 'SolidWorks','Both') {
  $local = Join-Path $homeDir 'LocalAI'
  $python = Join-Path $local 'SolidworksMCP-python/.venv/Scripts/python.exe'
  $bridge = Join-Path $local 'scripts/solidworks-stdio.py'
  if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $bridge)) { throw 'The inventoried SolidWorks MCP environment is missing.' }
  $data.mcpServers.solidworks = @{command=$python; args=@($bridge); cwd=(Split-Path -Parent $bridge); timeout=35}
}
if (Test-Path -LiteralPath $config) {
  $backup = Join-Path $directory ('mcp-' + (Get-Date -Format 'yyyyMMdd-HHmmss-ffff') + '.json')
  Copy-Item -LiteralPath $config -Destination $backup
}
[IO.File]::WriteAllText($config, ($data | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
$directory
