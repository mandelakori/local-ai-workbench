[CmdletBinding()]
param([ValidateSet('Capture','Validate')][string]$Phase = 'Validate',
      [switch]$StartApps, [switch]$AllowSameBoot, [switch]$SkipSolidWorks)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.runtime'
$null = New-Item -ItemType Directory -Path $runtime -Force
$baselinePath = Join-Path $runtime 'reboot-baseline.json'
$resultPath = Join-Path $runtime 'reboot-verification.json'
$boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString('o')

function ConfigurationHashes {
  foreach ($name in (& (Join-Path $PSScriptRoot 'Configuration-Files.ps1'))) {
    $path = Join-Path $root $name
    if (Test-Path -LiteralPath $path -PathType Leaf) {
      [ordered]@{path=$name;sha256=(Get-FileHash -LiteralPath $path).Hash}
    }
  }
}

$null = Add-Type -AssemblyName System.Net.Http
$handler = New-Object Net.Http.HttpClientHandler
$handler.UseProxy = $false
$client = New-Object Net.Http.HttpClient($handler)
$client.Timeout = [TimeSpan]::FromSeconds(150)
function LocalJson([int]$Port, [string]$Path, $Body) {
  $url = "http://127.0.0.1:$Port$Path"
  if ($null -eq $Body) { return ($client.GetStringAsync($url).GetAwaiter().GetResult() | ConvertFrom-Json) }
  $httpBody = New-Object Net.Http.StringContent(($Body | ConvertTo-Json -Depth 10 -Compress), [Text.Encoding]::UTF8, 'application/json')
  $response = $client.PostAsync($url, $httpBody).GetAwaiter().GetResult()
  try {
    $null = $response.EnsureSuccessStatusCode()
    $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
  } finally { $response.Dispose(); $httpBody.Dispose() }
}

try {
  $localConfig = Join-Path $root 'profiles.local.json'
  $configPath = if (Test-Path -LiteralPath $localConfig) { $localConfig } else { Join-Path $root 'profiles.json' }
  $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
  $desktopPort = if ($config.cdesktop_port) { [int]$config.cdesktop_port } else { 43872 }
  $hashes = @(ConfigurationHashes)
  if ($Phase -eq 'Capture') {
    $saved = Get-Content -LiteralPath (Join-Path $root 'evidence/cdesktop-local-ac.json') -Raw | ConvertFrom-Json
    $session = LocalJson $desktopPort "/api/sessions/$($saved.session)"
    if (!$session.success -or $session.data.id -ne $saved.session) {throw 'The pre-reboot cdesktop session could not be read.'}
    [ordered]@{boot_utc=$boot;configuration=$hashes;session=$saved.session;workspace=$saved.workspace} |
      ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $baselinePath -Encoding utf8
    Get-Item -LiteralPath $baselinePath
    return
  }

  $baseline = Get-Content -LiteralPath $baselinePath -Raw | ConvertFrom-Json
  $results = [ordered]@{boot_before=$baseline.boot_utc;boot_now=$boot;real_reboot=$baseline.boot_utc -ne $boot;checks=@()}
  function Check([string]$CheckName, [scriptblock]$Action) {
    try { $detail = & $Action; $results.checks += [ordered]@{name=$CheckName;passed=$true;detail=$detail} }
    catch { $results.checks += [ordered]@{name=$CheckName;passed=$false;detail=$_.Exception.Message} }
  }
  if (!$results.real_reboot -and !$AllowSameBoot) { throw 'Windows has not rebooted since Capture. Use -AllowSameBoot for a rehearsal.' }
  Check 'Start menu shortcut targets' {
    $programs = Join-Path ([Environment]::GetFolderPath('Programs')) 'Local AI Workbench'
    $shell = New-Object -ComObject WScript.Shell
    $names = 'Local AI Manager','Local AI cdesktop','Local AI VS Code','Pi Coding Terminal','Qwen Code Terminal','Qwen Code Desktop'
    foreach ($name in $names) {
      $file = Join-Path $programs "$name.lnk"
      if (!(Test-Path -LiteralPath $file)) { throw "Missing shortcut: $name" }
      $link = $shell.CreateShortcut($file)
      if (!(Test-Path -LiteralPath $link.TargetPath) -or $link.TargetPath -notmatch '\\WindowsPowerShell\\') {throw "Invalid shortcut target: $name"}
    }
    "$($names.Count) installed shortcut targets verified"
  }
  Check 'Configuration persistence' {
    $actual = @{}; foreach ($entry in $hashes) { $actual[$entry.path] = $entry.sha256 }
    foreach ($entry in $baseline.configuration) {
      if ($actual[$entry.path] -ne $entry.sha256) {throw "Configuration hash changed: $($entry.path)"}
    }
    "$($baseline.configuration.Count) baseline hashes verified"
  }
  if ($StartApps) {
    & (Join-Path $root 'Open-Workbench.ps1') -App Manager -AutoStart
    & (Join-Path $root 'Open-Workbench.ps1') -App Cdesktop
  }
  foreach ($name in 'reasoning','autocomplete','rerank') {
    Check "$name endpoint, model ID, and credential-free health" {
      $spec = $config.services.$name
      $deadline = (Get-Date).AddSeconds(120)
      do {
        try {
          $health = LocalJson $spec.port '/health'
          $models = LocalJson $spec.port '/v1/models'
          if ($health.status -eq 'ok' -and $spec.model_id -in $models.data.id) { return "Port $($spec.port) verified" }
        } catch { }
        Start-Sleep -Seconds 2
      } while ((Get-Date) -lt $deadline)
      throw "Port $($spec.port) failed health or model identity. Open the manager and click Start All."
    }
  }
  Check 'No duplicate or orphaned local model processes' {
    $owners = @(Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" | Where-Object {
      $_.CommandLine -match [Regex]::Escape((Join-Path $root 'manager.py')) })
    if ($owners.Count -ne 1) {throw "Expected one Workbench manager, found $($owners.Count)."}
    foreach ($name in 'reasoning','autocomplete','rerank') {
      $port = $config.services.$name.port
      $listener = @(Get-NetTCPConnection -State Listen -LocalPort $port | Where-Object LocalAddress -eq '127.0.0.1')
      if ($listener.Count -ne 1) {throw "Expected one loopback listener on $port."}
      $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener[0].OwningProcess)"
      if ($process.ParentProcessId -ne $owners[0].ProcessId) {throw "Port $port is not supervised by the Workbench manager."}
    }
    'One manager and one owned listener per local model'
  }
  Check 'cdesktop session persistence' {
    $response = LocalJson $desktopPort "/api/sessions/$($baseline.session)"
    if (!$response.success -or $response.data.id -ne $baseline.session) {throw 'The saved cdesktop session did not reopen.'}
    $baseline.session
  }
  Check 'Local reasoning response without paid or placeholder credentials' {
    $spec = $config.services.reasoning
    $answer = LocalJson $spec.port '/v1/chat/completions' @{model=$spec.model_id;
      messages=@(@{role='user';content='Reply with exactly WORKBENCH-712 and no other text.'});
      temperature=0;seed=42;max_tokens=32;chat_template_kwargs=@{enable_thinking=$false}}
    if ($answer.choices[0].message.content -notmatch 'WORKBENCH-712') {throw 'Local reasoning fixture returned an unexpected result.'}
    'Unauthenticated loopback chat returned WORKBENCH-712'
  }
  Check 'VS Code autocomplete configuration and two-thread FIM endpoint' {
    $settings = Get-Content -LiteralPath (Join-Path $runtime 'editor-user/User/settings.json') -Raw | ConvertFrom-Json
    $port = $config.services.autocomplete.port
    if ($settings.'llama-vscode.endpoint' -ne "http://127.0.0.1:$port") {throw 'The editor profile points to a different FIM endpoint.'}
    if (!(Get-ChildItem (Join-Path $runtime 'editor-extensions') -Directory -Filter 'ggml-org.llama-vscode-*')) {throw 'llama.vscode extension not found.'}
    $fill = LocalJson $port '/infill' @{input_prefix='def square(number):' + "`n    return ";input_suffix="`n`nassert square(4) == 16`n";n_predict=12;temperature=0;seed=42}
    if ($fill.content -notmatch 'number\s*(\*\*\s*2|\*\s*number)') {throw 'FIM output did not square the value.'}
    'Endpoint returned correct code. Verify ghost text and Tab separately in the editor.'
  }
  if (!$SkipSolidWorks) {
    Check 'Native SolidWorks MCP connectivity' {
      $python = Join-Path $env:USERPROFILE 'LocalAI/SolidworksMCP-python/.venv/Scripts/python.exe'
      $probe = & $python (Join-Path $PSScriptRoot 'Verify-SolidWorks.py') --discover
      if ($LASTEXITCODE -or !($probe -match 'list_open_documents top-level keys')) {throw 'Native SolidWorks MCP discovery failed.'}
      'stdio handshake and tool discovery passed'
    }
  }
  $results | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $resultPath -Encoding utf8
  $results.checks | ForEach-Object { [pscustomobject]$_ } | Format-Table -AutoSize
  if (@($results.checks | Where-Object { !$_.passed }).Count) { exit 1 }
} finally {
  $client.Dispose()
  $handler.Dispose()
}
