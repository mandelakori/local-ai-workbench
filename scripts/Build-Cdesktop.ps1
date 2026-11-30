param(
  [string]$BuildRoot = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Codex/LocalAI-CDT'),
  [string]$CargoBin,
  [string]$RustupHome,
  [string]$LibClangPath,
  [switch]$BootstrapToolchain
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$revision = '75bd015e88f9797d785c9fabcfca03c7151fd5cc'
$source = Join-Path $BuildRoot 'src'
$patch = Join-Path $root 'patches/cdesktop-qwen.patch'
$null = New-Item -ItemType Directory -Path $BuildRoot -Force
$env:CARGO_HOME = Join-Path $BuildRoot 'cargo'
$env:CARGO_TARGET_DIR = Join-Path $BuildRoot 'target'
if ($BootstrapToolchain) {
  $RustupHome = Join-Path $BuildRoot 'rustup'
  $env:RUSTUP_HOME = $RustupHome
  $CargoBin = Join-Path $env:CARGO_HOME 'bin'
  if (!(Test-Path -LiteralPath (Join-Path $CargoBin 'cargo.exe'))) {
    $installer = Join-Path $BuildRoot 'rustup-init.exe'
    Invoke-WebRequest 'https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe' -OutFile $installer
    & $installer -y --no-modify-path --profile minimal --default-toolchain nightly-2025-12-04
    if ($LASTEXITCODE) { throw 'Pinned MSVC Rust toolchain installation failed.' }
  }
  $clangRoot = Join-Path $BuildRoot 'libclang'
  $LibClangPath = Join-Path $clangRoot 'clang/native'
  if (!(Test-Path -LiteralPath (Join-Path $LibClangPath 'libclang.dll'))) {
    uv pip install --target $clangRoot libclang==18.1.1
    if ($LASTEXITCODE) { throw 'Pinned libclang installation failed.' }
  }
}
if ($RustupHome) { $env:RUSTUP_HOME = $RustupHome }
if ($CargoBin) { $env:PATH = "$CargoBin;$env:PATH" }
if ($LibClangPath) { $env:LIBCLANG_PATH = $LibClangPath }
$env:CARGO_BUILD_JOBS = '3'
$env:CARGO_NET_GIT_FETCH_WITH_CLI = 'true'
$env:GIT_CONFIG_COUNT = '1'
$env:GIT_CONFIG_KEY_0 = 'core.longpaths'
$env:GIT_CONFIG_VALUE_0 = 'true'
$env:CDT_LOCAL_BUILD = '1'
$env:CI = 'true'

if (!(Test-Path -LiteralPath (Join-Path $source '.git'))) {
  git clone --filter=blob:none https://github.com/cdesktop-ai/cdesktop.git $source
  if ($LASTEXITCODE) { throw 'Could not download cdesktop source.' }
  git -C $source checkout --detach $revision
  if ($LASTEXITCODE) { throw 'Could not select the pinned cdesktop revision.' }
}
if ((git -C $source rev-parse HEAD) -ne $revision) { throw 'Build directory is on a different cdesktop revision.' }
git -C $source apply --reverse --check $patch 2>$null
if ($LASTEXITCODE) {
  git -C $source apply --check $patch
  if ($LASTEXITCODE) { throw 'The cdesktop patch does not match the pinned tree.' }
  git -C $source apply $patch
  if ($LASTEXITCODE) { throw 'The cdesktop patch could not be applied.' }
}

Push-Location -LiteralPath $source
try {
  npm.cmd exec --yes --package=pnpm@10.13.1 -- pnpm install --frozen-lockfile
  if ($LASTEXITCODE) { throw 'cdesktop web dependency installation failed.' }
  npm.cmd exec --yes --package=pnpm@10.13.1 -- pnpm --filter '@vibe/local-web' run build
  if ($LASTEXITCODE) { throw 'cdesktop web build failed.' }
  cargo.exe build --locked --bin server --features rust-embed/debug-embed
  if ($LASTEXITCODE) { throw 'cdesktop Windows build failed. Check MSVC and LIBCLANG_PATH.' }
} finally { Pop-Location }

$destination = Join-Path $root '.runtime/cdesktop'
$null = New-Item -ItemType Directory -Path $destination -Force
Copy-Item -LiteralPath (Join-Path $env:CARGO_TARGET_DIR 'debug/server.exe') -Destination $destination -Force
& (Join-Path $PSScriptRoot 'Install-Shortcuts.ps1')
