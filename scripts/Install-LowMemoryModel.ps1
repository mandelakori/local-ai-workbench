[CmdletBinding()]
param([string]$Root = (Split-Path -Parent $PSScriptRoot))
$ErrorActionPreference = 'Stop'
$directory = Join-Path $Root '.runtime/models'
$null = New-Item -ItemType Directory -Path $directory -Force
$name = 'Qwen3.5-9B-Q4_K_M.gguf'
$target = Join-Path $directory $name
$hash = 'CD76EC205963B3B33350093E6904D9DE16C4E666FD104E1F632D25C7F15F2A13'
if (Test-Path -LiteralPath $target) {
  if ((Get-FileHash -LiteralPath $target).Hash -ne $hash) { throw 'Existing model hash does not match the pinned release.' }
  Get-Item -LiteralPath $target
  return
}
$partial = "$target.partial"
$url = 'https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF/resolve/d9006465af6fc714af653e381fbfa55ead5af84b/Qwen3.5-9B-Q4_K_M.gguf'
& curl.exe --location --fail --silent --show-error --retry 2 --continue-at - --output $partial $url
if ($LASTEXITCODE) { throw "Model download failed ($LASTEXITCODE). Its partial file is available for retry." }
if ((Get-FileHash -LiteralPath $partial).Hash -ne $hash) { throw 'Downloaded model hash does not match the pinned release.' }
Move-Item -LiteralPath $partial -Destination $target
Get-Item -LiteralPath $target
