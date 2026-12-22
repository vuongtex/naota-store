"""Name rules for MCP tools, shared by two checkers.

`kiem-tra.py` applies them to the tool names a connector template DECLARES in `tool_meta`.
`soi-ban-moi.py` applies them to the names the newest release of an MCP ACTUALLY lists.
Both must judge a name the same way, so the word lists live here once.

Public names (other tools import them, keep them stable):
    TIEN   patterns for tools that can spend or move money
    PHA    patterns for tools that destroy data or act on the outside world
    THA    exact names that contain one of those words yet only read
    _khop  khop(name, patterns) -> True when the name is caught
"""
import re


def _word(stem: str) -> str:
    """Pattern for a short word that only counts when it stands alone in the name.

    `run` must catch `run_script` and `bulk-run`, but not `runtime` or `truncate`. A plain `\\b`
    would not do, because Python treats `_` as part of a word, so `\\brun\\b` misses `run_script`.
    Names are lower-cased before matching, so letters and digits are the only word characters.
    """
    return r"(?<![a-z0-9])" + stem + r"(?![a-z0-9])"


# Money. A tool whose name matches here must sit in the `danger` group, with no way out:
# leaving it in `write` would let the "draft" permission level spend the user's money.
TIEN = [
    _word("pay"), r"payment", r"purchase", _word("buy"), r"checkout",
    r"charge", r"refund", r"billing", r"invoice",
    r"subscribe", r"renew",
    r"transfer",
]

# Harm that may not be undoable, or an effect outside the user's own data. How bad it is
# depends on the service (deleting a note line is mild, deleting a DNS record takes a site
# down), and only the pack author knows which. So the default is to block, and the author
# lifts the block by naming the tool in the template's `ghi_da_can_nhac` list, where a
# reviewer can see the decision.
#
# The list is wide on purpose. A false alarm costs the author one line; a miss costs the
# user data or money.
PHA = [
    # removing things
    r"delete", r"remove", r"erase", r"wipe", r"purge", _word("drop"), r"destroy",
    # starting or changing running things
    _word("run"), r"execute", r"trigger", r"deploy", r"migrate",
    r"restart", r"reboot", r"reset", r"restore", r"rotate", r"revoke", r"cancel",
    # speaking for the user
    r"send", _word("post"), r"publish", r"broadcast",
    # orders
    _word("order"),
]

# Read-only names that would otherwise be caught. Each one is listed by hand: turning this
# into a pattern would open the fence for every future name that happens to fit it.
THA = {
    # orders, invoices, payments
    "get_order", "list_orders", "search_orders",
    "get_invoice", "list_invoices",
    "get_payment", "list_payments",
    "get_transfer", "list_transfers",
    "get_subscription", "list_subscriptions",
    # runs and deployments
    "get_execution", "list_executions", "search_executions",
    "get_deployment", "list_deployments",
    # posts
    "get_post", "list_posts", "search_posts",
    # KiotViet: sales invoices are the revenue source and these only issue GET requests
    # (kiotviet-mcp, tools/invoices.ts).
    "kiotviet_invoices_list", "kiotviet_invoices_get_by_id", "kiotviet_invoices_get_by_code",
    # Sapo: reading the refund slips of one order, GET only (sapo-omni-mcp,
    # tools/orders/refunds.ts).
    "list_refunds",
}


def khop(name, patterns) -> bool:
    """True when `name` matches any of `patterns` and is not a known read-only name.

    Glob-like entries (`*`, `?`) are wildcard rules from `call_rules`, not tool names, so they
    never count as a hit."""
    low = str(name or "").lower()
    if low in THA or any(ch in low for ch in "*?"):
        return False
    for pat in patterns:
        if re.search(pat, low):
            return True
    return False


# Old name, still imported by kiem-tra.py and soi-ban-moi.py.
_khop = khop
