# Local AI Workbench 1.0.1

November 30, 2026. This maintenance release addresses the Qwen Code shell parser memory advisory on Windows by pinning Node.js 26.12.1 for Workbench Qwen Code 0.29.1.

## Runtime selection

The Windows process tree for an actual cdesktop Qwen ACP turn showed `C:\Program Files\nodejs\node.exe` at v24.21.0. The installed Qwen npm shim resolved that executable through PATH. The same turn emitted the advisory in cdesktop's raw log. [Qwen Code upstream issue](https://github.com/QwenLM/qwen-code/issues/15165)

The new exact executable is `.runtime\node-v26.12.1-win-x64\node.exe` relative to the Workbench root. The Qwen terminal, web shell and Qwen-specific validation paths invoke it directly. The cdesktop launch environment adds a Qwen-only command shim that invokes this executable. The system installation, machine and user PATH, and Node resolution for project shell commands and other Workbench applications are preserved.

| Official Windows x64 artifact | SHA-256 |
|---|---|
| `node-v26.12.1-win-x64.zip` | `b3efd5c70cba3308ed46e7e699a9b8aac075bbc6b027fcb39c84c31acc25e2b4` |
| `win-x64/node.exe` | `1c63f1417e2e26d83ca9a9ec1d548524ab1305bc7209d90ebca56257ff0d84ed` |

[Official Node.js release and checksums](https://nodejs.org/en/blog/release/v26.12.1)

The release preserves the Qwen package, shell safety parser, permissions, sandbox settings and default Wasm tiering. It also preserves the cdesktop executable, model weights and inference profiles.

## Benchmarks and recovery result

On this Windows laptop, median peak RSS of the shipped shell parser fell from 1,744.48 MiB to 261.33 MiB across three fresh runs per runtime. Both runtimes completed both interval trials at 6/6. Both harder repository trials timed out at 150 seconds. The resulting test counts were 7/14 on Node 24 and 12/14 on Node 26. One Node 24 interval trial did not report AC for every sample. The fully AC interval pair had similar elapsed times. [Benchmark measurements](BENCHMARKS.md)

During the maintenance restart, Windows retained the exited cdesktop process's listening socket. The approved Windows restart cleared it, and cdesktop reopened on its usual port 43872 with the pre-update session intact. The verified cdesktop child process now uses the isolated Node binary, and its new raw log contains no memory advisory.

On the existing local 9B endpoint, cdesktop passed the six-test coding fixture, streamed message and tool events, resumed a prior turn in a new ACP process, waited for write approval, honored a denied write, and cancelled a streaming turn. A temporary user-scoped stdio MCP server answered an actual tool call. Qwen settings were restored byte for byte after the test. [Integration evidence](evidence/cdesktop-qwen-1.0.1.json) · [Acceptance matrix](ACCEPTANCE.md)

One denial containing optional feedback text stalled after the denial was accepted. The file stayed absent, and the test cancelled that turn. Deny without feedback completed normally and left the file absent.

## Recovery and rollback

Keep the existing `LocalAI-Workbench-1.0.0-Backup` together with the 1.0.1 recovery package. The latter adds the checksummed Node ZIP and a Git bundle with both annotated release tags. To recover offline, restore the base software and configuration, check out `v1.0.1`, then run `scripts\Install-QwenRuntime.ps1 -Archive <official-node-zip>`.

To roll back the launcher, finish active Qwen turns and stop the Workbench cdesktop backend. Use a clean checkout of `v1.0.0` at the existing Workbench path, then open the manager and cdesktop through their usual shortcuts. A release checkout leaves the ignored `.runtime` directory and cdesktop session database in place. The 1.0.0 Qwen launcher again uses the previous Node resolution. The standalone 1.0.0 recovery package can reconstruct the original installation.
