"""Notifications on your phone, for when Vector's page isn't on its screen.

Apple (or Google, for Android) passes them on, but can't read them: each one is locked with a key only your phone has. It's the open web push
standard, RFC 8291 for the lock and RFC 8292 for the signature that proves it came from this Mac.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import struct
import time
from collections.abc import Callable
from pathlib import Path
from threading import RLock, Thread
from urllib.parse import urlsplit

log = logging.getLogger("vector.phone")
SERVICES = re.compile(r"(?:[a-z0-9-]+\.)*(?:push\.apple\.com|push\.services\.mozilla\.com|notify\.windows\.com)|fcm\.googleapis\.com")  # and nowhere else, whatever a phone says
CONTACT = "mailto:vector@example.com"  # they ask for an address for whoever runs this. It's a made-up one, so yours never leaves this Mac
HOUR = 3600


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def raw(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def clean(sub) -> dict | None:
    """Where a phone says to send its notifications, if it's one of the real services and its keys make sense."""
    try:
        at, keys = urlsplit(sub["endpoint"]), sub["keys"]
        good = at.scheme == "https" and at.port in (None, 443) and "@" not in at.netloc and SERVICES.fullmatch(at.hostname or "") and len(sub["endpoint"]) < 1000
        if good and len(raw(keys["p256dh"])) == 65 and len(raw(keys["auth"])) == 16:
            return {"endpoint": sub["endpoint"], "p256dh": keys["p256dh"], "auth": keys["auth"]}
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return None


def lock(message: bytes, theirs: bytes, secret: bytes, salt: bytes = b"", once=None) -> bytes:
    """The message, readable only by the phone that `theirs` and `secret` belong to. A new key is made for every one."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    salt, once = salt or os.urandom(16), once or ec.generate_private_key(ec.SECP256R1())
    mine = point(once)
    shared = once.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
    key = HKDF(SHA256(), 32, secret, b"WebPush: info\0" + theirs + mine).derive(shared)
    make = lambda what, size: HKDF(SHA256(), size, salt, b"Content-Encoding: " + what + b"\0").derive(key)
    return salt + struct.pack("!IB", 4096, len(mine)) + mine + AESGCM(make(b"aes128gcm", 16)).encrypt(make(b"nonce", 12), message + b"\x02", None)


def point(key) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def short(text: str, most: int = 180) -> str:
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


class Push:
    TRIES, WAIT = 3, 4

    def __init__(self, file: Path, door, url: Callable[[], str] = lambda: "") -> None:
        self._file, self._door, self._url, self._lock = file, door, url, RLock()
        self._key, self._passes = None, {}

    @property
    def on(self) -> bool:
        return any(p.get("push") for p in self._door.phones)

    # Who this Mac is, to the services
    @property
    def key(self):
        """Made the first time it's needed, and kept in a file only you can read."""
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, load_pem_private_key
        with self._lock:
            if self._key is None:
                try:
                    self._key = load_pem_private_key(self._file.read_bytes(), None)
                except (OSError, ValueError):
                    self._key = ec.generate_private_key(ec.SECP256R1())
                    self._file.parent.mkdir(parents=True, exist_ok=True)
                    with open(os.open(self._file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                        f.write(self._key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            return self._key

    @property
    def public(self) -> str:
        return b64(point(self.key))

    def _pass(self, service: str) -> str:
        """A signed note saying who's sending. Apple wants the same one used for at least an hour, and it can't last more than a day."""
        import jwt
        with self._lock:
            made, signed = self._passes.get(service, (0, ""))
            if time.time() - made > 10 * HOUR:
                signed = jwt.encode({"aud": service, "exp": int(time.time()) + 20 * HOUR, "sub": CONTACT}, self.key, algorithm="ES256")
                self._passes[service] = (time.time(), signed)
        return f"vapid t={signed}, k={self.public}"

    # Sending
    def send(self, text: str, title: str = "Vector", keep: int = 12 * HOUR, topic: str = "") -> None:
        """To every phone that has them on. It's off your hands at once, and tries again if the internet hiccups."""
        note = {"title": title, "body": short(text), **({"tag": topic} if topic else {})}
        if url := self._url():  # newer iPhones can show this kind by themselves, even if the page's helper has been put to sleep
            note["navigate"] = url
        message = json.dumps({**({"web_push": 8030} if url else {}), "notification": note}, ensure_ascii=False).encode()
        for phone in self._door.phones:
            if sub := phone.get("push"):
                Thread(target=self._deliver, args=(phone["key"], sub, message, keep, topic), name="push", daemon=True).start()

    def _deliver(self, who: str, sub: dict, message: bytes, keep: int, topic: str) -> bool:
        import httpx
        at = urlsplit(sub["endpoint"])
        for turn in range(self.TRIES):
            try:
                head = {"TTL": str(keep), "Urgency": "high", "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "Authorization": self._pass(f"https://{at.netloc}"), **({"Topic": topic} if topic else {})}
                r = httpx.post(sub["endpoint"], content=lock(message, raw(sub["p256dh"]), raw(sub["auth"])), headers=head, timeout=15)
                if r.status_code < 300:
                    return True
                log.warning("A notification wasn't taken: %s %s", r.status_code, r.text[:120])
                if r.status_code in (404, 410):  # you turned them off, or deleted Vector from your phone
                    self._door.set_push(who, None)
                if r.status_code not in (429, 500, 502, 503):
                    return False
            except httpx.HTTPError as e:
                log.warning("Couldn't send a notification: %s", type(e).__name__)
            time.sleep(self.WAIT * (turn + 1))
        return False
