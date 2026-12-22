"""Addresses: where this Naota is reached from outside, and where a code may be sent."""
import re
from typing import NamedTuple

CURRENT = "naota-gate"
FORMER = "naota-trong-chatgpt"  # the 1.x name; customers still have this address saved

_PUBLIC_HOST = re.compile(r"(?:[a-z0-9.-]{1,253}|\[[0-9a-f:.]{2,45}\])(?::\d{1,5})?", re.I | re.A)


def _clean_host(text) -> str:
    """`text` as a plain ASCII host[:port], '' when it is anything else."""
    host = re.sub(r"^https?://", "", str(text or "").strip(), flags=re.I).split("/", 1)[0]
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
    return host.lower() if _PUBLIC_HOST.fullmatch(host) else ""


def public_origin(request) -> str:
    """Scheme and host the outside world uses. The owner's own domain wins: it never changes with
    the way a request happened to come in, and saved connections depend on it."""
    import config
    import web_security

    own = _clean_host((config.read_settings().get("domain") or {}).get("custom"))
    if own:
        return "https://" + own
    head = request.headers
    seen = web_security.external_base(request.url.scheme, head.get("host", ""),
                                      head.get("x-forwarded-proto", ""), head.get("x-forwarded-host", ""))
    scheme, _, host = seen.partition("://")
    return ("https" if scheme == "https" else "http") + "://" + (_clean_host(host) or "localhost")


def door(origin: str, slug: str = CURRENT) -> str:
    return f"{origin}/ext/{slug}/mcp"


def slug_of(path: str) -> str:
    """Which of our two names an /ext/... path was called under, '' for neither."""
    pieces = path.split("/")
    return pieces[2] if len(pieces) > 2 and pieces[1] == "ext" and pieces[2] in (CURRENT, FORMER) else ""


# --- where a code may go

TRUSTED = ("chatgpt.com", "chat.openai.com", "claude.ai", "claude.com")
TRUSTED_FAMILIES = (".chatgpt.com", ".openai.com", ".claude.ai", ".claude.com", ".anthropic.com")
THIS_COMPUTER = ("localhost", "127.0.0.1", "[::1]")

ADDRESSES_MAX = 10
LENGTH_MAX = 1000
TOTAL_MAX = 3000

# One pattern for the whole address, no lenient parser: "@", "\\", "#", spaces and anything outside
# ASCII cannot match (re.A: otherwise "K" the Kelvin sign would count as a letter k), so there is no way to dress up a foreign host as a trusted one.
_BACK = re.compile(r"(https?)://([a-z0-9.-]+|\[::1\])(?::(\d{1,5}))?"
                   r"((?:[/?][a-z0-9._~:/?\[\]!$&'()*+,;=%-]*)?)", re.I | re.A)


class Back(NamedTuple):
    scheme: str
    host: str
    port: str
    rest: str

    @property
    def local(self) -> bool:
        return self.host in THIS_COMPUTER


def parse_back(uri):
    """The redirect address in pieces if a code may be sent there, else None."""
    match = _BACK.fullmatch(uri) if isinstance(uri, str) and len(uri) <= LENGTH_MAX else None
    if not match:
        return None
    back = Back(match[1].lower(), match[2].lower(), match[3] or "", match[4])
    if back.port and not 0 < int(back.port) < 65536:
        return None
    trusted = back.scheme == "https" and (back.host in TRUSTED or back.host.endswith(TRUSTED_FAMILIES))
    return back if back.local or trusted else None


def good_registration(uris) -> bool:
    return (isinstance(uris, list) and 0 < len(uris) <= ADDRESSES_MAX
            and all(parse_back(uri) for uri in uris) and sum(map(len, uris)) <= TOTAL_MAX)


def registered(asked, uris):
    """`asked` in pieces when it is one of the registered `uris` and still allowed, else None.

    An app on the owner's computer gets a different port each time (RFC 8252 7.3), so there the port
    does not count."""
    back = parse_back(asked)
    if not back or not isinstance(uris, list):
        return None
    if asked in uris:
        return back
    known = [parse_back(uri) for uri in uris] if back.local else []
    return back if any(k and k._replace(port="") == back._replace(port="") for k in known) else None
