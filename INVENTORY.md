# Windows local AI inventory

Observed on November 30, 2026. Paths below are relative to `C:\Users\mande` unless otherwise stated. The inventory covers the discovered AI installations and their recorded dependencies. File discovery was scoped to AI, model cache, projects, downloads, tools and installed-app locations. It does not establish that every byte on the system belongs to a unique model.

The December 2 standalone software resides in `AppData\Local\LocalAIWorkbench`. Shared model weights and the native Continue profile still reside under `LocalAI`. That audit verified the exact hashes and publishers for the Workbench's 9B, 35B, projector and CPU helpers, plus the locally detected Ollama aliases. [Verified model provenance](MODEL-COMPARISON.md#installed-artifacts) · [Standalone installation](STANDALONE.md)

## Models and runtimes

| Disposition | Location | Identification and use |
|---|---|---|
| Retain | `LocalAI\models\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf` | 21,166,758,016 bytes. HauhauCS Aggressive text checkpoint, Q4_K_M. Historical recorded publisher revision `f12a584fecbeb5f20001130d8ecd66c9327ae685` and file SHA-256 `bbef58c37ce88820be9d98b6437f1cf4bac890c947bd55fc7b68e22098574231`. The workbench checks current file size and server identity. |
| Retain | `LocalAI\models\mmproj-Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-f16.gguf` | 899,283,072 bytes. Matching F16 image projector, configured with CPU projector offload. |
| Retain | `LocalAI\models\coding-helpers\Qwen2.5-Coder-1.5B.Q4_K_M.gguf` | 986,048,960 bytes. Q4_K_M autocomplete model with working native FIM. |
| Retain | `LocalAI\models\coding-helpers\bge-reranker-v2-m3-Q8_0.gguf` | 635,676,416 bytes. Q8_0 reranker, current native ranking verified. |
| Added | Workbench `.runtime\models\Qwen3.5-9B-Q4_K_M.gguf` | 5,627,044,256 bytes. LM Studio Community quantization at `d9006465af6fc714af653e381fbfa55ead5af84b`, SHA-256 `cd76ec205963b3b33350093e6904d9de16c4e666fd104e1f632d25c7f15f2a13`. The low-memory profile uses this text-only model. [Pinned model file](https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF/blob/d9006465af6fc714af653e381fbfa55ead5af84b/Qwen3.5-9B-Q4_K_M.gguf) |
| Retain | `.ollama\models\manifests\registry.ollama.ai\library\qwen3.5\9b` | Separate Ollama checkpoint used in AI-Workspace experiments. Ollama was listening on `127.0.0.1:11434`. |
| Retain | `LocalAI\runtime\llama-server.exe`, `llama-bench.exe`, companion DLLs | llama.cpp `b11554`, `966baae76`, CUDA 13.4 runtime. Preserve `ggml-cuda.dll`, `cudart64_13.dll`, `cublas64_13.dll`, `cublasLt64_13.dll`, and the existing executable dependencies together. |
| Retain | `AppData\Local\Programs\Ollama\lib\ollama\llama-server.exe` | Part of the Ollama install. Its compatibility with the standalone workbench was not evaluated. |
| Retain | Windows Search package `LocalState\SearchExt\t.gguf` | Windows-managed weight. Outside the workbench. |
| Retain | `aisak` on Lambda, remote `127.0.0.1:18080` | A100-SXM4-40GB, 40,960 MiB, 30,183 MiB in use at inventory. Live model ID `/models/Qwen3.6-35B-A3B-Abliterated-Heretic-Q6_K/Qwen3.6-35B-A3B-Abliterated-Heretic-Q6_K.gguf`, Q6_K, 131,072 runtime context. Distinct quantization and fine-tune from the laptop model. |
| Retain | `aisak` remote `127.0.0.1:8010` | Endpoint returned HTTP 401 to an unauthenticated candidate check. No service configuration change. |

No standalone embedding GGUF was identified in the inventoried local model directories. The Ollama 9B model layer is 5,629,109,120 bytes with digest `02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d`. The Workbench separately pins the LM Studio Community build. Existing weights were retained.

## Code, harnesses and integrations

| Disposition | Location | Function or finding |
|---|---|---|
| Consolidate launch | `LocalAI` | Existing inference, OpenCode, browser UI, voice, Arduino, SolidWorks, benchmark and editor profiles. The workbench reuses server binaries, model weights, aliases, and ports 8080, 8083 and 8084. Legacy launchers stay available. |
| Retain | `AISAK-Engineering` | Deterministic CAD generation and verification, engineering UI at 4099, copied OpenCode, media and optional A100 integration. It consumes the stable 8080 inference endpoint. |
| Retain | `coding\Final RSTP\AI-Workspace` | Windows engineering controller with evaluation and protected verification. Read-only status was clean on `phase61/autonomous-completion`. Benchmarks and historical findings in `docs\BENCHMARKS.md` and `docs\STATUS.md`. |
| Retain | `Downloads\REA-Next-v0.1` | Existing reconstruction and benchmarking project. Read-only status was clean on `main`. No protected data was opened for the workbench. |
| Retain | `LocalAI\benchmark-project`, `LocalAI\evaluation` | Original benchmark contracts, controlled coding fixtures and historical runs. The new trials use disposable copies of existing fixtures. |
| Retain | `LocalAI\SolidworksMCP-python`, `LocalAI\scripts\solidworks-stdio.py`, `.solidworks_mcp` | Existing SolidWorks 2026 native COM and stdio tooling, local virtual environment and logs. |
| Retain | `Downloads\windows-mcp-server-1.3.28-win-x64\Sbroenne.WindowsMcp.exe` | Existing Windows native MCP binary. The workbench exposes it only from the optional Pi integration profile. |
| Retain | `AppData\Roaming\Code\User\mcp.json` | Existing LTspice stdio bridge registration. Default VS Code user data remains in place. |
| Retain | `AppData\Roaming\npm`, `.config\opencode`, `.dsh` | Existing OpenCode 2.0.27 and DeepSeek Harness 0.2.2-rc.1, configurations and sessions. Workbench trials isolate harness state. |
| Archive candidates | `Downloads\engineering-agent-ui-v2`, `engineering-agent-ui-v4`, `engineering-agent-ui-v4-fixed`, `engineering-agent-ui-v5`, and the gateway and supervisor staging folders | Older parallel UI and launch snapshots. Their contents remain in place. Version ownership and open dependencies should be checked before moving them. |
| Archive candidates | `LocalAI\logs\*-backup-*`, dated OpenCode backups | Retain as rollback evidence. Move only after confirming references from the legacy shortcuts. |
| Remove candidates | None approved | No deletion performed. There is insufficient evidence to delete any user project, backup, or model. |

## Host and startup

- Ryzen AI 7 350, RTX 5070 Laptop GPU with 8,151 MiB usable VRAM, NVIDIA driver 616.56, 31.1 GiB visible system RAM. Existing native Python 3.14.7 and Python 3.12.14, uv 0.12.9, Node 24.21.0, npm 11.19.0, Git 2.55.0.windows.5, Visual Studio Community 18 with MSVC and CMake, and Windows OpenSSH. `nvidia-smi` reports CUDA driver API 13.4. A standalone `nvcc` toolkit was not found on PATH.
- Existing VS Code had Continue 1.2.23 and the Local AI Workspace and Continue startup helpers, plus the Python, C++, Java, debug and other language extensions. The workbench editor uses a distinct user data directory with llama.vscode 0.0.79 as its single inline AI provider. The main profile stays available.
- Legacy AI startup entries include Ollama and existing shortcuts in `Start Menu\Programs\Local AI`. LocalAI entry points include `Start-LocalAI.ps1`, `Start-CodeHelpers.ps1`, `Start-HybridTunnel.ps1`, `Start-CodingAgent.ps1`, and the voice scripts. The older tunnel script refers to local port 8001 and remote port 8000. The live A100 inspected in this task uses remote 18080.
- Relevant runtime assignments read from launcher code include `GGML_CUDA_NO_PINNED=1`, `LLAMA_ARG_CHAT_TEMPLATE_KWARGS`, `SSH_AUTH_SOCK`, and provider-specific environment variables. Values from credential stores were not read into the deliverable.
- Workbench files are under this directory. `.runtime` holds installed dependencies, editor data, profiles, logs, cached packages, and disposable test sessions. Source and evidence are indexed by Git. Compilation caches remain in the task `work` folder and the short `Documents\Codex\laicargo` and `laitarget` paths.
- New Start menu shortcuts are in `Start Menu\Programs\Local AI Workbench`. Login startup is optional and defaults to off.
- The installed cdesktop executable is `.runtime\cdesktop\server.exe`, 268,447,232 bytes, SHA-256 `3b6007f7adca2302245176dae59b4009c9781c94a1e4996d660b1da9ac11a464`. The source patch is `patches\cdesktop-qwen.patch`.
- Workbench Qwen Code 0.29.1 uses the isolated Windows x64 executable `.runtime\node-v26.12.1-win-x64\node.exe` as of Workbench 1.0.1. The installer checks both the official ZIP and binary SHA-256. This runtime is specific to the Workbench Qwen terminal, its web shell, and the cdesktop Qwen executor. [Runtime pins and rollback](RELEASE-1.0.1.md)
- Profile definitions live in `profiles.json` or a user-local `profiles.local.json`. The most recent profile selection lives in `.runtime\manager-preferences.json`. Configuration snapshots include that selection, the generated harness and editor settings, the opt-in MCP settings, and cdesktop configuration. The cdesktop workspace/session database and logs live separately under `.runtime\cdesktop-data`.
- SolidWorks 2026 Design Standard SP3.2 was available with the existing license. The native bridge uses `LocalAI\SolidworksMCP-python\.venv\Scripts\python.exe`, the checked-out project and its `uv.lock`. Generated acceptance parts and STEP files are in Workbench `.runtime\solidworks-acceptance-*`.
- The recovery package contains a 33,441,863,680-byte archive of software and five model weights, a nine-file configuration snapshot, and the Workbench source bundle. Archive verification covered 92,763 files. An isolated restore ran the archived llama.cpp and Node binaries and checked the cdesktop executable hash. [Recovery package verification](evidence/release-backup-preflight.json)

Native lifecycle reference. [llama.cpp server and router](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
