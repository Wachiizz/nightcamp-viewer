# Release policy — owner preference

From **v0.3.5** onward (recorded 2026-12-22):

- Release **source only**: bump `__version__`, commit, tag `vX.Y.Z`, push `main --tags`.
- GitHub Actions builds/publishes `NightcampViewer-X.Y.Z.zip` + `manifest.json`; that is the only release asset to update.
- **Do NOT rebuild, bump, or upload the Windows installer `.exe` again.** `NightcampViewer-Setup-0.3.5.exe` on the v0.3.5 release is the final installer and stays untouched.
- Do not spend time on PyInstaller / Inno Setup / installer rebuilds unless the owner explicitly reverses this instruction.
- The owner uses the source version (`Start.bat`) with in-app auto-update; the installer is only a frozen copy for sharing as-is.

## WebView2 update channel (added 2026-12-23)

- The owner requested a C# WinForms + WebView2 edition with auto-update: `webview2/`.
- For tags from v0.4.2 onward the release workflow also builds and uploads
  `NightcampViewerWV2-<version>.zip` and `webview2-manifest.json`.
- Bump `MainForm.Version` in `webview2/src/MainForm.cs` for every WebView2 release.
- Keep the old Python source zip/manifest too. No Windows installer rebuilds.
- WebView2 data is stored locally in `webview2/data/` and must be preserved by updates.
