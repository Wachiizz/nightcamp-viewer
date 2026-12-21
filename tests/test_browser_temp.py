from __future__ import annotations

import os
from pathlib import Path

import pytest

from nightcamp.browser.profile_manager import ProfileManager
from nightcamp.core.config import Settings


def test_profile_manager_uses_writable_data_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    broken_temp = tmp_path / "unusable-user-temp"
    monkeypatch.setenv("TEMP", str(broken_temp))
    monkeypatch.setenv("TMP", str(broken_temp))

    profiles_dir = tmp_path / "profiles"
    manager = ProfileManager(Settings(), profiles_dir)
    expected = (tmp_path / "tmp" / "playwright").resolve()

    assert expected.is_dir()
    assert manager._temp_dir == expected
    assert Path(os.environ["TEMP"]) == expected
    assert Path(os.environ["TMP"]) == expected

