"""Typed configuration for Nightcamp Assistant.

This project is a manual multi-boxing assistant: there is no gameplay AI,
computer vision, OCR, autonomous farm loop or automatic reconnect logic.
Game-specific DOM selectors and user-triggered quick macros live in YAML files.
"""

from __future__ import annotations

import os
import re
import socket
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

PROJECT_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
MACRO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
TAG_RE = re.compile(r"^[A-Za-z0-9_\-\u0E00-\u0E7F ]{1,24}$")


class ConfigError(ValueError):
    """Raised when a YAML config is missing, malformed or inconsistent."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


def _format_validation_error(exc: ValidationError) -> str:
    """Format pydantic errors without echoing values that might be secrets."""

    parts: list[str] = []
    for item in exc.errors(include_url=False):
        loc = ".".join(str(p) for p in item.get("loc", ())) or "<root>"
        parts.append(f"{loc}: {item.get('msg', 'invalid value')}")
    return "; ".join(parts)


def _load_yaml(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ConfigError(f"ไม่พบไฟล์ config: {path}") from exc
    except OSError as exc:
        raise ConfigError(f"อ่านไฟล์ config ไม่ได้: {path}: {exc}") from exc
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML ไม่ถูกต้องใน {path}: {exc}") from exc


def resolve_under_root(root: Path, value: str | os.PathLike[str]) -> Path:
    """Resolve a config path; relative paths are relative to the project root."""

    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def validate_http_url(value: str) -> str:
    if not value.startswith(("http://", "https://")):
        raise ValueError("ต้องเป็น URL แบบ http:// หรือ https://")
    return value


def _dedupe_strings(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        cleaned = value.strip()
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


# ---------------------------------------------------------------------------
# Application, browser, network and updater settings
# ---------------------------------------------------------------------------


class ViewportSettings(_Model):
    width: int = Field(1280, ge=640, le=4096)
    height: int = Field(720, ge=360, le=2160)


class AppSettings(_Model):
    name: str = Field("Nightcamp Assistant", min_length=1, max_length=80)
    data_dir: str = "data"


class ServerSettings(_Model):
    host: str = "127.0.0.1"
    port: int = Field(8765, ge=1, le=65535)
    auth_token: str = Field("", repr=False)
    auth_token_file: str = "data/secrets/api_token.txt"
    public_url: str | None = None

    @field_validator("public_url")
    @classmethod
    def _public_url(cls, value: str | None) -> str | None:
        return validate_http_url(value) if value else value


class BrowserSettings(_Model):
    """Chromium and resource policy. There is intentionally no max-account limit."""

    headless: bool = True
    channel: str | None = None
    executable_path: str | None = None
    viewport: ViewportSettings = Field(default_factory=ViewportSettings)
    locale: str = "th-TH"
    timezone_id: str = "Asia/Bangkok"
    user_agent: str | None = None
    device_scale_factor: float = Field(1.0, ge=0.5, le=3.0)
    profiles_dir: str = "data/profiles"
    # Serialised start/login queue: raise only if the machine can handle more parallel logins.
    max_concurrent_starts: int = Field(1, ge=1, le=16)
    launch_stagger_seconds: float = Field(1.5, ge=0, le=30)
    stop_timeout_seconds: float = Field(8.0, ge=1, le=60)
    # Hidden-tile resource policy: "freeze" uses Page.setWebLifecycleState, "throttle" only uses CDP CPU throttling.
    hidden_mode: Literal["freeze", "throttle"] = "freeze"
    hidden_delay_seconds: float = Field(8.0, ge=0, le=600)
    background_cpu_throttle: float = Field(4.0, ge=1, le=20)
    viewed_cpu_throttle: float = Field(1.0, ge=1, le=20)
    cache_size_mb: int = Field(80, ge=16, le=2048)
    mute_audio: bool = True
    disable_extensions: bool = True
    ignore_https_errors: bool = False
    navigation_timeout_ms: int = Field(45000, ge=5000, le=180000)
    default_timeout_ms: int = Field(6000, ge=1000, le=60000)
    login_timeout_seconds: float = Field(45.0, ge=5, le=600)
    manual_login_timeout_seconds: float = Field(600.0, ge=10, le=3600)
    wait_after_navigation_seconds: float = Field(1.5, ge=0, le=30)
    extra_args: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_resource_policy(self) -> BrowserSettings:
        if self.background_cpu_throttle < self.viewed_cpu_throttle:
            raise ValueError("browser.background_cpu_throttle ต้องไม่น้อยกว่า viewed_cpu_throttle")
        return self


class ScreencastSettings(_Model):
    format: Literal["jpeg", "webp"] = "jpeg"
    quality: int = Field(60, ge=20, le=100)
    max_width: int = Field(960, ge=320, le=1920)
    max_height: int = Field(540, ge=180, le=1080)
    max_fps: int = Field(6, ge=2, le=10)
    default_fps: int = Field(4, ge=2, le=10)
    every_nth_frame: int = Field(1, ge=1, le=10)

    @model_validator(mode="after")
    def _fps(self) -> ScreencastSettings:
        if self.default_fps > self.max_fps:
            raise ValueError("screencast.default_fps ต้องไม่มากกว่า max_fps")
        return self


class VaultSettings(_Model):
    db_path: str = "data/vault.db"
    key_file: str = "data/secrets/vault.key"
    key_env: str = "NIGHTCAMP_VAULT_KEY"


class InputSettings(_Model):
    backend: Literal["cdp", "playwright", "os"] = "cdp"
    default_hold_ms: int = Field(60, ge=0, le=5000)
    click_hold_ms: int = Field(40, ge=0, le=2000)
    type_delay_ms: int = Field(18, ge=0, le=500)
    broadcast_min_interval_ms: int = Field(25, ge=0, le=1000)
    broadcast_queue_size: int = Field(256, ge=4, le=5000)
    macro_timeout_seconds: float = Field(20.0, ge=1, le=120)


class RuntimeSettings(_Model):
    game_url: str = "http://127.0.0.1:8765/simulator"
    accounts_file: str = "config/accounts.yaml"
    selectors_file: str = "config/selectors.yaml"
    macros_file: str = "config/macros.yaml"
    telemetry_interval_seconds: float = Field(2.0, ge=0.5, le=30)
    max_log_entries: int = Field(300, ge=50, le=2000)

    @field_validator("game_url")
    @classmethod
    def _game_url(cls, value: str) -> str:
        return validate_http_url(value)


class LoggingSettings(_Model):
    dir: str = "logs"
    file: str = "nightcamp.log"
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    max_bytes: int = Field(5_000_000, ge=100_000)
    backup_count: int = Field(5, ge=0, le=50)
    console: bool = True


class NetworkSettings(_Model):
    """LAN hub settings; agent reconnect is only for the control channel, not gameplay."""

    mode: Literal["standalone", "worker", "hub"] = "standalone"
    name: str = Field(default_factory=socket.gethostname, max_length=80)
    hub_url: str | None = Field(None, repr=False)
    pairing_token: str = Field("", repr=False)
    pairing_token_file: str = "data/secrets/pairing_token.txt"
    discovery_enabled: bool = True
    discovery_port: int = Field(53531, ge=1024, le=65535)
    discovery_broadcast: str = "255.255.255.255"
    discovery_timeout_seconds: float = Field(4.0, ge=0.5, le=30)
    reconnect_min_seconds: float = Field(1.0, ge=0.2, le=60)
    reconnect_max_seconds: float = Field(30.0, ge=1, le=600)
    request_timeout_seconds: float = Field(20.0, ge=2, le=120)
    ws_max_frame_bytes: int = Field(4_000_000, ge=100_000, le=32_000_000)

    @field_validator("hub_url")
    @classmethod
    def _hub_url(cls, value: str | None) -> str | None:
        return validate_http_url(value.rstrip("/")) if value else value


class UpdaterSettings(_Model):
    manifest_url: str = ""
    github_repo: str = ""
    channel: Literal["stable", "beta"] = "stable"
    check_on_startup: bool = True
    check_interval_minutes: int = Field(360, ge=1, le=10080)
    auto_download: bool = False
    allow_insecure_http: bool = False
    request_timeout_seconds: float = Field(15.0, ge=1, le=120)
    max_manifest_bytes: int = Field(262_144, ge=1024, le=2_000_000)
    max_package_mb: int = Field(150, ge=1, le=2048)
    max_uncompressed_mb: int = Field(400, ge=1, le=4096)
    state_dir: str = "data/updates"
    backup_dir: str = "data/updates/backups"
    install_root: str = ""

    @field_validator("manifest_url")
    @classmethod
    def _manifest_url(cls, value: str) -> str:
        return validate_http_url(value) if value else value

    @field_validator("github_repo")
    @classmethod
    def _github_repo(cls, value: str) -> str:
        value = value.strip()
        if value and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value):
            raise ValueError("updater.github_repo ต้องเป็นรูปแบบ owner/repository")
        return value


class Settings(_Model):
    app: AppSettings = Field(default_factory=AppSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)
    browser: BrowserSettings = Field(default_factory=BrowserSettings)
    screencast: ScreencastSettings = Field(default_factory=ScreencastSettings)
    vault: VaultSettings = Field(default_factory=VaultSettings)
    input: InputSettings = Field(default_factory=InputSettings)
    runtime: RuntimeSettings = Field(default_factory=RuntimeSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    network: NetworkSettings = Field(default_factory=NetworkSettings)
    updater: UpdaterSettings = Field(default_factory=UpdaterSettings)

    @model_validator(mode="after")
    def _validate_reconnect(self) -> Settings:
        if self.network.reconnect_max_seconds < self.network.reconnect_min_seconds:
            raise ValueError("network.reconnect_max_seconds ต้องไม่น้อยกว่า reconnect_min_seconds")
        return self


@dataclass(frozen=True, slots=True)
class RuntimePaths:
    """Absolute paths derived from a loaded settings file."""

    root: Path
    config_file: Path
    data_dir: Path
    profiles_dir: Path
    logs_dir: Path
    vault_db: Path
    vault_key: Path
    api_token_file: Path
    pairing_token_file: Path
    accounts_file: Path
    selectors_file: Path
    macros_file: Path
    update_state_dir: Path
    update_backup_dir: Path
    install_root: Path
    worker_id_file: Path

    @property
    def update_staging_dir(self) -> Path:
        return self.update_state_dir / "staging"


@dataclass(frozen=True, slots=True)
class LoadedConfig:
    settings: Settings
    paths: RuntimePaths

    @property
    def root(self) -> Path:
        return self.paths.root


def _path_relative_to_root(path: Path) -> bool:
    try:
        first = path.parts[0].lower()
    except IndexError:
        return False
    return first in {"config", "data", "logs"}


def load_settings(config_path: str | os.PathLike[str] | None = None, *, root: Path | None = None) -> LoadedConfig:
    """Load ``settings.yaml`` and return typed settings plus resolved paths."""

    project_root = (root or PROJECT_ROOT).resolve()
    if config_path is None:
        env_path = os.environ.get("NIGHTCAMP_CONFIG", "").strip()
        selected = Path(env_path) if env_path else project_root / "config" / "settings.yaml"
    else:
        selected = Path(config_path)
    if not selected.is_absolute():
        selected = (project_root / selected) if _path_relative_to_root(selected) else (Path.cwd() / selected)
    selected = selected.resolve()
    raw = _load_yaml(selected)
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError(f"settings ต้องเป็น mapping ที่ส่วนบนสุด: {selected}")
    try:
        settings = Settings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"settings ไม่ถูกต้อง: {_format_validation_error(exc)}") from exc

    env_api = os.environ.get("NIGHTCAMP_API_TOKEN", "").strip()
    env_pairing = os.environ.get("NIGHTCAMP_PAIRING_TOKEN", "").strip()
    env_hub = os.environ.get("NIGHTCAMP_HUB_URL", "").strip()
    if env_api:
        settings.server.auth_token = env_api
    if env_pairing:
        settings.network.pairing_token = env_pairing
    if env_hub:
        settings.network.hub_url = validate_http_url(env_hub.rstrip("/"))

    root_path = project_root
    data_dir = resolve_under_root(root_path, settings.app.data_dir)
    updater_state = resolve_under_root(root_path, settings.updater.state_dir)
    backup_dir = (
        resolve_under_root(root_path, settings.updater.backup_dir)
        if settings.updater.backup_dir
        else updater_state / "backups"
    )
    paths = RuntimePaths(
        root=root_path,
        config_file=selected,
        data_dir=data_dir,
        profiles_dir=resolve_under_root(root_path, settings.browser.profiles_dir),
        logs_dir=resolve_under_root(root_path, settings.logging.dir),
        vault_db=resolve_under_root(root_path, settings.vault.db_path),
        vault_key=resolve_under_root(root_path, settings.vault.key_file),
        api_token_file=resolve_under_root(root_path, settings.server.auth_token_file),
        pairing_token_file=resolve_under_root(root_path, settings.network.pairing_token_file),
        accounts_file=resolve_under_root(root_path, settings.runtime.accounts_file),
        selectors_file=resolve_under_root(root_path, settings.runtime.selectors_file),
        macros_file=resolve_under_root(root_path, settings.runtime.macros_file),
        update_state_dir=updater_state,
        update_backup_dir=backup_dir,
        install_root=resolve_under_root(root_path, settings.updater.install_root or "."),
        worker_id_file=data_dir / "worker_id",
    )
    return LoadedConfig(settings=settings, paths=paths)


# ---------------------------------------------------------------------------
# Accounts — dynamic N, with optional group tags
# ---------------------------------------------------------------------------


class AccountConfig(_Model):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    display_name: str = Field("", max_length=80)
    enabled: bool = True
    role: Literal["main", "alt"] = "alt"
    auto_login: bool = True
    username: str = Field("", max_length=160)
    credential_ref: str | None = Field(None, pattern=r"^[A-Za-z0-9_\-.@]{1,80}$")
    game_url: str | None = None
    tags: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("game_url")
    @classmethod
    def _game_url(cls, value: str | None) -> str | None:
        return validate_http_url(value) if value else value

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        cleaned = _dedupe_strings(value)
        if len(cleaned) > 12:
            raise ValueError("tags ต่อบัญชีต้องไม่เกิน 12 รายการ")
        for tag in cleaned:
            if not TAG_RE.fullmatch(tag):
                raise ValueError(f"tag ไม่ถูกต้อง: {tag!r} (ใช้ตัวอักษร ตัวเลข ช่องว่าง _ - หรืออักษรไทย ยาว 1-24)")
        return cleaned

    @property
    def credential_name(self) -> str:
        return self.credential_ref or self.id


class AccountsFile(_Model):
    accounts: list[AccountConfig] = Field(default_factory=list)


def validate_account_list(accounts: list[AccountConfig]) -> list[AccountConfig]:
    """Reject duplicate ids case-insensitively (Windows profile directories collide by case)."""

    seen: set[str] = set()
    for account in accounts:
        folded = account.id.casefold()
        if folded in seen:
            raise ConfigError(f"accounts.id ซ้ำกัน (ไม่สนตัวพิมพ์เล็ก/ใหญ่): {account.id}")
        seen.add(folded)
    return accounts


def parse_accounts_data(raw: Any) -> list[AccountConfig]:
    if raw is None:
        raw = {"accounts": []}
    if isinstance(raw, list):
        raw = {"accounts": raw}
    if not isinstance(raw, dict):
        raise ConfigError("accounts.yaml ต้องมีคีย์ accounts")
    try:
        parsed = AccountsFile.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"accounts ไม่ถูกต้อง: {_format_validation_error(exc)}") from exc
    return validate_account_list(parsed.accounts)


def load_accounts_file(path: Path) -> list[AccountConfig]:
    return parse_accounts_data(_load_yaml(path))


# ---------------------------------------------------------------------------
# Login selectors (DOM only — no computer vision/OCR)
# ---------------------------------------------------------------------------


def _selector_list(values: list[str]) -> list[str]:
    cleaned = _dedupe_strings(values)
    if not cleaned:
        raise ValueError("ต้องมี selector อย่างน้อย 1 รายการ")
    if len(cleaned) > 12:
        raise ValueError("selector ต่อรายการต้องไม่เกิน 12 รายการ")
    for value in cleaned:
        if len(value) > 200 or "\n" in value or "\r" in value:
            raise ValueError("selector ยาวเกิน 200 ตัวอักษรหรือมีอักขระขึ้นบรรทัดใหม่")
    return cleaned


class SelectorConfig(_Model):
    """DOM selectors for optional auto-fill login and logged-in detection."""

    login_username: list[str] = Field(
        default_factory=lambda: ["#username", "input[name='username']", "input[type='email']", "input[name='login']"]
    )
    login_password: list[str] = Field(
        default_factory=lambda: ["#password", "input[name='password']", "input[type='password']"]
    )
    login_submit: list[str] = Field(
        default_factory=lambda: ["#login-submit", "button[type='submit']", ".login-submit", "button[name='login']"]
    )
    login_form: list[str] = Field(
        default_factory=lambda: ["#login-form", "form.login-form", "form[action*='login']"]
    )
    captcha: list[str] = Field(
        default_factory=lambda: ["iframe[src*='captcha']", ".captcha", "[data-captcha]", "#captcha"]
    )
    logged_in: list[str] = Field(
        default_factory=lambda: ["#game-root[data-state='playing']", "#hud", ".game-hud", "#game-container canvas"]
    )

    @field_validator("login_username", "login_password", "login_submit", "login_form", "captcha", "logged_in")
    @classmethod
    def _valid_selectors(cls, value: list[str]) -> list[str]:
        return _selector_list(value)


def load_selectors(path: Path) -> SelectorConfig:
    raw = _load_yaml(path)
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("selectors.yaml ต้องเป็น mapping ที่ส่วนบนสุด")
    try:
        return SelectorConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"selectors ไม่ถูกต้อง: {_format_validation_error(exc)}") from exc


# ---------------------------------------------------------------------------
# User-triggered quick macros (never looped or scheduled)
# ---------------------------------------------------------------------------


class MacroStep(_Model):
    """One constrained step of a manually triggered quick macro."""

    type: Literal["key", "click_selector", "click", "move", "wait", "text"]
    key: str | None = Field(None, min_length=1, max_length=32)
    modifiers: list[Literal["ctrl", "alt", "shift", "meta"]] = Field(default_factory=list, max_length=4)
    hold_ms: int = Field(60, ge=0, le=10_000)
    selectors: list[str] = Field(default_factory=list, max_length=12)
    fallback_key: str | None = Field(None, min_length=1, max_length=32)
    x: float | None = Field(None, ge=0, le=1)
    y: float | None = Field(None, ge=0, le=1)
    button: Literal["left", "right", "middle"] = "left"
    duration_ms: int = Field(100, ge=0, le=60_000)
    text: str | None = Field(None, max_length=256)

    @field_validator("selectors")
    @classmethod
    def _selectors(cls, value: list[str]) -> list[str]:
        if len(value) > 12:
            raise ValueError("selectors ต่อ step ต้องไม่เกิน 12 รายการ")
        for selector in value:
            if not selector.strip() or len(selector) > 200 or "\n" in selector or "\r" in selector:
                raise ValueError("selector ต้องยาว 1-200 ตัวอักษรและไม่มีอักขระขึ้นบรรทัดใหม่")
        return _dedupe_strings(value)

    @model_validator(mode="after")
    def _required_fields(self) -> MacroStep:
        if self.type == "key" and not self.key:
            raise ValueError("step type=key ต้องมี key")
        if self.type == "click_selector" and not self.selectors and not self.fallback_key:
            raise ValueError("step type=click_selector ต้องมี selectors หรือ fallback_key อย่างน้อยหนึ่งอย่าง")
        if self.type == "click_selector" and self.fallback_key and not self.selectors:
            pass  # DOM lookup is skipped; key fallback is intentional.
        if self.type in {"click", "move"} and (self.x is None or self.y is None):
            raise ValueError(f"step type={self.type} ต้องมี x และ y (0..1)")
        if self.type == "text" and self.text is None:
            raise ValueError("step type=text ต้องมี text")
        if len(set(self.modifiers)) != len(self.modifiers):
            raise ValueError("modifiers ซ้ำกัน")
        return self


class QuickMacro(_Model):
    """User-triggered macro shown as a quick button. It is never on a timer."""

    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    label: str = Field(min_length=1, max_length=40)
    description: str = Field("", max_length=120)
    hotkey: str | None = Field(None, max_length=32)
    steps: list[MacroStep] = Field(min_length=1, max_length=20)

    @field_validator("hotkey")
    @classmethod
    def _hotkey(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned or len(cleaned) > 32:
            raise ValueError("hotkey ต้องยาว 1-32 ตัวอักษร")
        return cleaned


class MacrosFile(_Model):
    macros: list[QuickMacro] = Field(default_factory=list, max_length=40)

    @field_validator("macros")
    @classmethod
    def _unique(cls, value: list[QuickMacro]) -> list[QuickMacro]:
        ids: set[str] = set()
        hotkeys: set[str] = set()
        for macro in value:
            if macro.id in ids:
                raise ValueError(f"macros.id ซ้ำกัน: {macro.id}")
            ids.add(macro.id)
            if macro.hotkey:
                key = macro.hotkey.casefold()
                if key in hotkeys:
                    raise ValueError(f"macros.hotkey ซ้ำกัน: {macro.hotkey}")
                hotkeys.add(key)
        return value


def load_macros(path: Path) -> MacrosFile:
    raw = _load_yaml(path)
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("macros.yaml ต้องเป็น mapping ที่ส่วนบนสุด (คีย์ macros)")
    try:
        return MacrosFile.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"macros ไม่ถูกต้อง: {_format_validation_error(exc)}") from exc


__all__ = [
    "AccountConfig",
    "AccountsFile",
    "BrowserSettings",
    "ConfigError",
    "LoadedConfig",
    "MACRO_ID_RE",
    "MacroStep",
    "MacrosFile",
    "NetworkSettings",
    "QuickMacro",
    "RuntimePaths",
    "SelectorConfig",
    "ServerSettings",
    "Settings",
    "ScreencastSettings",
    "UpdaterSettings",
    "load_accounts_file",
    "load_macros",
    "load_selectors",
    "load_settings",
    "parse_accounts_data",
    "resolve_under_root",
    "validate_account_list",
    "validate_http_url",
]
