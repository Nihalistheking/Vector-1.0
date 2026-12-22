"""Keeps logins in your Mac's Keychain. No AI, log or settings file ever holds one."""
from __future__ import annotations

import json
import logging
import os

import Foundation as F
import Security as S

log = logging.getLogger("vector.keychain")
SERVICE = "Vector"
TRYING = bool(os.environ.get("VECTOR_DATA"))  # a test copy never touches your Keychain, so macOS never has to ask you about one


def _which(name: str) -> dict:
    return {S.kSecClass: S.kSecClassGenericPassword, S.kSecAttrService: SERVICE, S.kSecAttrAccount: name}


def save(name: str, secret: dict) -> bool:
    if TRYING:
        return False
    raw = json.dumps(secret).encode()
    data = F.NSData.dataWithBytes_length_(raw, len(raw))
    S.SecItemDelete(_which(name))
    status, _ = S.SecItemAdd({**_which(name), S.kSecValueData: data, S.kSecAttrLabel: f"Vector: {name}",
                              S.kSecAttrAccessible: S.kSecAttrAccessibleWhenUnlockedThisDeviceOnly}, None)
    if status:
        log.error("The Keychain wouldn't save it (%s)", status)
    return status == 0


def load(name: str) -> dict | None:
    if TRYING:
        return None
    status, data = S.SecItemCopyMatching({**_which(name), S.kSecReturnData: True, S.kSecMatchLimit: S.kSecMatchLimitOne}, None)
    return json.loads(bytes(data)) if status == 0 and data else None


def forget(name: str) -> None:
    if TRYING:
        return
    S.SecItemDelete(_which(name))
