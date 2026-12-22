"""Friend tools of zalo-extras (friend.py). Runs offline: the CLI process is replaced by a recorder.

    NAOTA_OS_DIR=../naota python tests/naota.zalo/test_zalo_friend.py

The plugin only hands the model capabilities; it never befriends anyone on its own. So this file checks that:

* each tool runs the right `friend ...` subcommand with the right words, and malformed ids, phones or names are
  stopped before anything reaches Zalo;
* success is read correctly: the CLI exits 0 even when Zalo refuses ("✗"), and may print "undefined" instead of
  JSON after a friend action that did go through ("✓");
* list answers are capped, "nothing sent yet" (Zalo code 112) is an empty list rather than an error;
* the public contract holds: tool names, permission levels, schemas, answer keys, and no automatic hook.
"""
from _paths import PACK  # noqa: E402 (importing _paths also puts NAOTA server/ on sys.path)
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import yaml  # noqa: E402

import zalo_cli  # noqa: E402

PLUGIN_DIR = PACK / "plugins" / "zalo-extras"
_spec = importlib.util.spec_from_file_location("zalo_extras_friend_under_test", PLUGIN_DIR / "friend.py")
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)

problems = []


def expect(label, condition, detail=""):
    print(("ok   " if condition else "FAIL ") + label + (f"  [{detail}]" if detail and not condition else ""))
    if not condition:
        problems.append(label)


ACCOUNT = {"id": "c1", "label": "Shop chính", "home": "/state/zalo-a"}
recorded = []


def cli_answers(rc=0, out="{}", err=""):
    """Every CLI call in the next scenario answers (rc, out, err)."""
    zalo_cli.AUTO_INSTALL = False
    zalo_cli.connections = lambda: [dict(ACCOUNT)]
    zalo_cli.check = lambda: None
    zalo_cli.shutil = type("FakeShutil", (), {"which": staticmethod(lambda n: "/usr/bin/npx" if n == "npx" else None)})
    zalo_cli.os = type("FakeOs", (), {"name": "posix", "environ": {}, "path": os.path})

    async def run(argv, home, timeout=120):
        recorded.append({"argv": list(argv), "home": home})
        return rc, out, err
    zalo_cli.run = run


def replying(payload):
    cli_answers(out=json.dumps(payload))


def invoke(handler, args):
    recorded.clear()
    return asyncio.run(handler(args, None))


def as_json(handler, args):
    return json.loads(invoke(handler, args))


def words():
    argv = recorded[-1]["argv"]
    return argv[argv.index("--json") + 1:]


# ---------------------------------------------------------------- looking people up
def test_find_user():
    replying({"uid": "8812345", "display_name": "Lan Anh", "avatar": "https://img/x.jpg"})
    out = as_json(F.find_user, {"query": "0912 345 678"})
    expect("phone query: `friend find` with spaces removed", words() == ["friend", "find", "0912345678"], words())
    expect("phone query answer", out["user_id"] == "8812345" and out["name"] == "Lan Anh"
           and out["avatar"] == "https://img/x.jpg", out)
    expect("find answer keys", set(out) == {"ok", "account", "query", "user_id", "name", "avatar"}, sorted(out))
    expect("runs in the account's session HOME", recorded[-1]["home"] == "/state/zalo-a")
    replying({"data": {"uid": "77", "zaloName": "shopxinh"}})
    out = as_json(F.find_user, {"query": "@shopxinh"})
    expect("username query: `friend find-username` without @, wrapped answer read",
           words() == ["friend", "find-username", "shopxinh"] and out["user_id"] == "77" and out["name"] == "shopxinh",
           (words(), out))
    cli_answers()
    out = invoke(F.find_user, {"query": "chị Lan ở nhóm spa"})
    expect("free-text name: no CLI call, points to zalo_group_members", out.startswith("ERROR")
           and "zalo_group_members" in out and not recorded, out)
    expect("empty query refused", invoke(F.find_user, {}).startswith("ERROR") and not recorded)
    replying({})
    out = invoke(F.find_user, {"query": "0900000000"})
    expect("no match: plain error, no invented id", out.startswith("ERROR") and "không có người dùng" in out, out)


def test_status():
    replying({"is_friend": 0, "is_requested": 0, "is_requesting": 1})
    out = as_json(F.friend_status, {"user_id": "8812345"})
    expect("status runs `friend request-status <id>`", words() == ["friend", "request-status", "8812345"], words())
    expect("status maps Zalo's two request flags the right way round", out["they_sent_request"] is True
           and out["i_sent_request"] is False and out["is_friend"] is False, out)
    expect("status answer keys", set(out) == {"ok", "account", "user_id", "is_friend", "i_sent_request",
                                              "they_sent_request", "raw"}, sorted(out))


def test_search_friends():
    replying([{"userId": "501", "displayName": "Lan Anh", "zaloName": "lananh"}, {"userId": "502", "displayName": "Lan Vy"}])
    out = as_json(F.search_friends, {"name": "Lan"})
    expect("`friend search <name>`", words() == ["friend", "search", "Lan"], words())
    expect("rows are {user_id, name}", out["count"] == 2 and out["friends"][0] == {"user_id": "501", "name": "Lan Anh"}, out)
    expect("search answer keys", set(out) == {"ok", "account", "name", "count", "friends", "truncated", "note"})
    replying([])
    out = as_json(F.search_friends, {"name": "Không ai"})
    expect("no friend matches: note points to zalo_find_user", out["count"] == 0 and "zalo_find_user" in out["note"])
    cli_answers()
    expect("one-letter name refused before the CLI", invoke(F.search_friends, {"name": "L"}).startswith("ERROR")
           and not recorded)
    replying([{"userId": str(600 + n), "displayName": f"Bạn {n}"} for n in range(80)])
    out = as_json(F.search_friends, {"name": "Bạn"})
    expect("long result is capped and flagged", len(out["friends"]) == F.LIST_CAP and out["truncated"]
           and out["count"] == 80)


def test_requests():
    replying({"recommItems": [
        {"dataInfo": {"userId": "701", "displayName": "Khách A", "recommType": 2, "recommInfo": {"message": "Chào shop"}}},
        {"dataInfo": {"userId": "702", "displayName": "Gợi ý B", "recommType": 1}}]})
    out = as_json(F.incoming_requests, {})
    expect("incoming: `friend recommendations`", words() == ["friend", "recommendations"], words())
    expect("incoming keeps real requests only (type 2) with their message",
           out["count"] == 1 and out["requests"] == [{"user_id": "701", "name": "Khách A", "message": "Chào shop"}], out)
    expect("incoming answer keys", set(out) == {"ok", "account", "count", "requests", "truncated"})

    replying({"8801001": {"displayName": "Anh C"}, "8801002": {"zaloName": "chi_d"}, "rác": {}})
    out = as_json(F.sent_requests, {})
    expect("sent: `friend sent-requests`", words() == ["friend", "sent-requests"], words())
    expect("sent: id taken from the map key; junk keys dropped",
           sorted(r["user_id"] for r in out["requests"]) == ["8801001", "8801002"] and out["count"] == 2, out)
    cli_answers(out="", err="  ● No sent friend requests")
    out = as_json(F.sent_requests, {})
    expect("nothing sent (code 112) is an empty list", out["ok"] and out["count"] == 0 and out["requests"] == [], out)
    cli_answers(out="", err="  ✗ network down")
    expect("other failures stay errors", invoke(F.sent_requests, {}).startswith("ERROR"))


def test_find_phones():
    replying({"84912345678": {"uid": "901", "display_name": "Chị E"}})
    out = as_json(F.find_phones, {"phones": ["0912 345 678", "0987.654.321", "0912345678"]})
    expect("phones cleaned and de-duplicated before the CLI",
           words() == ["friend", "find-phones", "0912345678", "0987654321"], words())
    expect("84... answer matches a 0... question; the rest go to not_found",
           [r["user_id"] for r in out["found"]] == ["901"] and out["found"][0]["phone"] == "84912345678"
           and out["not_found"] == ["0987654321"], out)
    expect("phones answer keys", set(out) == {"ok", "account", "found", "not_found"})
    cli_answers()
    out = invoke(F.find_phones, {"phones": [f"09{n:08d}" for n in range(F.PHONE_BATCH + 1)]})
    expect("over the per-call limit: refused, no CLI call", out.startswith("ERROR") and str(F.PHONE_BATCH) in out
           and not recorded, out)
    out = invoke(F.find_phones, {"phones": ["0912345678", "Lan Anh"]})
    expect("a non-phone entry is named and nothing runs", out.startswith("ERROR") and "Lan Anh" in out and not recorded)
    expect("empty list refused", invoke(F.find_phones, {"phones": []}).startswith("ERROR") and not recorded)
    replying({})
    invoke(F.find_phones, {"phones": "0912345678, 0987654321"})
    expect("a comma-separated string is accepted", words() == ["friend", "find-phones", "0912345678", "0987654321"])


# ---------------------------------------------------------------- actions
def test_actions():
    cli_answers(out='""')
    out = as_json(F.add_friend, {"user_id": "8812345", "message": "Chào chị, em bên shop"})
    expect("add: `friend add <id> -m <message>`", words() == ["friend", "add", "8812345", "-m", "Chào chị, em bên shop"])
    expect("add answer keys", out["ok"] and set(out) == {"ok", "account", "user_id", "message", "result"}, sorted(out))
    invoke(F.add_friend, {"user_id": "8812345"})
    expect("no message: no empty -m", words() == ["friend", "add", "8812345"], words())
    cli_answers(out="", err="  ✗ User 8812345 may have blocked you")
    out = invoke(F.add_friend, {"user_id": "8812345"})
    expect("✗ with exit 0 is an error with Zalo's reason", out.startswith("ERROR") and "blocked" in out, out)
    cli_answers(rc=None, out=None, err="quá 120 " + zalo_cli.TIMEOUT_MARK)
    out = invoke(F.add_friend, {"user_id": "8812345"})
    expect("timeout: outcome unknown, check zalo_friend_status first", out.startswith("ERROR") and "KHÔNG rõ" in out
           and "zalo_friend_status" in out, out)
    cli_answers()
    expect("message over 150 chars refused", invoke(F.add_friend, {"user_id": "8812345", "message": "x" * 151})
           .startswith("ERROR") and not recorded)

    for handler, command, label in ((F.accept_friend, "accept", "accept"), (F.reject_friend, "reject", "reject"),
                                    (F.undo_request, "undo-request", "undo")):
        cli_answers(out="undefined", err="  ✓ done for 8812345")
        out = as_json(handler, {"user_id": "8812345"})
        expect(f"{label}: `friend {command} <id>`; 'undefined' plus ✓ counts as done",
               words() == ["friend", command, "8812345"] and out["ok"], (words(), out))
        expect(f"{label} answer keys", set(out) == {"ok", "account", "user_id", "result"})
        cli_answers(out="", err="  ✓ half ✗ failed")
        expect(f"{label}: ✓ together with ✗ is still an error", invoke(handler, {"user_id": "8812345"}).startswith("ERROR"))

    for bad in ("", "abc", "../x", "12", "1" * 26):
        cli_answers()
        out = invoke(F.add_friend, {"user_id": bad})
        expect(f"malformed user_id {bad!r} stopped before Zalo", out.startswith("ERROR") and not recorded, out)


def test_aliases():
    replying({})
    out = as_json(F.set_alias, {"user_id": "8812345", "alias": "  Chị Lan   khách sỉ  "})
    expect("set alias: `friend alias <id> <name>` with spaces tidied",
           words() == ["friend", "alias", "8812345", "Chị Lan khách sỉ"] and out["alias"] == "Chị Lan khách sỉ", words())
    expect("set alias answer keys", set(out) == {"ok", "account", "user_id", "alias", "result", "note"})
    cli_answers(out="undefined", err="✓ Alias set")
    expect("set alias: 'undefined' plus ✓ is done", as_json(F.set_alias, {"user_id": "8812345", "alias": "Lan"})["ok"])
    cli_answers(out="", err="✗ Set alias failed: not friend")
    expect("set alias: ✗ is an error", invoke(F.set_alias, {"user_id": "8812345", "alias": "Lan"}).startswith("ERROR"))
    cli_answers()
    out = invoke(F.set_alias, {"user_id": "8812345", "alias": "   "})
    expect("blank alias refused, points to the remove tool", out.startswith("ERROR")
           and "zalo_remove_friend_alias" in out and not recorded, out)
    expect("alias over 60 chars refused", invoke(F.set_alias, {"user_id": "8812345", "alias": "x" * 61})
           .startswith("ERROR") and not recorded)
    expect("malformed id refused", invoke(F.set_alias, {"user_id": "abc", "alias": "Lan"}).startswith("ERROR")
           and not recorded)
    replying({})
    invoke(F.set_alias, {"user_id": "8812345", "alias": "-VIP-"})
    expect("an alias starting with '-' is not taken for a flag", words() == ["friend", "alias", "--", "8812345", "-VIP-"],
           words())

    replying({})
    out = as_json(F.remove_alias, {"user_id": "8812345"})
    expect("remove alias: `friend alias-remove <id>`", words() == ["friend", "alias-remove", "8812345"] and out["ok"])

    replying({"items": [{"userId": "8812345", "alias": "Chị Lan"}, {"userId": "x", "alias": "rác"}]})
    out = as_json(F.list_aliases, {"page": 2})
    expect("alias list: `friend alias-list -c 100 -p <page>`, junk ids dropped",
           words() == ["friend", "alias-list", "-c", "100", "-p", "2"]
           and out["aliases"] == [{"user_id": "8812345", "alias": "Chị Lan"}] and out["page"] == 2, (words(), out))
    expect("alias list answer keys", set(out) == {"ok", "account", "page", "count", "aliases", "truncated", "note"})
    replying([])
    for given in ("abc", 0, -3):
        out = as_json(F.list_aliases, {"page": given})
        expect(f"page {given!r} falls back to 1", out["page"] == 1 and words()[-1] == "1", (given, words()))


# ---------------------------------------------------------------- registration contract
def collect_tools(module):
    """Run `module.register` against a recorder and return the keyword sets it registered."""
    seen = []
    recorder = type("Recorder", (), {"register_tool": lambda _self, **kw: seen.append(kw)})()
    module.register(recorder)
    return seen


USER = {"user_id", "connection_id"}
EXPECTED = {
    "zalo_find_user": ("readonly", ["query"], {"query", "connection_id"}),
    "zalo_friend_status": ("readonly", ["user_id"], USER),
    "zalo_search_friends": ("readonly", ["name"], {"name", "connection_id"}),
    "zalo_friend_requests": ("readonly", None, {"connection_id"}),
    "zalo_sent_friend_requests": ("readonly", None, {"connection_id"}),
    "zalo_find_phones": ("readonly", ["phones"], {"phones", "connection_id"}),
    "zalo_friend_aliases": ("readonly", None, {"page", "connection_id"}),
    "zalo_add_friend": ("full", ["user_id"], USER | {"message"}),
    "zalo_accept_friend": ("full", ["user_id"], USER),
    "zalo_reject_friend": ("full", ["user_id"], USER),
    "zalo_undo_friend_request": ("full", ["user_id"], USER),
    "zalo_set_friend_alias": ("safe", ["user_id", "alias"], USER | {"alias"}),
    "zalo_remove_friend_alias": ("safe", ["user_id"], USER),
}


def test_registration():
    manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
    registered = collect_tools(F)
    tools = {t["name"]: t for t in registered}
    expect("thirteen friend tools, all listed in plugin.yaml", set(tools) == set(EXPECTED)
           and len(registered) == 13 and set(tools) <= set(manifest["tools"]), sorted(tools))
    for name, (level, required, props) in EXPECTED.items():
        schema = tools[name]["schema"]
        expect(f"{name}: level {level}, required {required}, same parameters", tools[name]["min_mode"] == level
               and schema["type"] == "object" and schema.get("required") == required
               and set(schema["properties"]) == props, (tools[name]["min_mode"], schema))
        expect(f"{name}: callable handler and readiness check", callable(tools[name]["handler"])
               and callable(tools[name]["check_fn"]))
    expect("phones is an array of strings, page an integer",
           tools["zalo_find_phones"]["schema"]["properties"]["phones"] == {
               "type": "array", "items": {"type": "string"},
               "description": tools["zalo_find_phones"]["schema"]["properties"]["phones"]["description"]}
           and tools["zalo_friend_aliases"]["schema"]["properties"]["page"]["type"] == "integer")
    expect("no automatic hook anywhere", manifest.get("hooks") == [] and not hasattr(F, "on_event"))


def test_text_hygiene():
    for path in (PLUGIN_DIR / "friend.py", PLUGIN_DIR / "plugin.yaml", Path(__file__)):
        expect(f"no em dash in {path.name}", chr(0x2014) not in path.read_text(encoding="utf-8"))


for case in (test_find_user, test_status, test_search_friends, test_requests, test_find_phones, test_actions,
             test_aliases, test_registration, test_text_hygiene):
    case()

if problems:
    print(f"\nFAIL - test_zalo_friend: {len(problems)} lỗi: " + ", ".join(problems))
    sys.exit(1)
print("\nOK - test_zalo_friend: tất cả pass")
