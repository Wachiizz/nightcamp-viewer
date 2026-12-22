"""PyInstaller entry point for the standalone Windows build."""

from nightcamp.desktop.main import main

if __name__ == "__main__":
    raise SystemExit(main())
