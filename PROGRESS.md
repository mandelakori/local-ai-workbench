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

Machine-readable evidence lives in `evidence`. Raw agent transcripts, model logs and temporary projects are retained locally under `.runtime`.
