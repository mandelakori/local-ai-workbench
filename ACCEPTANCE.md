# Local AI Workbench acceptance

November 30, 2026. This matrix describes the Windows installation and disposable acceptance fixtures. [Benchmarks and raw evidence](BENCHMARKS.md) · [Installation and recovery](README.md) · [Inventory and pins](INVENTORY.md)

| Requirement | Status | Acceptance evidence |
|---|---|---|
| Preserve installed components and mechanical designs | Passed | Kept the running cdesktop build and existing inference weights. The native CAD test guarded document identity before every edit and confined save and export paths to its scratch directory. |
| RAM, commit, paging, context and expert offload investigation | Passed | Measured installed 35B, four same-weight alternatives 16–32K, and the separate 9B profile. The 35B samples reached 56–2,039 MiB of minimum available RAM across the alternatives. |
| Performance and low-memory profiles | Passed | Kept the 35B vision profile. The 9B text profile reached a minimum of 9,434 MiB in three direct probes with VS Code, cdesktop, SolidWorks and Chrome open. Both use the same endpoint alias. |
| cdesktop on the installed 9B profile | Passed | Native Qwen Code passed 6/6, recalled the same-session marker, waited for a supervised write and stopped a running turn on the laptop endpoint. The cdesktop executable still matches the validated hash. |
| At least 4 GiB available in normal multitasking | Partially verified | The direct 9B probes cleared the target. One harder Qwen Code run reached 4,023 MiB. The same target failed on the installed 35B and all four 35B alternatives. |
| Two-thread autocomplete | Passed | The helper stayed CPU-only with the verified two-thread setting. |
| Memory-pressure warning | Passed | Manager displays available RAM, and the native tray test exercised warning presentation. The warning threshold defaults to 4 GiB. |
| Idle model unloading and automatic wake | Passed | Native sleep under passive health polling reduced private commit from 6,800 to 984 MiB and reclaimed 5,592 MiB of total VRAM. The next request woke the model and returned the correct sequence. |
| SolidWorks part, sketch and dimensions | Passed | Created a new part, two driven sketch dimensions and a driven hole diameter. Verified the extrusion dimension before and after an edit. |
| SolidWorks extrusion and cut | Passed | Independently measured 13,500 mm³ for the block and used the analytic blind-hole volume as the cut oracle. |
| SolidWorks fillet and chamfer | Passed | The straight-edge fillet matched the analytic volume delta and appeared in the feature tree. The chamfer removed 17.124078 mm³. Earlier coordinate and whole-face fillet picks missed their expected geometry. |
| SolidWorks feature tree, measurement and validation | Passed | Feature-tree readback and independent volume calculations verified the coupon. Surface or curvature validation on arbitrary parts was outside this check. |
| SolidWorks save, reopen and STEP export | Passed | The 60,894-byte part reopened at the same measured volume. The 31,982-byte STEP passed envelope verification. |
| SolidWorks error recovery and undo | Passed | An unknown dimension returned an error. Undo restored measured volume after a fillet and the extrusion dimension change. |
| Local model selects and executes CAD tools | Passed | The 9B model independently chose read, set and read-back for a permitted dimension. The grader verified the 16 mm result and geometry change, then restored the original volume without saving the edit. |
| Native tray status and endpoint health | Passed | Read the native Windows menu entries and exercised status output against a loopback health fixture. The fixture covered Ready, Busy, Error and Offline. |
| Tray Open, Start All, Stop All, individual Start/Stop/Restart, profile choices and Exit | Passed | Automated native menu dispatch exercised all 18 commands. Selection return values were injected while actual Win32 menus were built and inspected. Two live isolated helpers passed Start All, individual Restart/Stop/Start, Stop All and service termination on Exit. |
| Physical tray menu click and every production process lifecycle | Partially verified | The installed GUI exercised profile selection, Start All, close and same-PID reopening. Physical tray clicks and repeated lifecycle controls on the production 35B and remote tunnel were outside the live test. |
| Window hide, explicit exit and duplicate protection | Passed | The installed manager hid and reopened from its Start menu shortcut while its helper and tunnel listeners stayed up. A live fixture exercised explicit service termination. |
| Repeated Pi, Qwen Code and OpenCode comparison | Passed | Completed 12 matched cold/warm trials with independent grading and resource/token measurements. |
| 9B reliability on the harder repository task | Failed | All six trials timed out with 6–12 of 14 tests passing. An independent reference implementation passed 14/14. |
| Reboot procedure, capture and rehearsal | Passed | Built-in Windows PowerShell captured the boot time and prior cdesktop session. All ten same-boot checks passed, including six shortcut targets, nine configuration hashes, model ownership, credential-free chat, FIM and native SolidWorks MCP. |
| Full reboot, post-reboot UI and persistence | Untested | Requires explicit reboot approval after open work is saved. The validation script refuses to count the rehearsal as a reboot. |
| Fresh installation, backup and isolated restore | Passed | Installed 687 pinned public npm packages and the pinned VSIX in a fresh directory. A reinstall from the populated npm cache worked offline. Nine restored files, including the selected inference profile, matched their hashes. A corrupted copy was rejected. |
| Core operation without Codex or paid AI credentials | Passed | Shortcuts use Windows PowerShell. Native model endpoints and local harness inference use loopback. A100 access and SolidWorks licensing remain separate prerequisites for those optional integrations. |
