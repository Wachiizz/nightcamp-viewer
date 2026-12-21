"""State shared by the native desktop windows (accounts, vault, preferences)."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from .. import __version__
from ..core.accounts import AccountStore
from ..core.config import (
    PROJECT_ROOT,
    AccountConfig,
    LoadedConfig,
    Settings,
    load_settings,
)
from ..core.secrets import atomic_write_text
from ..core.vault import CredentialVault, VaultError

_log = logging.getLogger("nightcamp.desktop")

DEFAULT_GAME_URL = "https://play.nightcamp.app/"


class DesktopContext:
    """Owns the account catalog / encrypted vault used by the desktop viewer.

    The web dashboard has its own worker runtime; the desktop app reads the same
    ``config/accounts.yaml`` and ``data/vault.db`` so existing accounts can be
    reused without running the web server.
    """

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or PROJECT_ROOT).resolve()
        config_file = self.root / "config" / "settings.yaml"
        self.loaded: LoadedConfig = load_settings(config_file, root=self.root)
        self.settings: Settings = self.loaded.settings
        self.paths = self.loaded.paths
        self.vault = CredentialVault(
            self.paths.vault_db,
            self.paths.vault_key,
            key_env=self.settings.vault.key_env,
        )
        self.store = AccountStore(self.paths.accounts_file, self.vault)
        self.desktop_dir = self.paths.data_dir / "desktop"
        self.profiles_dir = self.desktop_dir / "profiles"
        self.prefs_file = self.desktop_dir / "prefs.json"
        self.desktop_dir.mkdir(parents=True, exist_ok=True)
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self.prefs: dict[str, Any] = self._load_prefs()

    # ------------------------------------------------------------------ preferences
    def _load_prefs(self) -> dict[str, Any]:
        default_url = (
            str(self.settings.runtime.game_url or "").strip() or DEFAULT_GAME_URL
        )
        prefs: dict[str, Any] = {
            "game_url": default_url,
            # None means "first run" -> the window restores the first two enabled
            # accounts. An explicit empty list means the user closed every pane.
            "open_panes": None,
            "github_repo": self.settings.updater.github_repo,
            "auto_update_check": True,
        }
        if self.prefs_file.is_file():
            try:
                raw = json.loads(self.prefs_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    prefs.update(raw)
            except (OSError, ValueError) as exc:
                _log.warning("อ่าน desktop prefs ไม่ได้: %s", type(exc).__name__)
        if not str(prefs.get("game_url") or "").strip():
            prefs["game_url"] = default_url
        return prefs

    def save_prefs(self) -> None:
        try:
            self.desktop_dir.mkdir(parents=True, exist_ok=True)
            atomic_write_text(
                self.prefs_file,
                json.dumps(self.prefs, ensure_ascii=False, indent=2) + "\n",
            )
        except OSError as exc:
            _log.warning("บันทึก desktop prefs ไม่ได้: %s", type(exc).__name__)

    # ------------------------------------------------------------------ accounts / URLs
    def default_game_url(self) -> str:
        value = str(self.prefs.get("game_url") or "").strip()
        if value:
            return value
        return str(self.settings.runtime.game_url or "").strip() or DEFAULT_GAME_URL

    def account_url(self, account: AccountConfig) -> str:
        override = (account.game_url or "").strip()
        return override or self.default_game_url()

    def accounts(self) -> list[AccountConfig]:
        return self.store.list_accounts()

    def get_account(self, account_id: str) -> AccountConfig | None:
        return self.store.get(account_id)

    def has_credentials(self, account: AccountConfig) -> bool:
        try:
            return self.vault.exists(account.credential_name)
        except VaultError:
            return False

    def profile_dir(self, account_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", account_id):
            raise ValueError(f"account id ไม่ปลอดภัย: {account_id!r}")
        return self.profiles_dir / account_id

    # ------------------------------------------------------------------ updates
    def github_repo(self) -> str:
        return str(self.prefs.get("github_repo") or self.settings.updater.github_repo or "").strip()

    def auto_update_check(self) -> bool:
        return bool(self.prefs.get("auto_update_check", True))

    def updater_settings(self) -> Any:
        """Desktop preferences override the YAML updater source when set."""

        repo = self.github_repo()
        if repo and repo != self.settings.updater.github_repo:
            return self.settings.updater.model_copy(update={"github_repo": repo})
        return self.settings.updater

    def make_update_manager(self) -> Any:
        from ..updater.update_manager import UpdateManager

        return UpdateManager(
            settings=self.updater_settings(),
            current_version=__version__,
            state_dir=self.paths.update_state_dir,
            staging_dir=self.paths.update_staging_dir,
            backup_dir=self.paths.update_backup_dir,
            install_root=self.paths.install_root,
        )

    def close(self) -> None:
        try:
            self.vault.close()
        except Exception as exc:  # pragma: no cover - best-effort shutdown
            _log.debug("vault close error: %s", type(exc).__name__)


__all__ = ["DEFAULT_GAME_URL", "DesktopContext"]
