# Windows setup and personalization

For a single setting, establish only the relevant Windows/app version, current value, goal and authority. For a broad setup review, confirm the relevant device model, OS edition/build, expected uses and managed-device restrictions; check architecture when compatibility matters using `docs/CAPABILITIES.md`. Check updates, vendor-supported drivers, backup/recovery and security status using official guidance for the installed build. Keep necessary accessibility, backup, synchronization, remote support and communications. Do not use generic debloat lists.

## High-value reversible review

- **Startup apps:** Windows Settings > Apps > Startup or Task Manager startup list, depending on version. Review detected apps with the user in one batch. Disable only unwanted startup behavior, not the app itself. Record prior state and verify after sign-in. Some apps register other startup mechanisms; inspect them without changing system services. [S-STARTUP]
- **Background activity:** some Windows apps expose per-app background permissions in Advanced options. Classic desktop apps may instead have their own tray, close-to-background or startup preferences; don't assume all apps have the Windows setting. Ask whether notifications, sync or quick access are desired. Check the exact app/version's official documentation, and verify that closing actually stops the intended process if requested. [S-BACKGROUND]
- **Privacy and AI features:** identify installed features and user intent. Use build-specific official controls; distinguish optional AI features from security protections that use reputation or machine learning. Do not disable security simply because it uses AI. [S-SECURITY]
- **Energy and responsiveness:** explain the supported power modes and likely tradeoffs; higher power may increase heat, noise and battery drain. Measure the actual workload before claiming a performance or energy benefit. Choose reversible settings and verify.

When a menu is absent, re-check OS build, language and app type. Ask for a redacted screenshot only if needed. Avoid registry edits unless a future validated workflow supports a specific, reversible, authorized change.

## Pointer speed: first native setting adapter

Windows exposes a system pointer-speed preference from 1 to 20 through the documented read-only SPI_GETMOUSESPEED operation. This is not mouse DPI, raw input sensitivity or an application-specific setting. It does not imply a performance gain. Ask about comfort and accessibility; do not impose a universal value. With an already available Python installation, the optional adapter can read the original value and verify a user-performed change. Use the capability preflight and specific read consent for assistant-side collection, or let the user run the documented helper and review the result before sharing. Neither path authorizes writes. [S-MOUSE-SPI]

Windows 11: Settings > Bluetooth & devices > Mouse > Mouse pointer speed. Windows 10: Settings > Devices > Mouse > Cursor speed. Confirm the installed version, language and accessibility requirements before giving exact instructions. Keep the original value, adjust the slider manually and reread the setting; restore the original value if the user dislikes the result. A GUI may not display every numeric value, so do not equate an unlabeled slider position to an exact number without verification. Raw-input games may ignore this setting. [S-MOUSE-SETTINGS]

See `tools/windows/README.md` for the optional read/plan/verify commands and limitations. No device-write command is provided.

## Batch startup and background review

Treat registration at sign-in, permission for background work, closing a window to the tray and an actually running process as separate observations. For startup status, use Settings > Apps > Startup or the Startup apps tab of Task Manager; confirm each app and its enabled/disabled state in the actual desktop. Task Manager startup impact is a sign-in measurement, not continuous CPU or RAM usage. Some entries are managed through startup folders or other mechanisms. [S-STARTUP]

The optional read-only Run inventory in `tools/windows/startup.ps1` is partial evidence, not the authoritative enabled/disabled list. It counts registered values in the current-user and machine Run keys; machine registry views are separate on 64-bit Windows. Do not sum them into a unique application count, infer that a registration executes, or assume a missing registration means the app cannot start. It deliberately omits RunOnce, startup folders, packaged startup tasks, scheduled tasks, services and other mechanisms. [S-RUN-KEYS] [S-WOW64-KEYS] [S-REG-NAMES] [S-REG-VIEW]

For supported Windows 11 apps, inspect Advanced options or per-app battery usage controls; preserve the distinction between Always, Power optimized and Never. Windows 10 may present a background toggle instead. Desktop applications can use their own settings, including a distinct close-to-tray option; verify the exact app version and do not invent a universal switch. [S-BACKGROUND] [S-BG-POWER]

Group review rows by app and distinguish each control. Ask which notifications, calls, synchronization, remote access, security, accessibility and update functions must remain available. Let the user keep a setting, choose a supported alternative or defer it. Preserve unknown or unsupported states; do not infer a preference from silence. The optional batch review helper accepts only review-local row numbers and typed choices; the mapping to real applications remains local. A candidate is not an approval and does not establish that a change is safe.

Before a manual change, confirm the exact application/publisher and account, supported control, dependencies, original value and intended behavior. Exclude security/managed protections. Recheck the state immediately before changing it, change one setting at a time where dependencies are uncertain, and verify in the same UI afterwards. For startup, verify after the next user-approved sign-in; do not restart automatically. For close behavior, save work and check the app/tray and Task Manager after closing; process names alone do not prove application identity, and a helper may legitimately persist. Never kill processes automatically. If the result is undesirable, restore the recorded value through the same verified control and recheck behavior. Compare representative measurements before claiming resource savings.

See `tools/windows/README.md` for the optional inventory, manual review and assistant-assisted candidate selection contracts. A selection retains the user-confirmed values and original rollback references, not permission or dependency clearance. No automatic writes are provided.
