from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from nightcamp.core.accounts import AccountStore, AccountStoreError
from nightcamp.core.config import (
    AccountConfig,
    ConfigError,
    MacrosFile,
    MacroStep,
    QuickMacro,
    load_accounts_file,
    load_macros,
    load_selectors,
    load_settings,
)
from nightcamp.core.vault import CredentialVault


def write_working_config(tmp_path: Path, account_count: int = 8) -> None:
    config = tmp_path / "config"
    config.mkdir(parents=True, exist_ok=True)
    (config / "settings.yaml").write_text("server:\n  port: 8765\n", encoding="utf-8")
    accounts = [
        {
            "id": f"acc{i:02d}",
            "display_name": f"Account {i}",
            "username": f"user{i}",
            "credential_ref": f"acc{i:02d}",
            "role": "main" if i == 1 else "alt",
            "tags": ["Main"] if i == 1 else ["Alt", f"Team{i % 2}"],
        }
        for i in range(1, account_count + 1)
    ]
    (config / "accounts.yaml").write_text(yaml.safe_dump({"accounts": accounts}, allow_unicode=True), encoding="utf-8")
    (config / "selectors.yaml").write_text("logged_in: ['#game-root']\n", encoding="utf-8")
    (config / "macros.yaml").write_text(
        yaml.safe_dump(
            {
                "macros": [
                    {
                        "id": "toggle_auto",
                        "label": "Toggle AUTO",
                        "hotkey": "F8",
                        "steps": [
                            {
                                "type": "click_selector",
                                "selectors": ["#auto-btn"],
                                "fallback_key": "F8",
                            }
                        ],
                    }
                ]
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


def test_dynamic_number_of_accounts_and_loader(tmp_path: Path) -> None:
    write_working_config(tmp_path, account_count=9)
    loaded = load_settings(tmp_path / "config" / "settings.yaml", root=tmp_path)
    accounts = load_accounts_file(loaded.paths.accounts_file)
    assert len(accounts) == 9
    assert accounts[0].role == "main" and accounts[8].role == "alt"
    assert loaded.settings.runtime.accounts_file == "config/accounts.yaml"
    assert loaded.settings.browser.headless is True
    assert loaded.settings.browser.hidden_mode == "freeze"
    selectors = load_selectors(loaded.paths.selectors_file)
    assert selectors.logged_in == ["#game-root"]
    macros = load_macros(loaded.paths.macros_file)
    assert macros.macros[0].steps[0].fallback_key == "F8"
    assert loaded.settings.app.name == "Nightcamp Assistant"


def test_duplicate_ids_are_rejected_case_insensitively() -> None:
    with pytest.raises(ValidationError):
        MacrosFile.model_validate({"macros": [{"id": "x", "label": "x", "steps": [{"type": "key", "key": "Q"}]}] * 2})
    with pytest.raises(ConfigError):
        from nightcamp.core.config import parse_accounts_data

        parse_accounts_data(
            [
                {"id": "acc", "username": "u", "role": "alt"},
                {"id": "ACC", "username": "u2", "role": "alt"},
            ]
        )


def test_macro_step_validation_and_groups() -> None:
    with pytest.raises(ValidationError):
        MacroStep.model_validate({"type": "click_selector"})
    step = MacroStep.model_validate({"type": "click_selector", "fallback_key": "F8"})
    assert step.selectors == []
    macro = QuickMacro.model_validate({"id": "combo", "label": "Combo", "steps": [step.model_dump()]})
    assert macro.steps[0].fallback_key == "F8"
    with pytest.raises(ValidationError):
        AccountConfig.model_validate({"id": "acc", "username": "u", "tags": ["bad/tag"]})
    account = AccountConfig.model_validate({"id": "acc", "username": "u", "tags": ["Main", "Team A", "Main"]})
    assert account.tags == ["Main", "Team A"]


def test_account_store_upsert_delete_and_csv_import(tmp_path: Path) -> None:
    write_working_config(tmp_path, account_count=1)
    accounts_file = tmp_path / "config" / "accounts.yaml"
    with CredentialVault(tmp_path / "data" / "vault.db", tmp_path / "data" / "secrets" / "vault.key") as vault:
        store = AccountStore(accounts_file, vault)
        assert len(store.list_accounts()) == 1

        new_account = AccountConfig(id="acc02", username="u2", tags=["Alt1"], role="alt")
        saved = store.upsert(new_account, None)
        assert saved.id == "acc02"
        assert len(store.list_accounts()) == 2
        with pytest.raises(AccountStoreError):
            store.upsert(AccountConfig(id="ACC02", username="x"), None)

        csv_text = "\n".join(
            [
                "id,display_name,username,password,tags,role,enabled,game_url,credential_ref",
                "acc03,CSV Three,csv3,secret3,TeamA|Alt2,alt,true,,",
                ",CSV Four,csv4,secret4,TeamA;Main,alt,yes,,",
                "acc01,Updated One,user1,newpass,Main|Solo,main,true,,",
                "bad id,Bad Row,bad,badpass,Alt,alt,true,,",
                ",Missing Pass,user5,,Solo,alt,1,http://127.0.0.1:8765/simulator,",
            ]
        )
        summary = store.import_csv(csv_text, default_game_url="http://127.0.0.1:8765/simulator")
        assert summary.imported == 3  # acc03, generated csv4, generated user5
        assert summary.updated == 1  # acc01
        assert summary.skipped == 1  # invalid id
        assert summary.credentials_saved == 3
        assert summary.errors and "id" in summary.errors[0]
        ids = {account.id for account in store.list_accounts()}
        assert {"acc01", "acc02", "acc03", "csv4", "user5"} <= ids
        assert "bad id" not in ids
        imported = store.get("acc03")
        assert imported is not None and imported.tags == ["TeamA", "Alt2"]
        assert store.get("csv4").tags == ["TeamA", "Main"]
        assert vault.exists("acc03") and vault.get("acc03").password == "secret3"
        assert vault.get("acc01").password == "newpass"
        assert not vault.exists("user5")  # no password was provided for user5
        exported = store.export_csv()
        assert "password" in exported and "secret3" not in exported and "newpass" not in exported

        text = accounts_file.read_text(encoding="utf-8")
        assert "secret3" not in text and "newpass" not in text
        assert "acc03" in text
        removed = store.delete("acc03")
        assert removed is not None and not vault.exists("acc03")
        assert len(store.reload()) == len(store.list_accounts())
