# Benchmarks and verification

November 30, 2026. Detailed results are in `evidence`. This is a short hardware and workflow acceptance run, with one matched sample per harness. Model context and weights were held constant on the laptop. Each harness provided its own system instructions, tool schema and sampling defaults. Codex used the Responses API. The observed peak figures are system-wide samples, including the running model, compiler, editor and other apps. They should not be interpreted as process-only measurements.

## Matched coding fixture

The harnesses started from separate copies of the existing six-test interval fixture with a single change that broke merging intervals that touch. Initial independent tests reproduced two expected failures. The verifier checked the agent exit, six tests, unchanged test SHA-256 and a single modified implementation path. Prompt counts are server prefill counters and exclude cache hits. Generated counts are server token counters. A failed initial `node --test` is expected on the seeded defect.

| Harness | Final fixture verdict | Wall time | Prefill / generated tokens | Peak system RAM / VRAM |
|---|---|---:|---:|---:|
| Pi 1.7.0 | 6/6 and clean exit | 37.82 s | 3,133 / 414 | 30,057 / 6,266 MiB |
| OpenCode 2.0.27 | 6/6 and clean exit | 78.22 s | 7,627 / 821 | 31,031 / 6,266 MiB |
| Qwen Code 0.29.1 | Timed out before an implementation change | 136.94 s | 12,023 / 17 | 31,390 / 6,262 MiB |
| DeepSeek Harness 0.2.2-rc.1 | Default provider selected DeepSeek and requested credentials | 31.12 s | 0 / 0 | 31,700 / 6,266 MiB |
| Codex CLI 0.172.0 | Model's Jinja rejected its system-message order. The server also reported unsupported `namespace` and `web_search` Responses tools. | 39.95 s | 0 / 0 | 31,318 / 6,266 MiB |

Pi also passed a second implementation variant. Its first observed edit passed 6/6 and the run completed in 78.14 s, with 3,101 prefill and 643 generated tokens. Qwen Code with a curated tool list got 6/6 on its first observed edit on that variant, but timed out before completing its turn at 137.14 s. Its final on-disk code was correct under the fixture. DeepSeek reached the local endpoint without credentials after the provider override was corrected. It timed out at 136.59 s with no implementation change, after 10,157 prefill and 902 generated tokens. Pi is the default laptop terminal choice. Qwen is the graphical integration and verified ACP option. OpenCode remains the existing compatible alternative. DeepSeek and Codex were installed for evaluation and have no default launcher.

Raw agent events remain in `.runtime/harness-*`. Per-tool error counts and context recovery are incomplete. Pi's first matched transcript records six completed tool calls, including the expected failing baseline test. No controlled compaction or forced tool failure matrix was completed in this run.

## Inference and offline functions

- Local inference passed chat, streamed SSE, JSON schema output, a structured function call, thinking on and off, and BGE ranking. The live reasoning server allocated 32,768 tokens and used about 6.1 GiB VRAM with all local models present. A 5,652-token synthetic lookup returned the correct value, with prompt processing measured at 88.9 tokens/s for that run.
- CPU FIM median was 394 ms and GPU median was 55 ms on the same short Python prefix/suffix, over three warm samples per backend. CPU kept GPU memory available and worked concurrently with the reasoning model. Direct JavaScript, C++, and multiline JavaScript FIM also produced the expected code.
- Historical `LocalAI\reports\BENCHMARKS.md` matched 30 versus 32 CPU expert layers, Q8 versus F16 KV, flash attention, and mapped versus non-mapped loading. Its 32-layer Q8 profile with CUDA pinned host allocations disabled reached 34–35 generated tokens/s and 184–282 prompt tokens/s and passed a 24,755-token retrieval probe. The workbench reused those tuning settings. Those throughput and long-context results are historical.
- A forced exit of the disposable CPU FIM process resulted in a new managed PID and the known working FIM result. The native window showed actual Ready and Busy states and verified all three local model identities after Start All.
- The existing A100 returned the requested response over an SSH forward. Qwen ACP verified streamed tool calls and updates, a write requiring approval, reopening the same session in a new process, and cancellation on the remote model. Qwen Code's authenticated web shell returned HTTP 200 for health and UI routes with a temporary local token.
- The built Windows cdesktop application exposed Qwen with both local and A100 choices. A native Qwen A100 workspace passed all six tests, recorded six tool calls, recalled the session marker on follow-up, and displayed the transcript and Changes panel in the browser. A resumed turn switched from bypass to supervised. It paused before writing until cdesktop received explicit approval for the disposable file. A separate active turn stopped on request. Some Qwen-specific ACP notifications, including a large bundled-skill catalog message, were not decoded. Standard tool, token and message events reached the transcript.
- Native MCP discovery connected in Pi and enumerated 18 Windows tools and 140 SolidWorks tools. SolidWorks initially timed out during COM startup and connected on retry. The native `list_open_documents` call returned successfully over stdio. Geometry, CAD writes and desktop-control actions were outside the test.
- The native llama.cpp router discovered the small CPU preset, explicitly loaded it, served the expected FIM result, and unloaded it. The installed manager uses the stable per-model ports documented in the manual.

## Acceptance limits

- VS Code showed automatic ghost text and accepted it with Tab in Python, JavaScript and C++. A multiline JavaScript suggestion inserted two lines. Python and JavaScript samples ran successfully after saving, and the C++ samples passed MSVC syntax checks. Local chat returned the expected word. The C++ inline edit generated and applied a working replacement from the diff preview, with indentation removed by the model. Debugger execution and cdesktop app-preview execution were outside the test.
- A real Windows reboot was not performed. The configuration is disk-backed and startup can be enabled explicitly. A restart of the manager and model services is a separate check from a complete Windows reboot.
- Windows retained the first cdesktop test listener after a forced backend replacement. The delivered cdesktop shortcut uses loopback port 43872, and inference port assignments stayed fixed.
- The manager is a native Windows window. System-tray controls are absent. Start All starts the checked-in local default set. The A100 starts on demand.

Protocol and editor references. [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) · [llama.vscode source and feature documentation](https://github.com/ggml-org/llama.vscode)
