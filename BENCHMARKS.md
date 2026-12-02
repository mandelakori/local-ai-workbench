# Benchmarks and verification

November 30, 2026. This report records the AC-powered comparison, its follow-ups, and earlier acceptance results. Detailed measurements are in `evidence`. The harnesses used the same laptop weights and context and supplied their own system instructions and tools. System-wide coding memory samples include the models, editor and other apps.

On December 2, three 9B checkpoints were compared on AC using the same 32,768-token context, Q8 KV cache and full RTX 5070 offload. All reached 2/4 strict checks and fit within 5,773 MiB of peak total VRAM. The full results include timing, model pins, resource use and verbatim answers. [9B comparison](MODEL-COMPARISON.md#comparable-9b-alternatives) · [Raw evidence](evidence/standalone-9b-comparison.json)

## 1.0.1 Qwen Code runtime comparison

Qwen Code 0.29.1 used the same Windows package, local 9B model, endpoint, tool budget and grading on both runtimes. Each coding trial used a fresh Qwen process and a warmed inference endpoint. The parser ran separately in three fresh processes per runtime, with strict AST initialization and default Wasm tiering.

| Node.js | Median parser peak RSS | Median 30,000 hot classifications | Startup advisory |
|---|---:|---:|---|
| 24.21.0 | 1,744.48 MiB | 259.22 ms | Present |
| 26.12.1 | 261.33 MiB | 232.76 ms | Absent |

All 11 targeted safety classifications agreed. Each process also passed 100 short and 30,000 repeated strict read-only classifications. No shell test input was executed.

| Fixture | Node.js | Wall time | Tests | Min available RAM | Peak system commit | Prompt / generation tokens | Tool errors |
|---|---|---:|---:|---:|---:|---:|---:|
| Interval | 24.21.0 | 61.83 s | 6/6 | 3,173 MiB | 44,281 MiB | 23,620 / 1,778 | 1 |
| Interval | 26.12.1 | 43.66 s | 6/6 | 3,804 MiB | 43,324 MiB | 22,987 / 1,117 | 1 |
| Repository | 26.12.1 | 150.47 s, timeout | 12/14 | 4,326 MiB | 43,169 MiB | 21,550 / 5,630 | 4 |
| Repository | 24.21.0 | 150.44 s, timeout | 7/14 | 3,215 MiB | 44,517 MiB | 23,393 / 5,428 | 4 |
| Interval | 26.12.1 | 39.23 s | 6/6 | 5,267 MiB | 42,332 MiB | 22,991 / 1,127 | 1 |
| Interval | 24.21.0 | 37.09 s | 6/6 | 5,300 MiB | 42,286 MiB | 22,926 / 1,007 | 1 |

All six trials peaked at 5,728 MiB of GPU VRAM and kept the test and contract files intact. Each interval trial recorded the intentionally failing baseline test as one tool error. Windows did not consistently report AC online during the first Node 24 interval trial. The later fully AC pair took 37.09 s on Node 24 and 39.23 s on Node 26. These runs establish comparable interval-fixture correctness and a large parser-memory reduction. End-to-end latency varied by trial. [Raw timing, token, memory and tool records](evidence/qwen-node-1.0.1.json)

## Final hardening and multitasking

Native Windows counters showed 55,296 MiB of page-file allocation, 13,832 MiB in use at the initial audit, 67,158 MiB of system commit against an 87,162 MiB limit, and 56,006 pages/s read in the spot sample. The installed 35B process privately committed 23,486 MiB while its resident working set was only 4,262 MiB. Private commit, physical availability and disk page-ins describe different costs. Profile trials sampled commit and RAM while VS Code, the cdesktop backend, SolidWorks and Chrome were open. Windows and firmware controlled the GPU budget during this pass. Page-read rates are spot samples from Windows, and process page-fault counts include both hard and soft faults.

| Profile | Context / CPU expert layers | Min available RAM (MiB) | Peak model private commit (MiB) | Warm TTFT / generation | 10,223-token retrieval |
|---|---|---:|---:|---:|---:|
| Installed 35B, nonmapped, vision | 32,768 / 32 | 120 | 23,958 | 7.06 s / 37.90 t/s | 60.61 s, correct |
| 35B, mapped, vision | 32,768 / 32 | 87 | 8,942 | 9.26 s / 27.17 t/s | 55.78 s, correct |
| 35B, nonmapped, text | 16,384 / 30 | 2,039 | 22,621 | 5.83 s / 33.62 t/s | 44.80 s, correct |
| 35B, mapped, text | 16,384 / 30 | 56 | 8,555 | 7.12 s / 37.69 t/s | 55.17 s, correct |
| 35B, mapped, text | 24,576 / 29 | 144 | 9,066 | 6.99 s / 37.88 t/s | 52.48 s, correct |
| 9B low-memory, mapped, text | 32,768 / 0 | 9,434 | 6,840 | 0.78 s / 39.33 t/s | 6.23 s, correct |

The 35B still fell below 4 GiB in each configuration. Memory mapping lowered its private commit while the active mapped working set continued to press physical RAM. The 9B profile reached 6,729 MiB peak VRAM and booted to Ready in 5.60 s. The short throughput and retrieval checks establish capacity for these fixtures. The coding comparison measures a separate quality tradeoff. [Installed](evidence/memory-installed.json) · [35B alternatives](evidence/memory-candidates.json) · [9B low-memory](evidence/memory-low-model.json)

With a six-second test idle timeout and manager-style health polling, the pinned 9B server slept, reduced model private commit from 6,800 to 984 MiB, and reduced total GPU memory use from 6,843 to 1,251 MiB. Available physical RAM rose from 6,749 to 11,756 MiB. The first request after sleep returned the correct response with 4.962 s TTFT. The installed low-memory timeout is 600 seconds. [Unloading and wake results](evidence/memory-idle.json) · [llama.cpp native sleep mechanism](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md#sleeping-on-idle)

### Repeated Pi, Qwen Code and OpenCode trials

The serial 9B run paired one cold model-process launch and one warm trial for each harness and fixture. Both used new agent state and a cleared first-request prompt cache. Windows file-system cache was left in place. Startup-to-Ready is recorded separately from the trial wall times. The interval fixture is the existing six-test task. The 14-test repository fixture adds interval subtraction, input validation, an NDJSON CLI and atomic error handling across two source modules. An independent reference implementation passed all 14 tests. The timeout was 145 seconds before process cleanup.

| Harness | Task | State | Tests | Wall (s) | Input / output tokens | Peak RAM / VRAM (MiB) | Min free RAM (MiB) | Reported tool errors |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Pi | Interval | Cold | 6/6 | 17.45 | 13,561 / 534 | 22,992 / 6,857 | 8,874 | 1 |
| Pi | Interval | Warm | 6/6 | 15.08 | 13,574 / 510 | 22,925 / 6,845 | 8,940 | 1 |
| Qwen Code | Interval | Cold | 6/6 | 43.77 | 77,349 / 1,050 | 24,042 / 6,845 | 7,824 | 1 |
| Qwen Code | Interval | Warm | 6/6 | 40.63 | 77,012 / 956 | 22,587 / 6,845 | 9,279 | 1 |
| OpenCode | Interval | Cold | 6/6 | 24.57 | 40,319 / 655 | 22,800 / 6,845 | 9,066 | 0 |
| OpenCode | Interval | Warm | 6/6 | 24.53 | 40,113 / 570 | 24,458 / 6,845 | 7,408 | 0 |
| OpenCode | Repository | Cold | 11/14 | 146.39 | 176,081 / 4,732 | 24,883 / 6,845 | 6,983 | 1 |
| OpenCode | Repository | Warm | 12/14 | 145.67 | 154,123 / 5,338 | 25,998 / 6,845 | 5,867 | 0 |
| Qwen Code | Repository | Cold | 6/14 | 145.74 | 196,263 / 4,246 | 27,519 / 6,843 | 4,347 | 4 |
| Qwen Code | Repository | Warm | 8/14 | 145.51 | 207,605 / 3,498 | 27,842 / 6,845 | 4,023 | 4 |
| Pi | Repository | Cold | 12/14 | 146.18 | 158,757 / 4,871 | 26,839 / 6,845 | 5,027 | 6 |
| Pi | Repository | Warm | 10/14 | 146.43 | 103,190 / 5,099 | 26,728 / 6,845 | 5,138 | 3 |

All six interval trials passed and all six repository trials timed out. The cold/warm wall-time medians across the two tasks, including timeouts, were 81.81/80.76 s for Pi, 94.76/93.07 s for Qwen Code and 85.48/85.10 s for OpenCode. Input tokens include cache hits. Counts reflect the responses that returned usage. Tool errors use the harness-specific flags and can include the deliberate failing baseline test. The 9B is suitable for the measured lighter workflow. The harder fixture remains unsolved within this budget, and one Qwen run crossed below 4 GiB available. [Per-request measurements and correctness](evidence/harness-matrix.json)

The installed cdesktop build passed the interval fixture on the 9B profile through local port 8080. It emitted six structured tool calls, recalled the session marker, waited for supervised approval before writing the proof file, and stopped an active turn. The server recorded 21,239 uncached prompt tokens for the fixture and first follow-up. [cdesktop 9B evidence](evidence/cdesktop-low-memory.json)

### SolidWorks native MCP

A disposable 30 × 30 × 15 mm coupon went from 13,500.000 mm³ to 15,300.000 mm³ after the dimension change, and undo restored the original volume. The independent fillet trial removed 0.804757 mm³ along one measured straight edge, matching the analytic value. A blind Ø5.5 mm cut and a whole-face chamfer left 13,340.326 mm³. Closing and reopening preserved this volume, and the 31,982-byte STEP output contained the ISO 10303 exchange envelope. Earlier coordinate and whole-face fillet attempts selected geometry outside their expected volume ranges. The passing single-edge test uses the measured extrusion axis and verifies the actual feature tree. Existing designs were outside the write scope. [Deterministic MCP measurements](evidence/solidworks-hardening.json)

In the separate model trial, the 9B endpoint selected `get_dimension`, `set_dimension`, then `get_dimension` on the saved coupon. A guarded adapter allowed only the specified disposable dimension edit. Independent readback confirmed 16 mm and increased volume, then undo restored the previous volume. The trial made no saved changes. This is one model-directed operation sequence. [Model tool-choice evidence](evidence/solidworks-model-hardening.json)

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
- Windows restarted on November 30, 2026 at 16:59:26 EST. The ten scripted recovery checks and a Python ghost-text insertion with Tab passed after sign-in. This was a recovery check. The earlier controlled throughput results still apply to their recorded trial conditions. [Reboot record](evidence/reboot-1.0.0.json)
- Windows retained the first cdesktop test listener after a forced backend replacement. The delivered cdesktop shortcut uses loopback port 43872, and inference port assignments stayed fixed.
- Start All starts the checked-in local default set. The A100 starts on demand.

Protocol and editor references. [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) · [llama.vscode source and feature documentation](https://github.com/ggml-org/llama.vscode)
