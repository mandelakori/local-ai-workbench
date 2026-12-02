param(
  [ValidateSet('Manager','Pi','Qwen','QwenDesktop','Editor','Cdesktop')][string]$App = 'Manager',
  [switch]$AutoStart,
  [switch]$EnableMcp,
  [switch]$ShowErrors,
  [string]$Project,
  [ValidateSet('Local','A100')][string]$Inference = 'Local'
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$runtime = Join-Path $root '.runtime'
trap {
  if ($ShowErrors) {
    $message = $_.Exception.Message
    Add-Type -AssemblyName System.Windows.Forms
    $null = [Windows.Forms.MessageBox]::Show($message, 'Local AI Workbench', 0, 'Error')
  }
  throw $_
}

$env:USERPROFILE = [Environment]::GetFolderPath('UserProfile')
$env:LOCALAPPDATA = [Environment]::GetFolderPath('LocalApplicationData')
$env:APPDATA = [Environment]::GetFolderPath('ApplicationData')
$env:TEMP = Join-Path $env:LOCALAPPDATA 'Temp'
$env:TMP = $env:TEMP
$env:PATH = [Environment]::ExpandEnvironmentVariables(
    (@([Environment]::GetEnvironmentVariable('Path', 'Machine'),
       [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'))
Get-ChildItem Env: | Where-Object Name -Match '^(CODEX_.*|VIRTUAL_ENV|PYTHONHOME|PYTHONPATH|NODE_OPTIONS|TCL_LIBRARY|TK_LIBRARY)$' |
  ForEach-Object { Remove-Item -LiteralPath "Env:$($_.Name)" }
& (Join-Path $root 'scripts/Initialize-Profiles.ps1') -Root $root
$env:QWEN_HOME = Join-Path $runtime 'qwen'
$env:WORKBENCH_LOOPBACK_KEY = 'local-loopback'
$env:PATH = (Join-Path $runtime 'tools/node_modules/.bin') + ';' + $env:PATH
$env:DO_NOT_TRACK = '1'
$configPath = Join-Path $root 'profiles.local.json'
if (!(Test-Path -LiteralPath $configPath)) { $configPath = Join-Path $root 'profiles.json' }
$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
$model = if ($Inference -eq 'A100') { $config.services.a100.model_id } else { $config.services.reasoning.model_id }
if ($Project) { Set-Location -LiteralPath $Project }
if ($App -in 'Qwen', 'QwenDesktop') {
  $qwenNode = Join-Path $runtime 'node-v26.12.1-win-x64/node.exe'
  $qwenEntry = Join-Path $runtime 'tools/node_modules/@qwen-code/qwen-code/cli-entry.js'
  if (!(Test-Path -LiteralPath $qwenNode -PathType Leaf)) {
    throw 'Qwen Code requires the isolated runtime. Run scripts/Install-QwenRuntime.ps1.'
  }
  if (!(Test-Path -LiteralPath $qwenEntry -PathType Leaf)) {
    throw 'The pinned Qwen Code package is missing. Run Install.ps1.'
  }
}

switch ($App) {
  'Manager' {
    $python = Join-Path $env:LOCALAPPDATA 'Python/pythoncore-3.14-64/pythonw.exe'
    if (!(Test-Path -LiteralPath $python)) { $python = (Get-Command pythonw.exe -ErrorAction Stop).Source }
    $arguments = @('"' + (Join-Path $root 'manager.py') + '"')
    if ($AutoStart) { $arguments += '--auto-start' }
    $continueConfig = Join-Path $env:USERPROFILE '.continue/config.yaml'
    if ((Test-Path -LiteralPath $continueConfig -PathType Leaf) -and
        (Select-String -LiteralPath $continueConfig -Pattern '^\s*apiBase:\s*http://127\.0\.0\.1:8081/v1\s*$' -Quiet)) {
      $arguments += '--continue-compat'
    }
    Start-Process -FilePath $python -ArgumentList $arguments -WindowStyle Hidden -WorkingDirectory $root
  }
  'Pi' {
    $env:PI_CODING_AGENT_DIR = Join-Path $runtime 'pi'
    if ($EnableMcp) { $env:PI_CODING_AGENT_DIR = & (Join-Path $root 'scripts/Initialize-Mcp.ps1') }
    $provider = if ($Inference -eq 'A100') { 'workbench-a100' } else { 'workbench' }
    $pi = Join-Path $runtime 'tools/node_modules/.bin/pi.cmd'
    & $pi --offline --provider $provider --model $model
  }
  'Qwen' { & $qwenNode $qwenEntry --model $model --approval-mode default }
  'QwenDesktop' {
    # The official Qwen Code web shell owns the same sessions and permissions.
    & $qwenNode $qwenEntry serve --hostname 127.0.0.1 --port 43871 --open-with-auth
  }
  'Editor' {
    $continueLauncher = Join-Path $env:USERPROFILE 'LocalAI/continue-milestone1/Start-AISAK-Local.ps1'
    if (Test-Path -LiteralPath $continueLauncher -PathType Leaf) {
      if ($Project) { & $continueLauncher -Project (Get-Location).Path }
      else { & $continueLauncher }
      return
    }
    $code = @("$env:LOCALAPPDATA/Programs/Microsoft VS Code/bin/code.cmd",
              "$env:ProgramFiles/Microsoft VS Code/bin/code.cmd") |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if (!$code) { $code = (Get-Command code.cmd -ErrorAction Stop).Source }
    $editorArgs = @()
    if ($Project) { $editorArgs += (Get-Location).Path }
    & $code @editorArgs
  }
  'Cdesktop' {
    # Shadow only the Qwen shim in this process and its children.
    $env:PATH = (Join-Path $root 'scripts/qwen-runtime') + ';' + $env:PATH
    $server = Join-Path $runtime 'cdesktop/server.exe'
    if (!(Test-Path -LiteralPath $server)) { throw 'The patched cdesktop build is missing. Run scripts/Build-Cdesktop.ps1.' }
    $env:CDT_DATA_DIR = Join-Path $runtime 'cdesktop-data'
    $env:CDT_SKIP_SKILL_INSTALL = '1'
    $env:DISABLE_WORKTREE_CLEANUP = '1'
    $env:HOST = '127.0.0.1'
    $port = if ($config.cdesktop_port) { [int]$config.cdesktop_port } else { 43872 }
    if ($port -lt 1024 -or $port -gt 65535) { throw 'Invalid cdesktop loopback port in profiles.json.' }
    $url = "http://127.0.0.1:$port"
    $env:PORT = "$port"
    $env:BACKEND_PORT = "$port"
    $env:PREVIEW_PROXY_PORT = '0'
    $initialized = Join-Path $env:CDT_DATA_DIR '.workbench-initialized'
    function Open-CdesktopPage {
      if (!(Test-Path -LiteralPath $initialized)) {
        $configUri = "$url/api/config"
        $info = Invoke-RestMethod "$url/api/info" -TimeoutSec 10
        $appConfig = $info.data.config
        if (!$appConfig) { throw 'cdesktop did not return its local configuration.' }
        $null = & (Join-Path $root 'scripts/Backup-Configuration.ps1')
        $appConfig.executor_profile = [pscustomobject]@{executor='QWEN_CODE'}
        $appConfig.analytics_enabled = $false
        $result = Invoke-RestMethod $configUri -Method Put -ContentType 'application/json' `
          -Body ($appConfig | ConvertTo-Json -Depth 20) -TimeoutSec 10
        if (!$result.success) { throw 'cdesktop could not save the local defaults.' }
        $null = New-Item -ItemType File -Path $initialized
      }
      Start-Process "$url/"
    }
    $reply = $null
    try { $reply = Invoke-WebRequest "$url/" -UseBasicParsing -TimeoutSec 1 } catch {}
    if ($reply.StatusCode -eq 200 -and $reply.Content -match 'cdesktop') {
      Open-CdesktopPage
      return
    }
    Start-Process -FilePath $server -WindowStyle Hidden -WorkingDirectory $root `
      -RedirectStandardOutput (Join-Path $runtime 'cdesktop.out.log') `
      -RedirectStandardError (Join-Path $runtime 'cdesktop.err.log')
    for ($i = 0; $i -lt 20; $i++) {
      Start-Sleep -Milliseconds 500
      try { $reply = Invoke-WebRequest "$url/" -UseBasicParsing -TimeoutSec 1 } catch { continue }
      if ($reply.Content -match 'cdesktop') { Open-CdesktopPage; return }
    }
    throw 'cdesktop did not become available. Check .runtime/cdesktop.err.log.'
  }
}
