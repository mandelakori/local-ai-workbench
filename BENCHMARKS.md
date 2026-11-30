# Benchmarks and verification

November 30, 2026. This report records the AC-powered comparison, its follow-ups, and earlier acceptance results. Detailed measurements are in `evidence`. The harnesses used the same laptop weights and context and supplied their own system instructions and tools. Peak memory figures are system-wide samples that include the models, editor and other apps.

## AC validation on November 30, 2026

Windows reported AC throughout the sampled runs. At the start the battery was charging at 41%. The Balanced base plan had a 100% AC processor maximum, Aggressive boost, and AC/DC energy-performance preferences of 20/90. The effective AC power mode was **Best Power Efficiency**. The RTX 5070 Laptop GPU reported a 75 W enforced limit, 46 °C idle, 6,154/8,151 MiB VRAM in use, and 3.64 W idle draw. System RAM was 31,866 MiB total and 4,945 MiB available. The final idle sample recorded 73% and charging, 47 °C GPU temperature, and 6,323 MiB RAM available. Windows did not expose a readable CPU package temperature through the queried ACPI and performance-counter interfaces.

### Matched harness rerun

One serial trial per harness used the same copied `coding-0` interval fixture, 32,768-token laptop profile, and 240-second timeout. The loopback relay applied temperature 0.6, top-p 0.95, seed 42, thinking disabled and an 8,192-token output limit to Chat Completions. It disabled prompt-cache reuse on the first request per harness. Harness system prompts and tool schemas differ. Codex used Responses and received its configured native request format.

| Harness | Tests | Wall time | Prefill / generation (tokens/s) | Median SSE TTFT | Input / output tokens | Peak RAM / VRAM (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| Pi | 6/6 | 108.81 s | 39.35 / 41.62 | 1.305 s | 20,266 / 844 | 31,701 / 6,266 |
| Qwen Code | 6/6 | 133.81 s | 208.88 / 41.12 | 4.478 s | 75,976 / 752 | 31,861 / 6,266 |
| OpenCode | 6/6 | 72.00 s | 192.90 / 42.50 | 3.447 s | 44,153 / 1,044 | 29,248 / 6,266 |
| DeepSeek Harness | 4/6, timed out | 241.52 s | 195.57 / 37.79 | 1.370 s | 393,048 / 1,678¹ | 31,455 / 6,276 |
| Codex CLI | 4/6, Responses rejected | 34.78 s | — | — | — | 30,015 / 6,276 |

¹ Token totals cover the 21 DeepSeek responses that returned usage, out of 22 requests. Input includes cached tokens. Throughput uses server counter deltas divided by corresponding prefill or generation times. TTFT is the median across streamed requests that produced a content or tool delta. The first request took 75.35 s for Pi, 56.70 s for Qwen, 3.70 s for OpenCode and 2.16 s for DeepSeek. Pi ran first and its first 1,676-token prefill achieved 22.4 tokens/s, so the initial Pi wall time includes an unusually slow first request. No battery-to-AC speedup is inferred. RAM and VRAM are sampled system totals. Qwen reached a 5 MiB available-RAM low. GPU temperature reached 71 °C and draw reached 55.41 W across the harness runs, with the limit holding at 75 W.

Pi, Qwen Code and OpenCode passed on their first observed implementation edit, preserved the test hash and changed only `src/ranges.mjs`. Pi and Qwen each flagged the expected failing baseline test as a tool error. OpenCode marked all nine tool calls complete and surfaced the expected failure in shell output. DeepSeek returned 23 tool results, including 16 PowerShell calls. Ten reported a nonzero exit, and six explicitly reported that `test/ranges.test.mjs` could not be found. DeepSeek made no edit. Codex received 30 HTTP 500 responses with the Jinja message `System message must be at the beginning.` Its server counters recorded 4,641 prefill tokens and three generated tokens but returned no usable stream or token usage. See [`evidence/ac-host.json`](evidence/ac-host.json) and [`evidence/harness-ac.json`](evidence/harness-ac.json).

After the model warmed up, Pi passed the same fixture again in 32.94 s with 172.91 prefill and 42.25 generation tokens/s, 2.117 s median streamed TTFT, 13,729 input and 530 output tokens, and 30,131/6,276 MiB peak system RAM/VRAM. This was a separate rerun at the original AC setting. [Warm Pi rerun](evidence/harness-ac-follow-up.json)

### CPU autocomplete and expert offloading

Each identical reasoning probe processed 1,361 uncached input tokens and generated 96 output tokens. Autocomplete requests repeated every 100 ms after each response while that probe was active. The two-thread condition used installed port 8083. A disposable server used the same model and profile with one thread for generation and prefill. Four idle control runs and two runs per FIM condition bracketed the comparison.

| CPU autocomplete | Median reasoning generation | Median reasoning TTFT | Overlapping correct FIM | Median FIM latency by trial |
|---|---:|---:|---:|---:|
| Idle | 40.14 tokens/s | 5.83 s | — | — |
| Two threads | 36.28 tokens/s | 5.82 s | 31/31 | 426–440 ms |
| One thread | 37.72 tokens/s | 5.60 s | 16/16 | 922–963 ms |

Two-thread FIM reduced reasoning generation throughput by about 10% under sustained overlap. One thread reduced it by about 6% and roughly doubled completion latency. The prefill timings did not show a slowdown in this sample. The installed two-thread setting stays in place for faster interactive completions. The one-thread comparison server was stopped. [Contention measurements](evidence/ac-contention.json)

### Windows AC power-mode comparison

The same warmed reasoning probe ran twice at each setting in Best Power Efficiency, Best Performance, Best Performance, Best Power Efficiency order. Windows confirmed each effective mode. Best Performance changed median prefill from 242.29 to 252.84 tokens/s, median generation from 39.06 to 40.87 tokens/s, and median TTFT from 5.62 to 5.40 s. These are roughly 4–5% changes across two runs per mode. The enforced GPU limit stayed at 75 W and GPU temperature reached 66 °C. The original **Best Power Efficiency** setting was restored and verified. [Power comparison](evidence/ac-power-mode.json)

### Additional local workflow checks

- cdesktop’s native Qwen Code executor used `local-qwen` on port 8080. It passed 6/6, preserved the test hash, emitted five structured tool calls, recalled the marker in the same session, waited for approval before writing the proof file, and stopped an active turn on request. [Local cdesktop evidence](evidence/cdesktop-local-ac.json)
- Pi recovered from an intentionally missing file by reading the local fallback. Manual compaction recorded 4,213 tokens before and an estimated 4,086 after. A fresh Pi process reopened the same session and recalled the exact fallback code. This covers one controlled read failure and manual compaction in Pi. [Pi recovery evidence](evidence/pi-recovery-ac.json)
- VS Code’s installed Python Debugger stopped on entry at `debugger_ac.py:1`. Continuing with F5 produced `WORKBENCH_DEBUGGER_42` in the Debug Console. [Debugger evidence](evidence/editor-debugger-ac.json)
- The installed cdesktop backend registered a disposable Git workspace and started its Node development server. The isolated preview proxy returned HTTP 200, and the embedded Preview panel rendered `WORKBENCH_PREVIEW_6149`. The development process was stopped afterward. [App preview evidence](evidence/preview-ac.json)
- The three local model endpoints returned their model IDs with no Authorization header. Pi, Qwen Code and OpenCode completed the fixture with isolated inference-provider settings and a loopback placeholder. The tested local workflows require no paid AI credential. The optional A100 and SolidWorks integrations use the existing SSH access and application license respectively. [Credential checks](evidence/credentials-ac.json)
- The first installed tray test surfaced a manager crash. The corrected manager applies hide and reopen actions in Tk’s event loop. Its notification icon registered, closing the window kept all four child processes running, and launching the repaired Start menu shortcut reopened the same PID. All model IDs and cdesktop responded after relaunch. Profiles and the cdesktop binary kept their SHA-256 hashes. [Tray evidence](evidence/tray-ac.json) · [Manager relaunch evidence](evidence/manager-relaunch-ac.json)

## Earlier matched coding fixture

The harnesses started from separate copies of the existing six-test interval fixture with a single change that broke merging intervals that touch. Initial independent tests reproduced two expected failures. The verifier checked the agent exit, six tests, unchanged test SHA-256 and a single modified implementation path. Prompt counts are server prefill counters and exclude cache hits. Generated counts are server token counters. A failed initial `node --test` is expected on the seeded defect.

| Harness | Final fixture verdict | Wall time | Prefill / generated tokens | Peak system RAM / VRAM |
|---|---|---:|---:|---:|
| Pi 1.7.0 | 6/6 and clean exit | 37.82 s | 3,133 / 414 | 30,057 / 6,266 MiB |
| OpenCode 2.0.27 | 6/6 and clean exit | 78.22 s | 7,627 / 821 | 31,031 / 6,266 MiB |
| Qwen Code 0.29.1 | Timed out before an implementation change | 136.94 s | 12,023 / 17 | 31,390 / 6,262 MiB |
| DeepSeek Harness 0.2.2-rc.1 | Default provider selected DeepSeek and requested credentials | 31.12 s | 0 / 0 | 31,700 / 6,266 MiB |
| Codex CLI 0.172.0 | Model's Jinja rejected its system-message order. The server also reported unsupported `namespace` and `web_search` Responses tools. | 39.95 s | 0 / 0 | 31,318 / 6,266 MiB |

Pi also passed a second implementation variant. Its first observed edit passed 6/6 and the run completed in 78.14 s, with 3,101 prefill and 643 generated tokens. Qwen Code with a curated tool list got 6/6 on its first observed edit on that variant, but timed out before completing its turn at 137.14 s. Its final on-disk code was correct under the fixture. DeepSeek reached the local endpoint without credentials after the provider override was corrected. It timed out at 136.59 s with no implementation change, after 10,157 prefill and 902 generated tokens. Pi is the default laptop terminal choice. Qwen is the graphical integration and verified ACP option. OpenCode remains the existing compatible alternative. DeepSeek and Codex were installed for evaluation and have no default launcher.

Raw agent events remain in `.runtime/harness-*`. Pi's earlier matched transcript records six completed tool calls, including the expected failing baseline test. A full per-harness context and recovery comparison remains incomplete.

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

- VS Code showed automatic ghost text and accepted it with Tab in Python, JavaScript and C++. A multiline JavaScript suggestion inserted two lines. Python and JavaScript samples ran successfully after saving, and the C++ samples passed MSVC syntax checks. Local chat returned the expected word. The C++ inline edit generated and applied a working replacement from the diff preview, with indentation removed by the model.
- A complete Windows reboot remains untested. The configuration is disk-backed and startup can be enabled explicitly.
- Windows retained the first cdesktop test listener after a forced backend replacement. The delivered cdesktop shortcut uses loopback port 43872, and inference port assignments stayed fixed.
- Start All starts the checked-in local default set. The A100 starts on demand.

Protocol and editor references. [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) · [llama.vscode source and feature documentation](https://github.com/ggml-org/llama.vscode)
