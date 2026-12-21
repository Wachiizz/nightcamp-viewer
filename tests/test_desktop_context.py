from __future__ import annotations

from pathlib import Path

from nightcamp.core.config import AccountConfig
from nightcamp.desktop.context import DesktopContext


def _make_project(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "settings.yaml").write_text(
        "runtime:\n  game_url: https://play.nightcamp.app/\n"
        "network:\n  mode: standalone\n",
        encoding="utf-8",
    )


def test_desktop_url_precedence_and_prefs_persistence(tmp_path: Path) -> None:
    _make_project(tmp_path)
    context = DesktopContext(tmp_path)
    try:
        assert context.default_game_url() == "https://play.nightcamp.app/"
        plain = AccountConfig(id="acc", username="u")
        assert context.account_url(plain) == "https://play.nightcamp.app/"
        custom = AccountConfig(id="acc", username="u", game_url="https://example.test/play")
        assert context.account_url(custom) == "https://example.test/play"
        assert context.prefs["open_panes"] is None  # first run: window opens two demo panes
        context.prefs["game_url"] = "https://example.test/default"
        context.prefs["open_panes"] = ["acc01", "acc03"]
        context.save_prefs()
    finally:
        context.close()

    again = DesktopContext(tmp_path)
    try:
        assert again.default_game_url() == "https://example.test/default"
        assert again.prefs["open_panes"] == ["acc01", "acc03"]
        assert again.profile_dir("acc01") == (tmp_path / "data" / "desktop" / "profiles" / "acc01").resolve()
    finally:
        again.close()

