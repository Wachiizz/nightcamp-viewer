# Release policy — Nightcamp Viewer (WebView2)

The project is now the C# WinForms + Microsoft Edge WebView2 edition under `webview2/`.
The old Python/PySide6 version has been removed from the repository (it remains in git history).

- Bump `MainForm.Version` in `webview2/src/MainForm.cs` for every release, then commit, tag `vX.Y.Z`, push `main --tags`.
- GitHub Actions (windows-latest) builds the WebView2 edition and uploads:
  - `NightcampViewerWV2-<version>.zip`
  - `webview2-manifest.json`
- The app auto-updates from GitHub Releases: checks the latest release, downloads the zip, verifies SHA-256, backs up old app files under `webview2/data/updates/`, swaps files, and restarts. User data in `webview2/data/` must always be preserved.
- Do not recreate the old Python source release zip/manifest or the old Qt/PySide6 installer. No Setup.exe rebuilds.
- The exe and runtime files are built locally with `webview2/build.bat` or by GitHub Actions; `webview2/*.exe` and `webview2/data/` are gitignored.
