param([string]$Root = (Split-Path -Parent $PSScriptRoot))
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $Root '.runtime'
$null = New-Item -ItemType Directory -Force -Path $runtime
$config = Get-Content -LiteralPath (Join-Path $Root 'profiles.json') -Raw | ConvertFrom-Json
$localConfig = Join-Path $Root 'profiles.local.json'
if (Test-Path -LiteralPath $localConfig) { $config = Get-Content -LiteralPath $localConfig -Raw | ConvertFrom-Json }

function Write-NewJson([string]$Path, $Data) {
  if (Test-Path -LiteralPath $Path) { return }
  $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path)
  [IO.File]::WriteAllText($Path, ($Data | ConvertTo-Json -Depth 20) + [Environment]::NewLine,
                         [Text.UTF8Encoding]::new($false))
}

$providers = foreach ($name in @('reasoning','a100')) {
  $profile = $config.services.$name
  @{
    id = $profile.model_id
    name = $profile.label
    baseUrl = "http://127.0.0.1:$($profile.port)/v1"
    envKey = 'WORKBENCH_LOOPBACK_KEY'
    generationConfig = @{
      contextWindowSize = $(if ($profile.context) { $profile.context } else { 131072 })
      maxTokens = 8192
    }
  }
}
Write-NewJson (Join-Path $runtime 'qwen/settings.json') @{
  security = @{ auth = @{ selectedType = 'openai' } }
  model = @{ name = $config.services.reasoning.model_id }
  modelProviders = @{ openai = @($providers) }
  telemetry = @{ enabled = $false }
  general = @{ enableAutoUpdate = $false }
}
$piProviders = @{}
for ($i = 0; $i -lt $providers.Length; $i++) {
  $provider = $providers[$i]
  $piProvider = @('workbench','workbench-a100')[$i]
  $piProviders[$piProvider] = @{
    baseUrl = $provider.baseUrl
    apiKey = 'local-loopback'
    api = 'openai-completions'
    models = @(@{id = $provider.id; name = $provider.name; contextWindow = $provider.generationConfig.contextWindowSize; maxTokens = 8192; input = @('text'); reasoning = $false})
  }
}
Write-NewJson (Join-Path $runtime 'pi/models.json') @{ providers = $piProviders }
Write-NewJson (Join-Path $runtime 'opencode.json') @{
  model = "workbench/$($providers[0].id)"
  provider = @{
    workbench = @{
      npm = '@ai-sdk/openai-compatible'
      name = 'Local AI Workbench'
      options = @{ baseURL = $providers[0].baseUrl; apiKey = 'local-loopback' }
      models = @{ $providers[0].id = @{ name = $providers[0].name; limit = @{ context = $config.services.reasoning.context; output = 8192 } } }
    }
  }
  mcp = @{}
  permission = @{ edit = 'ask'; bash = 'ask' }
}

$editorFile = Join-Path $runtime 'editor-user/User/settings.json'
$editor = Get-Content -LiteralPath (Join-Path $Root 'editor/settings.json') -Raw | ConvertFrom-Json
$editor.'llama-vscode.endpoint' = "http://127.0.0.1:$($config.services.autocomplete.port)"
$editor.'llama-vscode.endpoint_chat' = "http://127.0.0.1:$($config.services.reasoning.port)"
$editor.'llama-vscode.endpoint_tools' = $editor.'llama-vscode.endpoint_chat'
$editor.'llama-vscode.ai_model' = $config.services.reasoning.model_id
Write-NewJson $editorFile $editor
Write-NewJson (Join-Path $runtime 'editor-user/User/tasks.json') @{
  version = '2.0.0'
  tasks = @(foreach ($harness in @('Pi','Qwen')) {
    @{
      label = "Local AI: Open $harness in this workspace"
      type = 'process'
      command = (Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe')
      args = @('-NoProfile','-File',(Join-Path $Root 'Open-Workbench.ps1'),'-App',$harness,'-Project','${workspaceFolder}')
      problemMatcher = @()
      presentation = @{reveal = 'always'; panel = 'dedicated'}
    }
  })
}
