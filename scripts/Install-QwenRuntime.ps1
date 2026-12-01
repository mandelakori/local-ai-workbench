param([string]$Archive)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$version = '26.12.1'
$name = "node-v$version-win-x64"
$archiveHash = 'B3EFD5C70CBA3308ED46E7E699A9B8AAC075BBC6B027FCB39C84C31ACC25E2B4'
$nodeHash = '1C63F1417E2E26D83CA9A9EC1D548524AB1305BC7209D90EBCA56257FF0D84ED'
$destination = Join-Path $root ".runtime/$name"

function Confirm-Node([string]$Directory) {
  $exe = Join-Path $Directory 'node.exe'
  if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or
      (Get-FileHash -LiteralPath $exe).Hash -ne $nodeHash) {
    throw "Node.js executable is missing or does not match the official hash in $Directory."
  }
  $identity = & $exe -p "[process.version, process.platform, process.arch].join(' ')"
  if ($LASTEXITCODE -ne 0 -or $identity -ne "v$version win32 x64") {
    throw "Unexpected Node.js runtime identity: $identity"
  }
}

if (Test-Path -LiteralPath $destination) {
  Confirm-Node $destination
  $destination
  return
}

$stage = Join-Path $root ('.runtime/node-install-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $stage
try {
  if (!$Archive) {
    $Archive = Join-Path $stage "$name.zip"
    Invoke-WebRequest "https://nodejs.org/dist/v$version/$name.zip" -UseBasicParsing -OutFile $Archive
  }
  if ((Get-FileHash -LiteralPath $Archive).Hash -ne $archiveHash) {
    throw 'The Node.js archive does not match the official SHA-256.'
  }
  Expand-Archive -LiteralPath $Archive -DestinationPath $stage
  $extracted = Join-Path $stage $name
  Confirm-Node $extracted
  [IO.Directory]::Move($extracted, $destination)
} finally {
  $runtime = (Resolve-Path -LiteralPath (Join-Path $root '.runtime')).Path
  $stagedPath = (Resolve-Path -LiteralPath $stage).Path
  if ((Split-Path -Parent $stagedPath) -eq $runtime -and
      (Split-Path -Leaf $stagedPath) -match '^node-install-[0-9a-f]{32}$') {
    Remove-Item -LiteralPath $stagedPath -Recurse -Force
  }
}
$destination
