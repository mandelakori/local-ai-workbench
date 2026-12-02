# Progress ledger

| Milestone | Evidence |
|---|---|
| Read-only audit | Inventoried local models, binaries, launchers, repositories, existing profiles, integration registrations, startup and remote listeners. Identified the live A100 endpoint and the existing CPU FIM model. |
| Windows model supervision | Committed the manager and platform profiles. Opened the native window and used Start All. All three selected local endpoints verified model identity. Forced termination of a disposable autocomplete process recovered with a new PID and working FIM. |
| Direct inference | Verified chat, streaming SSE, structured output, native function call, thinking toggles, CPU/GPU FIM, concurrent CPU FIM, ranking, and authenticated SSH forwarding. |
| Harness baseline | Installed pinned packages. Ran Qwen, Pi, OpenCode, DeepSeek, and Codex on copies of the same existing deterministic fixture. Pi and OpenCode passed independent grading. The others have recorded failure evidence or follow-up trials. |
| Qwen ACP | Direct ACP on the A100 verified streamed tool updates, prompted write permission, native resumption across process restarts, and cancellation. |
| cdesktop | Built the pinned backend and web frontend. Verified the Qwen picker, both model choices, six-test repository fix, structured tool transcript, same-session follow-up, supervised approval, cancellation, and the Changes panel. Reapplied approval mode after native resume and retested the transition from bypass to supervised. |
| VS Code | Installed and registered the isolated profile. Verified ghost text and Tab insertion in Python, JavaScript and C++, and a two-line JavaScript completion. Verified chat and a C++ inline edit from the diff preview. Added Pi and Qwen tasks. |
| Existing app integration | Identified the existing Windows, SolidWorks COM and LTspice MCP entry points. Pi discovered the Windows and SolidWorks tools after SolidWorks initialized. The native `list_open_documents` call succeeded. |
| Delivery | Added pinned installer, build and verification scripts, per-user Start menu launchers, configuration backup and recovery, and operating notes. |
| AC host validation | Verified AC and charging, the Balanced plan and effective Best Power Efficiency setting, 75 W enforced GPU limit, thermals and RAM. A two-by-two power-mode test measured short-probe gains of roughly 4–5% in Best Performance and restored the original mode. CPU package temperature was unavailable through Windows. |
| AC harness rerun | Pi, Qwen Code and OpenCode passed 6/6. DeepSeek used local inference but timed out after repeated shell working-directory errors. Codex CLI reached the local Responses endpoint and hit model-template errors. Logged wall time, TTFT, token speeds and counts, memory peaks and correctness. Warm Pi rerun passed 6/6 in 32.94 s. |
| CPU overlap | Two-thread FIM returned 31/31 correct. Median reasoning generation was 36.28 tokens/s with FIM and 40.14 idle. One thread reduced contention and approximately doubled FIM latency. Kept the two-thread default. |
| Local workflow verification | Native cdesktop Qwen on port 8080 passed coding, same-session recall, approval and cancellation. The cdesktop preview proxy served a disposable development app. VS Code stopped on entry and completed the debugger fixture. Pi recovered from a tool failure and recalled the marker after compaction and reopening. |
| Credential independence | All three loopback models answered without an Authorization header. Pi, Qwen Code and OpenCode passed with disposable local provider settings and a placeholder key. The normal local route uses no paid AI credential. |
| Tray and relaunch | Registered the native tray icon, corrected a hide/reopen crash, and verified that the repaired Start menu shortcut reopened the same supervised manager. Backed up and migrated six Start menu shortcuts and two Workbench editor tasks to built-in Windows PowerShell. The four services were Ready, and model profiles and the installed cdesktop binary kept their hashes. Windows itself was left running. |

Machine-readable evidence lives in `evidence`. Raw agent transcripts, model logs and temporary projects are retained locally under `.runtime`.

## Final hardening

| Milestone | Result |
|---|---|
| Memory diagnosis | Windows paging and commit samples plus five 35B configurations showed that reducing context or mapping the same weights fell short of the 4 GiB active-use goal. |
| Low-memory profile | Pinned a distinct 9B GGUF, preserving the 35B profile and aliases. The 9B left at least 9,434 MiB available in the direct multitasking probes. |
| Idle unload | Verified native sleep and automatic wake while using passive status checks. Private commit dropped by 5,816 MiB in the idle test. |
| Native CAD | Exercised part, sketch, dimensions, extrusion, cut, chamfer, fillet, feature tree, error recovery, undo, save, reopen and STEP export on disposable documents. Recorded volume mismatches from rejected fillet picks. |
| Model-directed CAD | The 9B model chose read, change and read-back for an allowlisted dimension edit. Independent grading passed and the test restored the original volume without saving the edit. |
| Tray hardening | Added memory status, native per-model controls and profile selection. Exercised all 18 native command mappings and two live helper lifecycles. Installed Start All and same-PID reopening passed, with the original helper listeners preserved. |
| Repeated harnesses | Ran 12 cold/warm trials on two fixtures. All six interval runs passed. None of the harder runs completed within the time limit, and one crossed below 4 GiB available. |
| Install and restore | Verified a clean public-registry install, cached offline install, pinned VSIX, isolated restoration and rejection of a corrupt snapshot. |
| Reboot | After protecting open work and receiving approval, restarted Windows at 16:59:26 EST on November 30, 2026. All ten recovery checks passed. A separate visual VS Code test accepted ghost text with Tab and ran the completed Python fixture. [Reboot evidence](evidence/reboot-1.0.0.json) · [Editor evidence](evidence/reboot-editor-1.0.0.json) |
| Physical Windows tray | The operator confirmed the status display and used Open, Stop All, Start All, autocomplete Stop, Start and Restart, and Exit. The same PID survived closing and reopening the window. Explicit Exit left no manager or local listeners. Two shortcut launches reopened one manager, which restored healthy listeners on 8080, 8083 and 8084. cdesktop returned HTTP 200. [Tray and endpoint evidence](evidence/tray-1.0.0.json) |
| Final recovery configuration | VS Code migrated its existing disabled extension-update preference from `false` to `"off"` on first launch. The final snapshot captures that value. All nine files matched after isolated restoration, and the 33,441,863,680-byte software and model archive matched its SHA-256 again. |
| Release freeze | Tagged `v1.0.0` and verified a fresh clone of the recovery bundle. The installation keeps the existing low-memory profile and binaries. The harder harness fixture and remaining physical per-model coverage are recorded in the acceptance matrix. |

[Requirement-level acceptance](ACCEPTANCE.md)

## 1.0.1 Node.js maintenance

- Traced cdesktop Qwen ACP before and after the change. The live process moved from system Node 24.21.0 to the checked Windows x64 Node 26.12.1 binary under Workbench. The previously reproduced startup advisory disappeared.
- Repeated strict shell safety and memory checks, four interval coding trials, and two timed repository trials. All interval grades passed. Both repository trials timed out. [Benchmarks](BENCHMARKS.md)
- Recovered cdesktop on port 43872 after an approved Windows restart. Verified the old session, live streaming, coding, session resumption, approved and denied writes, cancellation, and loopback MCP on disposable fixtures. [Integration evidence](evidence/cdesktop-qwen-1.0.1.json)
- Tagged the maintenance source, verified an isolated checkout and offline runtime install, and retained the complete 1.0.0 rollback backup. [Release notes](RELEASE-1.0.1.md)

## Standalone Windows and Continue, December 2

- Migrated the working v1.0.1 software and session data to the per-user AppData installation. Desktop Explorer opened the **Local AI Workbench** shortcut. The manager registered its Windows notification icon and kept the same process and two owned helper listeners through a close and reopen.
- Opened cdesktop from the manager in the Windows browser. A Qwen Code ACP turn on the laptop completed with 35 message events from the standalone Node.js 26.12.1 runtime. [cdesktop receipt](evidence/standalone-cdesktop-turn.json)
- Reused the existing AISAK Local Continue profile. Chat, accepted Tab completion and a reviewed inline edit passed in the actual VS Code UI. The two Continue configuration files and the VS Code profile settings retained their hashes. The default autocomplete route on 8081 passed streaming while sharing the existing 8083 helper.
- Verified local model sources and compared the standard 9B with Heretic v2 and HauhauCS Aggressive. Both fit in the RTX 5070's VRAM. Each tied the baseline at 2/4 strict checks. The original 35B listener was restored. [Model evidence](MODEL-COMPARISON.md)
- Left Windows running. A reboot with Codex fully closed, notification-area activation on the standalone installation, and service survival across Codex exit remain pending. [Acceptance](ACCEPTANCE.md#standalone-windows-use-and-continue-december-2) · [Standalone procedure](STANDALONE.md#verify-from-a-fresh-windows-session)
- Added the existing Heretic v2 and HauhauCS Aggressive 9B downloads as selectable profiles while preserving the standard 9B preference and 35B performance profile. Both returned the expected reply on one isolated endpoint in sequence. Port 8080 retained its original server, and the saved Continue settings were untouched. Packaged the updated bundle, configuration and weights for recovery. [Smoke test](evidence/added-9b-profiles-smoke.json)
