# Windows setup and personalization

Start with OS edition, version and build, device model, architecture, expected uses and managed-device restrictions. Check updates, vendor-supported drivers, backup/recovery and security status using official guidance for the installed build. Keep necessary accessibility, backup, synchronization, remote support and communications. Do not use generic debloat lists.

## High-value reversible review

- **Startup apps:** Windows Settings > Apps > Startup or Task Manager startup list, depending on version. Review detected apps with the user in one batch. Disable only unwanted startup behavior, not the app itself. Record prior state and verify after sign-in. Some apps register other startup mechanisms; inspect them without changing system services. [S-STARTUP]
- **Background activity:** some Windows apps expose per-app background permissions in Advanced options. Classic desktop apps may instead have their own tray, close-to-background or startup preferences; don't assume all apps have the Windows setting. Ask whether notifications, sync or quick access are desired. Check the exact app/version's official documentation, and verify that closing actually stops the intended process if requested. [S-BACKGROUND]
- **Privacy and AI features:** identify installed features and user intent. Use build-specific official controls; distinguish optional AI features from security protections that use reputation or machine learning. Do not disable security simply because it uses AI. [S-SECURITY]
- **Energy and responsiveness:** measure the actual workload before adjusting power modes; higher power may increase heat, noise and battery drain. Choose reversible settings and verify.

When a menu is absent, re-check OS build, language and app type. Ask for a redacted screenshot only if needed. Avoid registry edits unless a future validated workflow supports a specific, reversible, authorized change.
