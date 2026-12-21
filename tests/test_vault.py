from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from nightcamp.core.vault import Credential, CredentialVault, VaultError


def make_vault(tmp_path: Path, **kwargs) -> CredentialVault:
    return CredentialVault(tmp_path / "vault.db", tmp_path / "secrets" / "vault.key", **kwargs)


def test_set_get_list_delete_and_encrypted_at_rest(tmp_path: Path) -> None:
    with make_vault(tmp_path) as vault:
        credential = Credential(
            username="player-one",
            password="super-secret-password",
            twofa_note="backup codes are elsewhere",
        )
        vault.set("acc01", credential)
        assert vault.exists("acc01")
        assert vault.list_names() == ["acc01"]
        loaded = vault.get("acc01")
        assert loaded.username == "player-one"
        assert loaded.password == "super-secret-password"
        assert "super-secret-password" not in repr(loaded)

    raw = (tmp_path / "vault.db").read_bytes()
    assert b"super-secret-password" not in raw
    assert b"player-one" not in raw

    with make_vault(tmp_path) as vault:
        assert vault.delete("acc01") is True
        assert vault.delete("acc01") is False
        assert vault.list_names() == []
        with pytest.raises(VaultError):
            vault.get("acc01")


def test_env_key_does_not_create_key_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_key = Fernet.generate_key().decode()
    monkeypatch.setenv("NIGHTCAMP_VAULT_KEY", env_key)
    key_file = tmp_path / "secret" / "vault.key"
    with CredentialVault(tmp_path / "vault.db", key_file) as vault:
        vault.set("acc", Credential(username="u", password="p"))
        assert vault.get("acc").password == "p"
    assert not key_file.exists()


def test_wrong_key_and_tampering_are_detected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with make_vault(tmp_path) as vault:
        vault.set("acc", Credential(username="u", password="p"))

    monkeypatch.setenv("NIGHTCAMP_VAULT_KEY", Fernet.generate_key().decode())
    with CredentialVault(tmp_path / "vault.db", tmp_path / "secrets" / "vault.key") as vault:
        with pytest.raises(VaultError):
            vault.get("acc")

    monkeypatch.delenv("NIGHTCAMP_VAULT_KEY", raising=False)
    with sqlite3.connect(tmp_path / "vault.db") as conn:
        conn.execute("UPDATE credentials SET payload = ? WHERE name = ?", (b"not-a-valid-token", "acc"))
        conn.commit()
    with make_vault(tmp_path) as vault:
        with pytest.raises(VaultError):
            vault.get("acc")


def test_name_validation(tmp_path: Path) -> None:
    with make_vault(tmp_path) as vault:
        with pytest.raises(VaultError):
            vault.set("../escape", Credential(username="u", password="p"))
        with pytest.raises(VaultError):
            vault.get("bad name")

