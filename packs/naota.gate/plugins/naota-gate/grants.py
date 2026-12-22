"""Life of a permission: open consent, one-time code, access and refresh tokens.

Plain functions over the book from store.py. The caller holds the lock, so each one is all or nothing.
Tokens and codes are filed under their SHA-256: finding one needs the real value, reading the file does
not give it away, and no comparison takes longer for a better guess.
"""
import base64
import hashlib
import hmac
import secrets

from . import passport

ACCESS_SECONDS = 3600
REFRESH_SECONDS = 30 * 24 * 3600
CODE_SECONDS = 5 * 60
CONSENT_SECONDS = 10 * 60

OPEN_CONSENTS_MAX = 30
CLIENTS_MAX = 300


def digest(text: str) -> str:
    # surrogatepass: broken Unicode sent on purpose must end as "unknown", not as a crash.
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _alive(row: dict, now: float) -> bool:
    until = row.get("het")
    return isinstance(until, (int, float)) and until > now


def _drop_expired(book: dict, now: float) -> None:
    for section in ("tokens", "yeu_cau", "ma"):
        book[section] = {key: row for key, row in book[section].items() if _alive(row, now)}


# --- consent

def open_consent(book, client, redirect_uri, state, challenge, session, now) -> str:
    _drop_expired(book, now)
    rows = book["yeu_cau"]
    for oldest in sorted(rows, key=lambda key: rows[key]["het"])[: max(0, len(rows) + 1 - OPEN_CONSENTS_MAX)]:
        del rows[oldest]
    consent = secrets.token_urlsafe(24)
    rows[consent] = {"id": consent, "client": client["id"], "ten": client.get("ten") or "",
                     "redirect_uri": redirect_uri, "state": state, "challenge": challenge,
                     "het": now + CONSENT_SECONDS, "phien": digest(session), "uris": client["redirect_uris"],
                     "tao": client.get("tao")}
    return consent


def close_consent(book, consent, session, now):
    """Take an open consent off the book. None when it is unknown, too old or from another browser."""
    row = book["yeu_cau"].get(consent)
    if not row or not _alive(row, now):
        return None
    if row.get("phien") not in (None, digest(session)):
        return None
    return book["yeu_cau"].pop(consent)


def allow(book, consent: dict, now) -> str:
    """The owner said yes: remember the app and make the one-time code."""
    client = consent["client"]
    row = book["clients"].setdefault(client, {
        "id": client, "ten": consent.get("ten") or "", "tao": consent.get("tao") or now,
        "redirect_uris": consent.get("uris") or [consent["redirect_uri"]]})
    row["duyet"] = now
    _forget_idle_clients(book, now)
    code = secrets.token_urlsafe(32)
    book["ma"][digest(code)] = {"client": client, "redirect_uri": consent["redirect_uri"],
                                "challenge": consent["challenge"], "het": now + CODE_SECONDS}
    return code


def _forget_idle_clients(book, now) -> None:
    """Claude makes a new id for each connection, so rows pile up over the years. Only ids that carry
    their own registration may go: such an app still works, even without its row."""
    rows = book["clients"]
    if len(rows) <= CLIENTS_MAX:
        return
    busy = {t.get("client") for t in book["tokens"].values() if _alive(t, now)}
    idle = [key for key in rows if passport.is_passport(key) and key not in busy and rows[key].get("duyet") != now]
    for key in sorted(idle, key=lambda key: rows[key].get("duyet") or 0)[: len(rows) - CLIENTS_MAX]:
        del rows[key]


# --- tokens

def _new_pair(book, client: str, family: str, now) -> dict:
    fresh = {"access": (secrets.token_urlsafe(32), ACCESS_SECONDS),
             "refresh": (secrets.token_urlsafe(32), REFRESH_SECONDS)}
    for kind, (token, seconds) in fresh.items():
        book["tokens"][digest(token)] = {"loai": kind, "client": client, "ho": family, "het": now + seconds}
    return {"access_token": fresh["access"][0], "token_type": "Bearer", "expires_in": ACCESS_SECONDS,
            "refresh_token": fresh["refresh"][0], "scope": "naota"}


def _proves(verifier: str, challenge) -> bool:
    """PKCE S256: the verifier hashes to the challenge from the start of the flow."""
    hashed = hashlib.sha256(verifier.encode("utf-8", "surrogatepass")).digest()
    return isinstance(challenge, str) and hmac.compare_digest(
        base64.urlsafe_b64encode(hashed).rstrip(b"="), challenge.encode("utf-8", "surrogatepass"))


def burn_code(book, code: str):
    """Whoever shows a code uses it up, right or wrong. Returns what it stood for."""
    return book["ma"].pop(digest(code), None)


def exchange(book, grant, client: str, verifier: str, redirect_uri, now):
    """Tokens for a burnt code, or None."""
    if (not grant or not _alive(grant, now) or grant.get("client") != client
            or redirect_uri not in (None, grant.get("redirect_uri")) or not _proves(verifier, grant.get("challenge"))):
        return None
    _drop_expired(book, now)
    return _new_pair(book, client, secrets.token_hex(8), now)


def renew(book, token: str, client: str, now):
    """A new pair for a refresh token, or None."""
    row = book["tokens"].get(digest(token))
    if not row or row.get("loai") != "refresh" or not _alive(row, now):
        return None
    if row.get("thu_hoi"):
        # Already used once, so two parties hold it. We cannot tell which is the thief: end both.
        _end_family(book, row)
        return None
    if row.get("client") != client:
        return None
    row["thu_hoi"] = True
    _drop_expired(book, now)
    return _new_pair(book, client, row.get("ho") or secrets.token_hex(8), now)


def _end_family(book, row: dict) -> None:
    row["thu_hoi"] = True
    for other in book["tokens"].values():
        if row.get("ho") and other.get("ho") == row["ho"]:
            other["thu_hoi"] = True


def end_connection(book, token: str) -> None:
    row = book["tokens"].get(digest(token))
    if row:
        _end_family(book, row)


def bearer_of(book, token: str, now):
    """The row of a usable access token, or None."""
    row = book["tokens"].get(digest(token))
    usable = row and row.get("loai") == "access" and not row.get("thu_hoi") and _alive(row, now)
    return row if usable else None


def living(book, now) -> dict:
    """Connections that can still renew themselves: family -> client id."""
    return {row.get("ho") or key: row.get("client") for key, row in book["tokens"].items()
            if row.get("loai") == "refresh" and not row.get("thu_hoi") and _alive(row, now)}


def forget_everything(book) -> int:
    count = len(book["clients"])
    for section in ("clients", "tokens", "yeu_cau", "ma"):
        book[section] = {}
    return count
