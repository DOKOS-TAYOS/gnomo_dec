# Windows setup and personalization

Start with OS edition, version and build, device model, architecture, expected uses and managed-device restrictions. Check updates, vendor-supported drivers, backup/recovery and security status using official guidance for the installed build. Keep necessary accessibility, backup, synchronization, remote support and communications. Do not use generic debloat lists.

## High-value reversible review

- **Startup apps:** Windows Settings > Apps > Startup or Task Manager startup list, depending on version. Review detected apps with the user in one batch. Disable only unwanted startup behavior, not the app itself. Record prior state and verify after sign-in. Some apps register other startup mechanisms; inspect them without changing system services. [S-STARTUP]
- **Background activity:** some Windows apps expose per-app background permissions in Advanced options. Classic desktop apps may instead have their own tray, close-to-background or startup preferences; don't assume all apps have the Windows setting. Ask whether notifications, sync or quick access are desired. Check the exact app/version's official documentation, and verify that closing actually stops the intended process if requested. [S-BACKGROUND]
- **Privacy and AI features:** identify installed features and user intent. Use build-specific official controls; distinguish optional AI features from security protections that use reputation or machine learning. Do not disable security simply because it uses AI. [S-SECURITY]
- **Energy and responsiveness:** measure the actual workload before adjusting power modes; higher power may increase heat, noise and battery drain. Choose reversible settings and verify.

When a menu is absent, re-check OS build, language and app type. Ask for a redacted screenshot only if needed. Avoid registry edits unless a future validated workflow supports a specific, reversible, authorized change.

## Pointer speed: first native setting adapter

Windows exposes a system pointer-speed preference from 1 to 20 through the documented read-only SPI_GETMOUSESPEED operation. This is not mouse DPI, raw input sensitivity or an application-specific setting. It does not imply a performance gain. Ask about comfort and accessibility; do not impose a universal value. With an already available Python installation and explicit permission, the optional adapter can read the original value and verify a user-performed change. [S-MOUSE-SPI]

Windows 11: Settings > Bluetooth & devices > Mouse > Mouse pointer speed. Windows 10: Settings > Devices > Mouse > Cursor speed. Confirm the installed version, language and accessibility requirements before giving exact instructions. Keep the original value, adjust the slider manually and reread the setting; restore the original value if the user dislikes the result. A GUI may not display every numeric value, so do not equate an unlabeled slider position to an exact number without verification. Raw-input games may ignore this setting. [S-MOUSE-SETTINGS]

See `tools/windows/README.md` for the optional read/plan/verify commands and limitations. No device-write command is provided.
