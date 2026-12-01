@echo off
setlocal DisableDelayedExpansion
set "workbench_qwen_runtime=%~dp0..\..\.runtime"
set "workbench_qwen_node=%workbench_qwen_runtime%\node-v26.12.1-win-x64\node.exe"
set "workbench_qwen_entry=%workbench_qwen_runtime%\tools\node_modules\@qwen-code\qwen-code\cli-entry.js"
if not exist "%workbench_qwen_node%" (
  >&2 echo Workbench's Qwen Code runtime is missing. Run scripts\Install-QwenRuntime.ps1.
  exit /b 1
)
if not exist "%workbench_qwen_entry%" (
  >&2 echo Workbench's pinned Qwen Code package is missing. Run Install.ps1.
  exit /b 1
)
"%workbench_qwen_node%" "%workbench_qwen_entry%" %*
exit /b %errorlevel%
