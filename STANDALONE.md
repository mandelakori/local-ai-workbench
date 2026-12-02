# Standalone Windows installation

The **Local AI Workbench** desktop shortcut and the Start menu group use built-in Windows PowerShell and the per-user installation at `%LOCALAPPDATA%\LocalAIWorkbench`. The shortcut opens the manager and starts the three configured local models. **Open Coding UI** opens cdesktop in the Windows default browser. **Open VS Code** opens the existing **AISAK Local** Continue profile without installing extensions or changing its entries.

Closing the manager window hides it. Use the notification area, including the hidden-icons arrow, or double-click the desktop shortcut to reopen it. **Exit** stops the models owned by the manager. The browser window and VS Code can be closed independently.

The standalone installation has the v1.0.1 software, bundled 9B model, manager preferences, cdesktop database and session logs, and Qwen configuration. The existing model runtime, shared weights and Continue profile remain under `%USERPROFILE%\LocalAI`. Existing sessions can still refer to their original project locations. The v1.0.1 source checkout and release backups remain available. Use the standalone cdesktop for new sessions so the two copies do not diverge.

## Verify from a fresh Windows session

In Windows PowerShell, open the installed scripts directory with `Set-Location "$env:LOCALAPPDATA\LocalAIWorkbench\scripts"`. Run its scripts using `.\Verify-Standalone.ps1`, or invoke the file explicitly with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Verify-Standalone.ps1`.

1. Open Windows PowerShell and run `Verify-Standalone.ps1 -Phase Capture` from the installed `scripts` directory. Keep its two generated prompts and fixture paths. Save open work and exit Codex completely. Restart Windows and sign in. Leave Codex closed until the test is finished.
2. Double-click **Local AI Workbench** on the desktop. Wait for the three local models. Close the manager with the title bar X, then open it from its notification-area icon.
3. Click **Open Coding UI**. Start a local Qwen Code turn and enter the generated cdesktop prompt. Confirm the marker appears in the assistant reply.
4. Click **Open VS Code**. In Continue chat, use **AISAK** and enter the generated Continue prompt. Confirm the marker in the reply.
5. Open the disposable `square.py` shown by `Verify-Standalone.ps1 -Phase Capture`. Place the caret after `return`, trigger Continue autocomplete, accept the inline square expression with **Tab**, and save. In the second file, `inline_edit.py`, select the function, press **Ctrl+I**, and ask Continue to make the function add two. Review and accept the edit, then save.
6. The independent verifier writes `.runtime\standalone-verification.json`. It checks the boot time, absence of Codex at the time of verification, ownership of the three model processes, tray interaction, both chat replies, and the saved editor results. For a manual run, use Windows PowerShell and `Verify-Standalone.ps1 -Phase Validate` in the installed `scripts` directory. The checker records evidence and leaves the applications running.

The same-boot Windows and Continue checks are recorded in the [acceptance matrix](ACCEPTANCE.md#standalone-windows-use-and-continue-december-2). A restart with Codex fully closed is still pending.

The AISAK Local chat and edit entries use `local-qwen` on 8080. Autocomplete uses native llama.cpp FIM on 8083, and reranking uses 8084. If your default VS Code Continue config declares its existing OpenAI autocomplete URL on 8081, the manager forwards that loopback port to the same CPU helper. The older model alias and API both remain usable, with one model process.

If a model port is already owned by another application, the manager reports it as external. Finish work in that application before stopping it or use a clean restart. The installer leaves existing listeners and user startup settings in place.

## Reinstall or roll back

Restore the original Workbench source and recovery data with the v1.0.1 recovery instructions. Run the updated `scripts\Install-Standalone.ps1` from a complete, closed Workbench source installation to create a fresh standalone copy. It stops if the destination already exists. Keep an existing standalone directory as a backup before replacing it, especially its cdesktop database and session history.

To return to the original copy, exit the standalone manager and cdesktop, then run the original copy's `scripts\Install-Shortcuts.ps1` to repoint the shortcut targets. Check which model processes own the ports before starting both installations. The original v1.0.1 release files and its backup remain usable.
