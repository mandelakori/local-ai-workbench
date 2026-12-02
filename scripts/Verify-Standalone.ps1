[CmdletBinding()]
param([ValidateSet('Capture','Validate')][string]$Phase = 'Validate',
      [ValidateRange(0,900)][int]$WatchSeconds = 0)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.runtime'
$baselinePath = Join-Path $runtime 'standalone-baseline.json'
$receiptPath = Join-Path $runtime 'standalone-verification.json'
$boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime()
if ($Phase -eq 'Capture') {
  $marker = 'WORKBENCH-STANDALONE-' + [guid]::NewGuid().ToString('N').Substring(0,8)
  $continueMarker = 'WORKBENCH-CONTINUE-' + [guid]::NewGuid().ToString('N').Substring(0,8)
  $fixtureRoot = Join-Path $runtime ('standalone-smoke-' + (Get-Date -Format 'yyyyMMddHHmmss'))
  $null = New-Item -ItemType Directory -Path $fixtureRoot
  $fixture = Join-Path $fixtureRoot 'square.py'
  @('def square(number):','    return ','','assert square(4) == 16') |
      Set-Content -LiteralPath $fixture -Encoding ascii
  $editFixture = Join-Path $fixtureRoot 'inline_edit.py'
  @('def increment(number):','    return number + 1','','assert increment(3) == 5') |
      Set-Content -LiteralPath $editFixture -Encoding ascii
  [ordered]@{boot_utc=$boot.ToString('o');fixture=$fixture;edit_fixture=$editFixture;
             marker=$marker;continue_marker=$continueMarker} |
      ConvertTo-Json | Set-Content -LiteralPath $baselinePath -Encoding utf8
  "Editor fixture: $fixture"
  "Continue inline edit fixture: $editFixture"
  "cdesktop prompt: Reply with exactly $marker and no other text."
  "Continue chat prompt: Reply with exactly $continueMarker and no other text."
  return
}
$baseline = Get-Content -LiteralPath $baselinePath -Raw | ConvertFrom-Json
$newBoot = $boot -gt [DateTimeOffset]::Parse($baseline.boot_utc).UtcDateTime
$deadline = [DateTime]::UtcNow.AddSeconds($WatchSeconds)
$managerPath = Join-Path $root 'manager.py'
$serverPath = Join-Path $runtime 'cdesktop/server.exe'
$user = [Environment]::GetFolderPath('UserProfile')
$continueRoot = Join-Path $user 'LocalAI/continue-milestone1'
$editorData = Join-Path $continueRoot 'userdata'
$continueSessions = Join-Path $continueRoot 'continue/sessions'
if (!(Test-Path -LiteralPath (Join-Path $continueRoot 'Start-AISAK-Local.ps1'))) {
  $editorData = $null
  $continueSessions = Join-Path $user '.continue/sessions'
}
$profilesPath = Join-Path $root 'profiles.local.json'
if (!(Test-Path -LiteralPath $profilesPath)) { $profilesPath = Join-Path $root 'profiles.json' }
$config = Get-Content -LiteralPath $profilesPath -Raw | ConvertFrom-Json
$desktopPort = if ($config.cdesktop_port) { [int]$config.cdesktop_port } else { 43872 }
$localPorts = 'reasoning','autocomplete','rerank' | ForEach-Object { [int]$config.services.$_.port }

function Has-CdesktopMarker {
  $logs = Get-ChildItem -Path (Join-Path $runtime 'cdesktop-data/sessions/*/*/processes/*.jsonl') -File -ErrorAction SilentlyContinue |
      Where-Object LastWriteTimeUtc -gt $boot
  foreach ($file in $logs) {
    $assistant = [Text.StringBuilder]::new()
    foreach ($line in (Get-Content -LiteralPath $file.FullName)) {
      try { $event = $line | ConvertFrom-Json -ErrorAction Stop } catch { continue }
      foreach ($item in ($event.Stdout -split '\r?\n')) {
        if ([string]::IsNullOrWhiteSpace($item)) { continue }
        try { $chunk = $item | ConvertFrom-Json -ErrorAction Stop } catch { continue }
        if (!$chunk) { continue }
        if ($chunk.Message.text) { $null = $assistant.Append($chunk.Message.text) }
        if ($chunk.PSObject.Properties['Done']) {
          if ($assistant.ToString().Contains($baseline.marker)) { return $true }
          $null = $assistant.Clear()
        }
      }
    }
  }
  return $false
}

function Has-ContinueMarker {
  if (!$baseline.continue_marker) { return $false }
  $sessions = Get-ChildItem -LiteralPath $continueSessions -Filter '*.json' -File -ErrorAction SilentlyContinue |
      Where-Object LastWriteTimeUtc -gt $boot
  foreach ($session in $sessions) {
    try { $history = (Get-Content -LiteralPath $session.FullName -Raw | ConvertFrom-Json -ErrorAction Stop).history }
    catch { continue }
    if (@($history | Where-Object {
      $_.message.role -eq 'assistant' -and ([string]$_.message.content).Contains($baseline.continue_marker)
    }).Count) { return $true }
  }
  return $false
}

do {
  $processes = Get-CimInstance Win32_Process
  $codex = @($processes | Where-Object {
    $_.Name -eq 'codex.exe' -or ($_.Name -eq 'ChatGPT.exe' -and $_.ExecutablePath -match '\\OpenAI\.Codex_')
  })
  $manager = @($processes | Where-Object {
    $_.Name -eq 'pythonw.exe' -and $_.CommandLine -match [Regex]::Escape($managerPath)
  })
  $cdesktop = @($processes | Where-Object { $_.ExecutablePath -eq $serverPath })
  $editor = @($processes | Where-Object {
    $_.Name -eq 'Code.exe' -and $_.CommandLine -notmatch '--type=' -and
      (!$editorData -or $_.CommandLine -match [Regex]::Escape($editorData))
  })
  $listeners = Get-NetTCPConnection -LocalAddress '127.0.0.1' -State Listen -ErrorAction SilentlyContinue
  $models = @(foreach ($port in $localPorts) {
    $listener = @($listeners | Where-Object LocalPort -eq $port)
    $owner = $processes | Where-Object ProcessId -eq $listener.OwningProcess | Select-Object -First 1
    [ordered]@{port=$port;pid=$owner.ProcessId;parent_pid=$owner.ParentProcessId;
               owned=($listener.Count -eq 1 -and $manager.Count -eq 1 -and
                      $owner.Name -eq 'llama-server.exe' -and $owner.ParentProcessId -eq $manager[0].ProcessId)}
  })
  $managerLog = Get-Content -LiteralPath (Join-Path $runtime 'manager.log') -Raw -ErrorAction SilentlyContinue
  $thisManager = if($manager.Count -eq 1 -and $managerLog -match "Workbench manager PID $($manager[0].ProcessId), parent PID ") {
    ($managerLog -split "Workbench manager PID $($manager[0].ProcessId), parent PID " | Select-Object -Last 1)
  } else { '' }
  $oneDesktop = @($listeners | Where-Object LocalPort -eq $desktopPort)
  $fixture = Get-Content -LiteralPath $baseline.fixture -Raw -ErrorAction SilentlyContinue
  $editFixture = if($baseline.edit_fixture) {
    Get-Content -LiteralPath $baseline.edit_fixture -Raw -ErrorAction SilentlyContinue
  }
  $checks = [ordered]@{
    rebooted=$newBoot
    codex_absent=($codex.Count -eq 0)
    manager_running=($manager.Count -eq 1)
    manager_owns_all_three_models=(@($models | Where-Object {!$_.owned}).Count -eq 0)
    notification_icon_registered=($thisManager -match 'Workbench notification icon registered')
    notification_icon_opened=($thisManager -match 'Workbench notification (icon activated|menu opened)')
    cdesktop_listener_owned=($cdesktop.Count -eq 1 -and $oneDesktop.Count -eq 1 -and
                            $oneDesktop[0].OwningProcess -eq $cdesktop[0].ProcessId)
    cdesktop_turn_completed=(Has-CdesktopMarker)
    continue_vscode_running=($editor.Count -ge 1)
    continue_chat_completed=(Has-ContinueMarker)
    completion_saved=($fixture -match '(?m)^\s+return\s+number\s*(\*\s*number|\*\*\s*2)\s*$')
    inline_edit_saved=($editFixture -match '(?m)^\s+return\s+(number\s*\+\s*2|2\s*\+\s*number)\s*$')
  }
  $passed = $checks.Values -notcontains $false
  [ordered]@{boot_utc=$boot.ToString('o');checked_utc=[DateTime]::UtcNow.ToString('o');passed=$passed;
             checks=$checks;manager_pid=$manager.ProcessId;cdesktop_pid=$cdesktop.ProcessId;models=$models} |
      ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $receiptPath -Encoding utf8
  if (!$passed -and [DateTime]::UtcNow -lt $deadline) { Start-Sleep -Seconds 4 }
} until ($passed -or [DateTime]::UtcNow -ge $deadline)
Get-Content -LiteralPath $receiptPath
if (!$passed) { exit 1 }
