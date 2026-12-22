"""A client id that carries its own registration.

Anyone on the Internet may register. Writing each of them down would let strangers fill the disk or
push the owner's app off the list, so the id itself holds the details, signed so nobody can alter them.
"""
import base64
import binascii
import hashlib
import hmac
import json
import secrets
import unicodedata

MARK = "ng1"
NAME_MAX = 80
_SEAL_BYTES = 18
_ID_MAX = 6000


def tidy_name(value) -> str:
    """The app's name without line breaks, invisible or text-reversing characters."""
    if not isinstance(value, str):
        return ""
    visible = (" " if unicodedata.category(c)[0] in "CZ" else c for c in value[: NAME_MAX * 4])
    return " ".join("".join(visible).split())[:NAME_MAX].strip()


def is_passport(client_id: str) -> bool:
    return client_id.startswith(MARK + ".")


def _pack(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unpack(text: str) -> bytes:
    return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)


def _seal(key: bytes, body: str) -> bytes:
    return hmac.new(key, f"{MARK}.{body}".encode("ascii"), hashlib.sha256).digest()[:_SEAL_BYTES]


def issue(key: bytes, name: str, redirect_uris: list, now: float) -> str:
    facts = [secrets.token_urlsafe(6), int(now), name, redirect_uris]
    body = _pack(json.dumps(facts, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return f"{MARK}.{body}.{_pack(_seal(key, body))}"


def read(key: bytes, client_id: str):
    """The registration inside `client_id` as a client row, or None when we did not sign it."""
    pieces = client_id.split(".")
    if len(client_id) > _ID_MAX or not client_id.isascii() or len(pieces) != 3 or pieces[0] != MARK:
        return None
    try:
        if not hmac.compare_digest(_unpack(pieces[2]), _seal(key, pieces[1])):
            return None
        _, issued, name, redirect_uris = json.loads(_unpack(pieces[1]))
    except (binascii.Error, ValueError):
        return None
    return {"id": client_id, "ten": name, "redirect_uris": redirect_uris, "tao": float(issued)}
