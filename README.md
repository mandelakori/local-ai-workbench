# Local AI Workbench 1.0.1 for Windows

The workbench reuses the installed llama.cpp runtime and GGUF files. Local inference and the Pi and Qwen Code launchers use loopback endpoints and need no paid AI account. The optional A100 profile connects to the existing Lambda instance through Windows OpenSSH.

## Daily use

On this laptop, double-click **Local AI Workbench** on the Windows desktop, or select the same entry in Start. It opens the manager and starts the three local models. Use **Open Coding UI** for cdesktop in your regular browser or **Open VS Code** for the existing **AISAK Local** Continue profile. The standalone installation lives under `%LOCALAPPDATA%\LocalAIWorkbench`. [Standalone launch, recovery and verification](STANDALONE.md)

1. Open **Local AI Manager** in **Start → Local AI Workbench**. Select **Start All** for the three local models. Wait for **Ready — Model ID verified**. The notification-area tooltip shows model status and warns below 4 GiB available. Right-click the icon for **Open Local AI Manager**, **Start All**, **Stop All**, individual **Start**, **Stop** and **Restart**, profile selection, and **Exit and stop managed services**. The close button hides the window and preserves its running services. The shortcut reopens the existing process.
2. For terminal coding, open **Pi Coding Terminal**. Pi, Qwen Code and OpenCode passed the AC-powered fixture. Pi remains the default terminal launcher.
3. For graphical Qwen sessions, open the cdesktop build when installed, or **Qwen Code Desktop** for the official Qwen Code web shell. The latter launches a localhost daemon with an ephemeral bearer token. The Qwen terminal remains available as **Qwen Code Terminal**.
4. Open **Local AI VS Code** for Continue. Use **Ctrl+L** to open chat, **Tab** to accept a completion, and **Ctrl+I** to edit selected code. Review the diff before accepting an edit. The existing **AISAK Local** profile uses the model and ports already in its configuration.
5. To use the A100, start its row in the manager. In cdesktop, choose Qwen Code and the configured A100 model. For a terminal project, run `powershell.exe -NoProfile -File .\Open-Workbench.ps1 -App Qwen -Project <path> -Inference A100` or select `Pi` with the same arguments. Closing the tunnel leaves the remote service running. Local weights and A100 weights are different quantizations.

All terminal launchers accept `-Project <path>`. Without it, a Start menu terminal starts in Documents. Only open a trusted project when enabling its tools. The Windows and SolidWorks bridges are opt-in through `-App Pi -EnableMcp`. For SolidWorks, start the licensed application and open the part you want to inspect. Pi connected to both bridges and listed their tools. The native SolidWorks document enumeration call also passed.

## Endpoints and profiles

| Service | Address | Runtime profile |
|---|---|---|
| Local reasoning | `http://127.0.0.1:8080/v1` | Selected 9B text profile, Q4_K_M, CUDA, 32,768 context, Q8 KV, with the 35B vision profile available |
| Qwen2.5 Coder | `http://127.0.0.1:8083/infill` | Base 1.5B Q4_K_M, CPU, one completion slot, 4,096 context |
| BGE reranker | `http://127.0.0.1:8084/reranking` | Q8_0, CPU, 2,048 context |
| A100 Qwen3.6 | `http://127.0.0.1:18081/v1` | SSH to remote loopback 18080, Q6_K, 131,072 context |
| cdesktop | `http://127.0.0.1:43872` | Patched upstream web app and Windows Rust server |
| Qwen Code Desktop | `http://127.0.0.1:43871` | Upstream Qwen Code web shell, authenticated browser launch |

### Reasoning profiles

Choose **Inference profile**, then **Apply** in the manager, or use the tray profile menu. The same localhost endpoint and model alias allow existing clients to stay configured. Finish active inference before switching. The selection persists in `.runtime/manager-preferences.json`.

This installation is set to `low-memory`. A fresh configuration starts with `performance` until an operator selects a different profile.

| Profile | Model and use |
|---|---|
| `performance` | Existing Qwen3.6 35B Q4_K_M, 32,768 context, 32 CPU expert layers, Q8 KV and the matching vision projector. Use it for image inputs and tasks that benefit from the larger model. |
| `low-memory` | Qwen3.5 9B Q4_K_M, 32,768 context, CUDA offload, Q8 KV, text only. Use it for multitasking. It unloads after 10 minutes without inference and reloads on demand. |
| `heretic-v2` | Qwen3.5 9B Heretic v2 Q4_K_M, with the same context, Q8 KV, CUDA offload and idle settings as `low-memory`. |
| `hauhaucs-aggressive` | Qwen3.5 9B HauhauCS Aggressive Q4_K_M, with the same context, Q8 KV, CUDA offload and idle settings as `low-memory`. |

Install the optional standard 9B weight with `powershell.exe -NoProfile -File .\scripts\Install-LowMemoryModel.ps1`. It resumes a partial download and checks the pinned SHA-256 before making the file available to the manager. The two-thread CPU autocomplete setting applies to all reasoning profiles.

The two 9B alternatives use the same `local-qwen` alias on port 8080. They appear when the manager next starts. If the original standalone 35B launcher owns 8080, finish work in its clients and stop it from its original launcher before switching. The manager protects external listeners. Once the endpoint is under Workbench control, **Apply** replaces the current reasoning model and keeps the CPU helpers running.

[Installed checkpoint provenance and matched 9B comparison](MODEL-COMPARISON.md)

Copy `profiles.json` to `profiles.local.json` for your own context, offload, profile membership and port settings. Restart the manager after editing. Clients retain their generated endpoint settings, so update the corresponding Qwen, Pi and editor settings if you change ports. Use the original 8080, 8083 and 8084 ports for compatibility with legacy tools. The manager recognizes services started elsewhere and leaves their processes under the original launcher’s control.

## Install or recover

For an existing complete v1.0.1 installation, use [the standalone migration](STANDALONE.md). It reuses the installed Continue profile. For a fresh source installation, open PowerShell 7 and run `pwsh -File .\Install.ps1 -SkipEditor` to install the pinned command-line packages and preserve your current VS Code extensions. The initial tool installation requires npm registry access. Day-to-day shortcuts use built-in Windows PowerShell. Startup at login is optional with `-StartAtLogin`.

Qwen Code uses a checksum-verified Node.js 26.12.1 Windows x64 runtime under `.runtime\node-v26.12.1-win-x64`. A normal online install provisions it. For an existing installation or an offline restore, run `powershell.exe -NoProfile -File .\scripts\Install-QwenRuntime.ps1`, adding `-Archive <path-to-node-zip>` to use a local official archive. Finish active Qwen turns and restart the Workbench cdesktop backend to pick up the new launcher environment. [Maintenance release and rollback](RELEASE-1.0.1.md)

The patched cdesktop source is in `patches/cdesktop-qwen.patch`. Run `scripts/Build-Cdesktop.ps1` with the Windows MSVC C++ build tools, Node 24, the pinned Rust nightly `nightly-2025-12-04`, and libclang on `LIBCLANG_PATH`. `-CargoBin`, `-RustupHome`, and `-LibClangPath` accept portable installations. `-BootstrapToolchain` installs the pinned Rust nightly and libclang 18.1.1 in the build directory using the official Rust installer and uv. The script builds Git revision `75bd015e88f9797d785c9fabcfca03c7151fd5cc` using its lockfiles and creates the Start menu shortcut. Keep the Cargo cache path short on Windows.

Run `scripts/Backup-Configuration.ps1` to snapshot configuration with SHA-256 checks. Use `scripts/Restore-Configuration.ps1 -Backup <path> -WhatIf` to preview a restore, then rerun without `-WhatIf`. Use `-Root <disposable-directory>` to restore elsewhere. Restore takes a fresh backup before applying the verified snapshot. Keep `.runtime/cdesktop-data` as a separate backup taken after cdesktop shuts down if you need conversations and session history. Preserve model weights and the compatible llama.cpp DLLs separately.

### Reconstruct or verify after a reboot

1. Install Node.js 24, Python 3.14 with Tk, Git, VS Code and the NVIDIA driver. Keep the checked-out Workbench, `LocalAI/runtime`, and the `LocalAI/models` hierarchy from the inventory at the expected paths. The public npm registry is needed on a fresh machine. An already populated cache works with `Install.ps1 -OfflineTools`. The day-to-day installation uses Windows PowerShell, with no Codex app dependency. The optional comparison runner uses the existing OpenCode 2.0.27 CLI at `AppData/Roaming/npm/node_modules/@opencode/cli`, installable with `npm install --global @opencode/cli@2.0.27`.
2. Copy the hash-verified cdesktop binary to `.runtime/cdesktop/server.exe` if recovering onto another installation. Use the pinned source build only when a valid binary is unavailable. MCP is optional and requires its installed native bridges. SolidWorks requires its own application license.
3. Run `Install.ps1 -SkipEditor`, then restore a verified configuration snapshot. On relocation, review the absolute file paths in MCP settings and the persisted cdesktop workspace list. Keep the existing database with its `sessions` directory when restoring cdesktop data.
4. Use the [standalone validation procedure](STANDALONE.md#verify-from-a-fresh-windows-session) to verify the actual desktop shortcut, cdesktop and Continue after restarting Windows with Codex closed.

The manager retries unexpected process failures at 2, 4 and 8 seconds. It resets the retry count after two minutes of healthy operation. Check **Logs** if it reaches the restart limit. Close the legacy launcher if it owns a needed port. To roll back day-to-day use, select **Exit** in the manager and reopen your existing Local AI shortcuts. Continue and the default VS Code profile remain available.

## Architecture

```mermaid
flowchart LR
  Manager[Windows Local AI Manager]
  Chat[llama.cpp reasoning CUDA 8080]
  FIM[llama.cpp Qwen2.5 CPU 8083]
  Rank[llama.cpp BGE CPU 8084]
  SSH[Local SSH forward 18081]
  A100[A100 llama.cpp remote loopback 18080]
  Editor[VS Code and llama.vscode]
  Pi[Pi terminal]
  Qwen[Qwen Code CLI and authenticated web shell]
  Desktop[cdesktop native Qwen ACP adapter]
  MCP[Windows and SolidWorks MCP stdio]
  GGUF[Existing local GGUF and projector files]
  Manager --> Chat & FIM & Rank & SSH
  SSH --> A100
  Editor --> FIM & Chat
  Pi --> Chat & SSH
  Pi -. optional .-> MCP
  Desktop -->|ACP over stdio| Qwen
  Qwen --> Chat & SSH
  Chat & FIM & Rank --> GGUF
```

The pinned llama.cpp router passed preset discovery, load, FIM and unload on a disposable port. The workbench keeps one supervisor-owned process per configured model because the existing clients use distinct fixed ports and several endpoints have different workloads. Both CPU helpers can stay resident alongside the CUDA model. The manager reserves each configured GPU group and checks free ports before launch.

- [Final inventory and cleanup manifest](INVENTORY.md)
- [Benchmarks and verification limits](BENCHMARKS.md)
- [Progress ledger](PROGRESS.md)
- [Final acceptance matrix](ACCEPTANCE.md)
- [Frozen 9B checkpoint and inference settings](INFERENCE-1.0.0.md)
- [Real Windows reboot validation](evidence/reboot-1.0.0.json)
- [Physical tray and endpoint validation](evidence/tray-1.0.0.json)
- [Qwen Code Node.js maintenance release](RELEASE-1.0.1.md)

Upstream documentation. [cdesktop](https://github.com/cdesktop-ai/cdesktop) · [Qwen Code ACP and daemon](https://github.com/QwenLM/qwen-code/blob/main/docs/users/qwen-serve.md) · [Pi](https://github.com/earendil-works/pi) · [llama.vscode](https://github.com/ggml-org/llama.vscode)
