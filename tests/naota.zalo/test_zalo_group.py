"""Group tools of zalo-extras (group.py): tagging, members, notes, reminders, polls. Runs offline.

    NAOTA_OS_DIR=../naota python tests/naota.zalo/test_zalo_group.py

The CLI process is replaced by a recorder, so every scenario sees the exact argv the plugin would have run and can
script what the CLI answers. What matters most, because none of it can be taken back once it reaches a group:

* the right person is tagged, and an ambiguous or unknown name makes the tool ask instead of guess;
* mention offsets are UTF-16 code units (an emoji is two), as Zalo reads them;
* reminder time is converted from Naota's timezone to the machine clock the CLI uses;
* a "✗" from the CLI (which still exits 0) is an error, and a timeout on a write is reported as an unknown outcome;
* the public contract (tool names, levels, schemas, answer keys) stays as NAOTA core and skills expect.
"""
from _paths import PACK  # noqa: E402 (importing _paths also puts NAOTA server/ on sys.path)
from datetime import datetime, timedelta, timezone
import asyncio
import importlib.util
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import yaml  # noqa: E402

import zalo_cli  # noqa: E402

PLUGIN_DIR = PACK / "plugins" / "zalo-extras"
_spec = importlib.util.spec_from_file_location("zalo_extras_group_under_test", PLUGIN_DIR / "group.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

problems = []


def expect(label, condition, detail=""):
    print(("ok   " if condition else "FAIL ") + label + (f"  [{detail}]" if detail and not condition else ""))
    if not condition:
        problems.append(label)


ONE_ACCOUNT = [{"id": "c1", "label": "Shop chính", "home": "/state/zalo-a"}]
TWO_ACCOUNTS = ONE_ACCOUNT + [{"id": "c2", "label": "Shop phụ", "home": "/state/zalo-b"}]
RED = chr(27) + "[31m"
RESET = chr(27) + "[39m"


class FakeCli:
    """Stands in for the real subprocess. `answers` are consumed in order; after that every call gets `{}`."""

    def __init__(self):
        self.calls = []
        self.answers = []

    def install(self, accounts=ONE_ACCOUNT, speakers=(), answers=()):
        zalo_cli.AUTO_INSTALL = False
        zalo_cli.connections = lambda: list(accounts)
        zalo_cli.check = lambda: None
        zalo_cli.shutil = type("FakeShutil", (), {"which": staticmethod(lambda n: "/usr/bin/npx" if n == "npx" else None)})
        zalo_cli.os = type("FakeOs", (), {"name": "posix", "environ": {}, "path": os.path})
        G.inbox_speakers = lambda conn, thread: [dict(p) for p in speakers]
        self.answers = list(answers)
        self.calls = []

        async def run(argv, home, timeout=120):
            self.calls.append({"argv": list(argv), "home": home})
            if self.answers:
                return self.answers.pop(0)
            return 0, "{}", ""
        zalo_cli.run = run

    def tail(self, index=-1):
        """The CLI words after `--json` for call `index`."""
        argv = self.calls[index]["argv"]
        return argv[argv.index("--json") + 1:]


cli = FakeCli()


def good(payload):
    return 0, json.dumps(payload), ""


def refused(text):
    return 0, "", f"{RED}  ✗ {text}{RESET}"


def invoke(handler, args):
    cli.calls = []
    return asyncio.run(handler(args, None))


def person(uid, name):
    return dict(uid=uid, name=name, source="hop_thu")


SPEAKERS = [person("1001", "Minh Tâm"), person("1002", "Lan Anh"), person("1003", "Hùng"), person("1004", "Tâm Nguyễn")]
GROUP_INFO = {"gridInfoMap": {"g1": {"memberIds": ["1001_0", "2001_0", "2002_0"],
                                     "currentMems": [{"id": "2001", "dName": "Bảo Trân"}]}}}
PROFILES = {"profiles": {"2002": {"displayName": "Đức Thắng", "zaloName": "thang"}}}


# ---------------------------------------------------------------- name helpers
def test_name_helpers():
    expect("fold_name drops accents, case, spaces and @", G.fold_name("@Minh Tâm") == "minhtam"
           and G.fold_name("Đặng  Văn") == "dangvan" and G.fold_name(None) == "")
    expect("bare_uid strips Zalo's version suffix only", G.bare_uid("123_0") == "123" and G.bare_uid(" 77 ") == "77"
           and G.bare_uid("ab_1") == "ab_1" and G.bare_uid(None) == "")
    expect("js_length counts UTF-16 units: emoji is 2", G.js_length("x🎉y") == 4 and G.js_length("Tâm") == 3)
    uids = lambda q: sorted(p["uid"] for p in G.match_people(q, SPEAKERS))  # noqa: E731
    expect("match ignores accents and case", uids("MINHTAM") == ["1001"])
    expect("an exact match beats partial ones", uids("hung") == ["1003"])
    expect("a partial name matching two people returns both (so the tool can ask)", uids("tam") == ["1001", "1004"])
    expect("nothing found, or an empty query, gives []", uids("nobody") == [] and uids("@") == [])


# ---------------------------------------------------------------- composing the tagged text
MINH = {"uid": "1001", "display": "Minh Tâm", "typed": ["minhtam", "Minh Tâm"]}
LAN = {"uid": "1002", "display": "Lan Anh", "typed": ["lan", "Lan Anh"]}


def covered(text, mark):
    return text[mark["pos"]:mark["pos"] + mark["len"]]


def test_compose():
    text, marks = G.compose_tagged_text("@minhtam 9h họp nhé", [MINH])
    expect("typed @name is replaced by the real name at offset 0", text == "@Minh Tâm 9h họp nhé"
           and marks == [{"uid": "1001", "pos": 0, "len": 9, "display": "Minh Tâm"}], (text, marks))

    text, marks = G.compose_tagged_text("Gửi @lan rồi báo @MINH TÂM nhé", [MINH, LAN])
    expect("two tags come out in text order with exact spans", [m["uid"] for m in marks] == ["1002", "1001"]
           and covered(text, marks[0]) == "@Lan Anh" and covered(text, marks[1]) == "@Minh Tâm", (text, marks))

    text, marks = G.compose_tagged_text("9h họp nhé", [MINH])
    expect("a target missing from the text is put first", text == "@Minh Tâm 9h họp nhé" and marks[0]["pos"] == 0)

    prefix = "🎉 mừng "
    text, marks = G.compose_tagged_text(prefix + "@minhtam nhé", [MINH])
    expect("CANARY: offsets after an emoji are UTF-16 based", marks[0]["pos"] == G.js_length(prefix)
           and marks[0]["pos"] == len(prefix) + 1, marks)

    text, marks = G.compose_tagged_text("@Hoai ơi", [{"uid": "9", "display": "Hoa", "typed": ["Hoa"]}])
    expect("CANARY: '@Hoa' does not eat the start of '@Hoai'", text == "@Hoa @Hoai ơi" and marks[0]["pos"] == 0, text)

    text, marks = G.compose_tagged_text("@all ơi cả nhà", [{"uid": G.EVERYONE_UID, "display": "All", "typed": ["All"]}])
    expect("@All uses uid -1", text == "@All ơi cả nhà" and marks[0]["uid"] == "-1" and marks[0]["len"] == 4, marks)

    text, marks = G.compose_tagged_text("@minhtam rồi @minhtam", [MINH])
    expect("one target is tagged once even if written twice", len(marks) == 1 and marks[0]["pos"] == 0)


# ---------------------------------------------------------------- deciding who to tag
def pin(names):
    return asyncio.run(G.pin_down_targets(ONE_ACCOUNT[0], "g1", names))


def test_pin_down():
    cli.install(speakers=SPEAKERS)
    got, why = pin([{"name": "minhtam", "uid": ""}])
    expect("a unique inbox name resolves without any CLI call", not why and got[0]["uid"] == "1001" and cli.calls == [])
    got, why = pin([{"name": "tâm", "uid": ""}])
    expect("CANARY: two matches means ask back, tag nobody", got == [] and "Minh Tâm" in why and "Tâm Nguyễn" in why
           and "KHÔNG đoán" in why and "không rút lại" in why, why)
    got, why = pin([{"name": "", "uid": "5555"}])
    expect("a given uid is used as is", not why and got[0]["uid"] == "5555" and got[0]["display"] == "5555", got)
    got, _ = pin([{"name": "Minh Tâm", "uid": ""}, {"name": "minhtam", "uid": ""}])
    expect("the same person asked twice is tagged once", len(got) == 1)

    cli.install(speakers=SPEAKERS, answers=[good(GROUP_INFO), good(PROFILES)])
    got, why = pin([{"name": "bao tran", "uid": ""}])
    expect("an unknown inbox name falls back to Zalo's member list", not why and got[0]["uid"] == "2001", (got, why))
    expect("Zalo is asked `group info <id>` then `members-info` for nameless ids",
           cli.tail(0) == ["group", "info", "g1"] and cli.tail(1) == ["group", "members-info", "1001", "2002"],
           [c["argv"] for c in cli.calls])
    expect("every call runs in the account's session HOME", {c["home"] for c in cli.calls} == {"/state/zalo-a"})

    cli.install(speakers=SPEAKERS, answers=[good(GROUP_INFO), good(PROFILES)])
    got, why = pin([{"name": "thang", "uid": ""}])
    expect("someone who never wrote is found through members-info", not why and got[0]["uid"] == "2002"
           and got[0]["display"] == "Đức Thắng", got)

    cli.install(speakers=SPEAKERS, answers=[good(GROUP_INFO), good(PROFILES)])
    got, why = pin([{"name": "ngoc anh", "uid": ""}])
    expect("nobody found: error names a few members and zalo_group_members", got == []
           and "zalo_group_members" in why and "Minh Tâm" in why, why)

    cli.install(answers=[refused("Group not found")])
    got, why = pin([{"name": "ai đó", "uid": ""}])
    expect("inbox empty and Zalo failing: say both and suggest a uid", got == [] and "Group not found" in why
           and "uid" in why, why)


# ---------------------------------------------------------------- zalo_send_mention
SENT = good({"message": {"msgId": "777"}})


def test_send_mention():
    cli.install(speakers=SPEAKERS, answers=[SENT])
    answer = json.loads(invoke(G.send_mention, {"thread_id": "g1", "text": "@minhtam 9h họp nhé", "mentions": ["minhtam"]}))
    expect("answer carries text, mentions and message id", answer["ok"] and answer["text"] == "@Minh Tâm 9h họp nhé"
           and answer["mentions"] == [{"uid": "1001", "name": "Minh Tâm", "pos": 0, "len": 9}]
           and answer["message_id"] == "777", answer)
    expect("answer keys are the documented ones", set(answer) == {"ok", "thread_id", "account", "text", "mentions",
                                                                   "message_id"}, sorted(answer))
    expect("CLI: msg send <group> <text> -t 1 --mention pos:uid:len",
           cli.tail() == ["msg", "send", "g1", "@Minh Tâm 9h họp nhé", "-t", "1", "--mention", "0:1001:9"], cli.tail())
    expect("sent from the account's HOME", cli.calls[-1]["home"] == "/state/zalo-a")

    cli.install(speakers=SPEAKERS, answers=[SENT])
    invoke(G.send_mention, {"thread_id": "g1", "text": "- nhờ @Hùng nhé", "mentions": [{"name": "Hùng", "uid": "1003"}]})
    expect("CANARY: text starting with '-' goes after `--`, flags first",
           cli.tail() == ["msg", "send", "-t", "1", "--mention", "6:1003:5", "--", "g1", "- nhờ @Hùng nhé"], cli.tail())

    cli.install(speakers=SPEAKERS, answers=[SENT])
    invoke(G.send_mention, {"thread_id": "g1", "text": "chào cả nhà", "mention_all": True})
    expect("mention_all tags uid -1", cli.tail()[-1].split(":")[1] == "-1", cli.tail())

    cli.install(speakers=SPEAKERS)
    out = invoke(G.send_mention, {"thread_id": "g1", "text": "hi", "mentions": ["tâm"]})
    expect("CANARY: an ambiguous name sends nothing", out.startswith("ERROR") and "khớp 2 người" in out
           and cli.calls == [], out)
    for args, label in (({"thread_id": "g1", "text": "hi"}, "nobody to tag"),
                        ({"text": "hi", "mentions": ["minhtam"]}, "no thread_id"),
                        ({"thread_id": "g1", "mentions": ["minhtam"]}, "no text"),
                        ({"thread_id": "g1", "text": "x" * 2001, "mentions": ["minhtam"]}, "text too long"),
                        ({"thread_id": "g1", "text": "hi", "mentions": [str(n) for n in range(1000, 1030)]},
                         "too many tags")):
        out = invoke(G.send_mention, args)
        expect(f"refused before the CLI: {label}", out.startswith("ERROR") and cli.calls == [], out)
    expect("missing thread_id points to zalo_search_threads",
           "zalo_search_threads" in invoke(G.send_mention, {"text": "hi", "mentions": ["x"]}))

    cli.install(accounts=TWO_ACCOUNTS, speakers=SPEAKERS)
    out = invoke(G.send_mention, {"thread_id": "g1", "text": "hi", "mentions": ["minhtam"]})
    expect("CANARY: two accounts and no connection_id: refuse", out.startswith("ERROR") and "connection_id" in out
           and "Shop phụ" in out and cli.calls == [], out)
    cli.install(accounts=TWO_ACCOUNTS, speakers=SPEAKERS, answers=[SENT])
    out = json.loads(invoke(G.send_mention, {"thread_id": "g1", "text": "hi", "mentions": ["minhtam"],
                                             "connection_id": "c2"}))
    expect("connection_id picks the second account", out["account"] == "Shop phụ"
           and cli.calls[-1]["home"] == "/state/zalo-b")

    cli.install(speakers=SPEAKERS, answers=[refused("Send failed: bạn không còn trong nhóm")])
    out = invoke(G.send_mention, {"thread_id": "g1", "text": "hi", "mentions": ["minhtam"]})
    expect("CANARY: exit 0 with ✗ is an error, not 'sent'", out.startswith("ERROR") and "không còn trong nhóm" in out, out)


# ---------------------------------------------------------------- notes
BOARD = {"groupId": "g1", "type": "all", "pages": 1, "truncated": False, "items": [
    {"id": "n7", "type": "note", "text": "THÔNG TIN DỊCH VỤ\nGiao hàng: thứ Ba", "pinned": None, "creatorId": "1001",
     "editorId": "2002", "createTime": 1761510000000, "editTime": 1761560000000, "raw": {"x": 1}},
    {"id": "p1", "type": "pin", "text": "hẹn 9h", "pinned": True, "creatorId": "1001", "editorId": "1001",
     "createTime": 1761410000000, "editTime": 1761410000000, "raw": {}},
]}


def test_create_note():
    cli.install(answers=[good({"topicId": "n42"})])
    out = json.loads(invoke(G.create_note, {"group_id": "g1", "title": "Họp thứ Hai 9h", "pin": True}))
    expect("note created: id, pinned flag, argv", out["note_id"] == "n42" and out["pinned"] is True
           and cli.tail() == ["group", "note-create", "g1", "Họp thứ Hai 9h", "--pin"], (out, cli.tail()))
    expect("note answer keys", set(out) == {"ok", "group_id", "account", "title", "pinned", "note_id", "result"})
    cli.install()
    invoke(G.create_note, {"group_id": "g1", "title": "- việc cần làm"})
    expect("note text starting with '-' goes after `--`",
           cli.tail() == ["group", "note-create", "--", "g1", "- việc cần làm"], cli.tail())
    cli.install()
    for args in ({"group_id": "g1"}, {"title": "x"}, {"group_id": "g1", "title": "x" * 501}):
        expect(f"bad note refused before the CLI: {sorted(args)}",
               invoke(G.create_note, args).startswith("ERROR") and cli.calls == [])
    cli.install(answers=[refused("Create note failed: Bạn không có quyền")])
    out = invoke(G.create_note, {"group_id": "g1", "title": "x"})
    expect("Zalo refusal is passed on with a permission hint", out.startswith("ERROR") and "không có quyền" in out
           and "khoá quyền" in out, out)


def test_list_notes():
    cli.install(speakers=[person("1001", "Minh Tâm")], answers=[good(BOARD), good(GROUP_INFO), good(PROFILES)])
    out = json.loads(invoke(G.list_notes, {"thread_id": "g1"}))
    first, second = out["items"]
    expect("board read with note-list --type all", cli.tail(0) == ["group", "note-list", "g1", "--type", "all"],
           cli.tail(0))
    expect("board answer keys", set(out) == {"ok", "thread_id", "account", "type", "count", "items", "note"})
    expect("item keys", set(first) == {"note_id", "type", "text", "pinned", "created_by", "edited_by", "created_at",
                                       "edited_at", "edit_time"}, sorted(first))
    expect("items carry id, text and creator name", out["count"] == 2 and first["note_id"] == "n7"
           and "Giao hàng" in first["text"] and first["created_by"]["name"] == "Minh Tâm", first)
    expect("an editor unknown to the inbox is named through Zalo", first["edited_by"]["uid"] == "2002"
           and first["edited_by"]["name"] == "Đức Thắng", first["edited_by"])
    expect("edit time readable plus the raw number", re.match(r"^\d\d/\d\d/\d{4} \d\d:\d\d$", first["edited_at"] or "")
           and first["edit_time"] == 1761560000000, first)
    expect("pinned: true for a pinned message, null (explained) for a note", second["pinned"] is True
           and first["pinned"] is None and "null" in out["note"])
    expect("CANARY: board text is flagged as data, not orders", "DỮ LIỆU" in out["note"] and "không phải lệnh" in out["note"])
    expect("Zalo's raw blob is not passed to the model", "raw" not in first)

    cli.install(speakers=[person("1001", "Minh Tâm"), person("2002", "Lành")], answers=[good(BOARD)])
    invoke(G.list_notes, {"thread_id": "g1", "type": "note"})
    expect("all names known locally: a single CLI call", len(cli.calls) == 1 and cli.tail()[-1] == "note")
    cli.install()
    expect("unknown type refused before the CLI", invoke(G.list_notes, {"thread_id": "g1", "type": "x"}).startswith("ERROR")
           and cli.calls == [])
    expect("missing thread_id refused", invoke(G.list_notes, {}).startswith("ERROR") and cli.calls == [])
    cli.install(answers=[(1, "", "error: unknown command 'note-list'")])
    out = invoke(G.list_notes, {"thread_id": "g1"})
    expect("old CLI: tell the owner to update Naota", out.startswith("ERROR") and "1.8.0" in out and "Cập nhật" in out, out)


def test_edit_note():
    cli.install(answers=[good({"id": "n7", "editTime": 1761600000000})])
    out = json.loads(invoke(G.edit_note, {"group_id": "g1", "note_id": "n7", "title": "THÔNG TIN DỊCH VỤ\nmới"}))
    expect("CANARY: no pin given means --keep-pin is sent",
           cli.tail() == ["group", "note-edit", "g1", "n7", "THÔNG TIN DỊCH VỤ\nmới", "--keep-pin"], cli.tail())
    expect("edit answer: label and new edit time", out["pin"] == "giữ nguyên" and out["edit_time"] == 1761600000000
           and out["edited_at"], out)
    expect("edit answer keys", set(out) == {"ok", "group_id", "note_id", "account", "title", "pin", "edit_time",
                                            "edited_at"})
    for value, flag, label in ((True, "--pin", "đã ghim"), (False, "--unpin", "đã gỡ ghim"), ("", "--keep-pin", "giữ nguyên")):
        cli.install()
        out = json.loads(invoke(G.edit_note, {"group_id": "g1", "note_id": "n7", "title": "x", "pin": value}))
        expect(f"pin={value!r} sends {flag}", cli.tail()[-1] == flag and out["pin"] == label, cli.tail())
    cli.install()
    invoke(G.edit_note, {"group_id": "g1", "note_id": "n7", "title": "- gạch đầu dòng"})
    expect("text starting with '-': flag, `--`, then positionals",
           cli.tail() == ["group", "note-edit", "--keep-pin", "--", "g1", "n7", "- gạch đầu dòng"], cli.tail())
    cli.install()
    expect("missing note_id points to zalo_list_notes",
           "zalo_list_notes" in invoke(G.edit_note, {"group_id": "g1", "title": "x"}) and cli.calls == [])
    expect("title over 500 refused", invoke(G.edit_note, {"group_id": "g1", "note_id": "n7", "title": "x" * 501})
           .startswith("ERROR") and cli.calls == [])
    cli.install(answers=[(1, "", "error: unknown option '--keep-pin'")])
    out = invoke(G.edit_note, {"group_id": "g1", "note_id": "n7", "title": "x"})
    expect("CANARY: old CLI refuses --keep-pin; nothing changed is said", out.startswith("ERROR")
           and "chưa bị thay đổi" in out, out)
    cli.install(answers=[refused("Edit note failed: Bạn không có quyền")])
    out = invoke(G.edit_note, {"group_id": "g1", "note_id": "n7", "title": "x"})
    expect("no permission: hint about group admins", "không có quyền" in out and "trưởng/phó" in out, out)


# ---------------------------------------------------------------- reminders
def test_reminders():
    import localefmt
    vietnam = timezone(timedelta(hours=7))
    saved = localefmt.now
    localefmt.now = lambda: datetime.now(vietnam)
    try:
        when = (datetime.now(vietnam) + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0)
        said = when.strftime("%Y-%m-%d %H:%M")
        machine = when.astimezone().strftime("%Y-%m-%d %H:%M")
        got, why = G.to_machine_clock(said)
        expect("CANARY: 9:00 in Naota's zone becomes the machine-clock time", got == machine and not why, (got, machine))
        expect("a 'T' separator is accepted", G.to_machine_clock(when.strftime("%Y-%m-%dT%H:%M"))[0] == machine)
        got, why = G.to_machine_clock("2000-01-01 09:00")
        expect("a past time is refused", got is None and "đã trôi qua" in why, why)
        for bad in (None, "", "sáng mai", "2026-10-02", "2026-14-33 26:70"):
            expect(f"malformed time refused: {bad!r}", G.to_machine_clock(bad)[0] is None)

        cli.install(answers=[good({"reminderId": "r9"})])
        out = json.loads(invoke(G.create_reminder, {"thread_id": "g1", "title": "Nộp báo cáo", "time": said,
                                                    "repeat": "weekly", "emoji": "📌"}))
        words = cli.tail()
        expect("reminder argv: group, machine time, repeat, emoji", words[:4] == ["reminder", "create", "g1", "Nộp báo cáo"]
               and words[words.index("-t") + 1] == "1" and words[words.index("--time") + 1] == machine
               and words[words.index("--repeat") + 1] == "weekly" and words[words.index("--emoji") + 1] == "📌", words)
        expect("answer echoes the user's time and the reminder id", out["time"] == said and out["reminder_id"] == "r9")
        expect("reminder answer keys", set(out) == {"ok", "thread_id", "thread_type", "account", "title", "time", "repeat",
                                                    "reminder_id", "result"})
        cli.install()
        invoke(G.create_reminder, {"thread_id": "u1", "title": "Gọi khách", "time": said, "thread_type": 0})
        words = cli.tail()
        expect("1:1 chat uses -t 0, default repeat none", words[words.index("-t") + 1] == "0"
               and words[words.index("--repeat") + 1] == "none", words)
        cli.install()
        for args, label in (({"thread_id": "g1", "title": "x", "time": "2000-01-01 09:00"}, "past"),
                            ({"thread_id": "g1", "title": "x", "time": said, "repeat": "hourly"}, "odd repeat"),
                            ({"thread_id": "g1", "time": said}, "no title"),
                            ({"title": "x", "time": said}, "no thread"),
                            ({"thread_id": "g1", "title": "x"}, "no time")):
            expect(f"reminder refused before the CLI: {label}",
                   invoke(G.create_reminder, args).startswith("ERROR") and cli.calls == [])
    finally:
        localefmt.now = saved


# ---------------------------------------------------------------- polls
def test_polls():
    cli.install(answers=[good({"poll_id": "p5"})])
    out = json.loads(invoke(G.create_poll, {"group_id": "g1", "question": "Trưa ăn gì?", "options": ["Phở", "Bún", "Cơm"],
                                            "multi": True, "anonymous": True, "hide_results_until_voted": True,
                                            "allow_add_options": True, "expire_minutes": 90}))
    words = cli.tail()
    expect("poll argv: question and choices first, flags after", out["poll_id"] == "p5"
           and words[:7] == ["poll", "create", "g1", "Trưa ăn gì?", "Phở", "Bún", "Cơm"]
           and {"--multi", "--anonymous", "--hide-preview", "--add-options"} <= set(words)
           and words[words.index("--expire") + 1] == "90", words)
    expect("poll answer keys", set(out) == {"ok", "group_id", "account", "question", "options", "poll_id", "result"})
    cli.install()
    invoke(G.create_poll, {"group_id": "g1", "question": "Đi không?", "options": ["Có", "có", "Có", "Không"]})
    expect("exact duplicate choices are merged", cli.tail()[4:] == ["Có", "có", "Không"], cli.tail())
    expect("no switches on means no flags", not any(w.startswith("--") for w in cli.tail()))
    cli.install()
    base = {"group_id": "g1", "question": "x"}
    for extra, label in (({"options": ["một"]}, "one choice"),
                         ({"options": [str(n) for n in range(11)]}, "eleven choices"),
                         ({"options": ["a", "a"]}, "two identical choices"),
                         ({"options": ["a", "b" * 101]}, "choice too long"),
                         ({"question": "q" * 201, "options": ["a", "b"]}, "question too long"),
                         ({"question": "", "options": ["a", "b"]}, "no question"),
                         ({"group_id": "", "options": ["a", "b"]}, "no group"),
                         ({"options": ["a", "b"], "expire_minutes": "abc"}, "expiry not a number"),
                         ({"options": ["a", "b"], "expire_minutes": 999999}, "expiry too long")):
        expect(f"poll refused before the CLI: {label}",
               invoke(G.create_poll, {**base, **extra}).startswith("ERROR") and cli.calls == [])
    cli.install(answers=[refused("Create poll failed: chỉ quản trị viên được tạo")])
    out = invoke(G.create_poll, {"group_id": "g1", "question": "x", "options": ["a", "b"]})
    expect("Zalo refusal passed on with a permission hint", "quản trị viên" in out and "khoá quyền" in out, out)
    cli.install(answers=[(None, None, "quá 120 " + zalo_cli.TIMEOUT_MARK)])
    out = invoke(G.create_poll, {"group_id": "g1", "question": "x", "options": ["a", "b"]})
    expect("CANARY: a timed-out poll is reported as unknown, no permission hint", out.startswith("ERROR")
           and "KHÔNG rõ" in out and "hai lần" in out and "khoá quyền" not in out, out)


# ---------------------------------------------------------------- members
def test_members():
    cli.install(speakers=[person("1001", "Minh Tâm")], answers=[good(GROUP_INFO), good(PROFILES)])
    out = json.loads(invoke(G.list_members, {"thread_id": "g1"}))
    expect("member answer keys", set(out) == {"ok", "thread_id", "account", "count", "query", "members", "note"})
    expect("inbox and Zalo merged, every name filled", {m["uid"]: m["name"] for m in out["members"]}
           == {"1001": "Minh Tâm", "2001": "Bảo Trân", "2002": "Đức Thắng"}, out["members"])
    expect("each member is exactly {uid, name}", all(set(m) == {"uid", "name"} for m in out["members"]))
    cli.install(speakers=[person("1001", "Minh Tâm")], answers=[good(GROUP_INFO), good(PROFILES)])
    out = json.loads(invoke(G.list_members, {"thread_id": "g1", "query": "thang"}))
    expect("query filters by folded name", [m["uid"] for m in out["members"]] == ["2002"] and out["query"] == "thang")
    cli.install(speakers=[person("1001", "Minh Tâm")], answers=[refused("mạng lỗi")])
    out = json.loads(invoke(G.list_members, {"thread_id": "g1"}))
    expect("Zalo down but inbox known: still answer, with the reason", out["count"] == 1 and "mạng lỗi" in out["note"])
    cli.install(answers=[refused("mạng lỗi")])
    expect("nothing at all: error", invoke(G.list_members, {"thread_id": "g1"}).startswith("ERROR"))
    expect("missing thread_id points to zalo_search_threads", "zalo_search_threads" in invoke(G.list_members, {}))


# ---------------------------------------------------------------- registration contract
def collect_tools(module):
    """Run `module.register` against a recorder and return the keyword sets it registered."""
    seen = []
    recorder = type("Recorder", (), {"register_tool": lambda _self, **kw: seen.append(kw)})()
    module.register(recorder)
    return seen


EXPECTED = {
    "zalo_group_members": ("readonly", ["thread_id"], {"thread_id", "query", "connection_id"}),
    "zalo_send_mention": ("full", ["thread_id", "text"], {"thread_id", "text", "mentions", "mention_all", "connection_id"}),
    "zalo_create_note": ("full", ["group_id", "title"], {"group_id", "title", "pin", "connection_id"}),
    "zalo_list_notes": ("readonly", ["thread_id"], {"thread_id", "type", "connection_id"}),
    "zalo_edit_note": ("full", ["group_id", "note_id", "title"], {"group_id", "note_id", "title", "pin", "connection_id"}),
    "zalo_create_reminder": ("full", ["thread_id", "title", "time"],
                             {"thread_id", "title", "time", "repeat", "emoji", "thread_type", "connection_id"}),
    "zalo_create_poll": ("full", ["group_id", "question", "options"],
                         {"group_id", "question", "options", "multi", "allow_add_options", "anonymous",
                          "hide_results_until_voted", "expire_minutes", "connection_id"}),
}


def test_registration():
    manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
    registered = collect_tools(G)
    tools = {t["name"]: t for t in registered}
    expect("exactly the seven group tools, all listed in plugin.yaml", set(tools) == set(EXPECTED)
           and len(registered) == 7 and set(tools) <= set(manifest["tools"]), sorted(tools))
    for name, (level, required, props) in EXPECTED.items():
        tool = tools[name]
        schema = tool["schema"]
        expect(f"{name}: level {level}, required {required}, same parameters", tool["min_mode"] == level
               and schema["type"] == "object" and schema["required"] == required and set(schema["properties"]) == props,
               (tool["min_mode"], schema.get("required"), sorted(schema["properties"])))
        expect(f"{name}: callable handler and readiness check", callable(tool["handler"]) and callable(tool["check_fn"]))
    props = {n: t["schema"]["properties"] for n, t in tools.items()}
    expect("enums kept", props["zalo_list_notes"]["type"]["enum"] == ["all", "note", "pin", "poll"]
           and props["zalo_create_reminder"]["repeat"]["enum"] == ["none", "daily", "weekly", "monthly"]
           and props["zalo_create_reminder"]["thread_type"]["enum"] == [0, 1])
    expect("types kept", props["zalo_send_mention"]["mentions"]["type"] == "array"
           and props["zalo_create_poll"]["expire_minutes"]["type"] == "integer"
           and props["zalo_edit_note"]["pin"]["type"] == "boolean")
    expect("mention description says to ask back", "HỎI LẠI" in tools["zalo_send_mention"]["description"])
    expect("edit description says the pin is kept by default", "GIỮ NGUYÊN ghim" in tools["zalo_edit_note"]["description"])
    expect("edit description mentions zalo_list_notes", "zalo_list_notes" in tools["zalo_edit_note"]["description"])
    expect("reminder description tells it apart from naota_schedule",
           "naota_schedule" in tools["zalo_create_reminder"]["description"])
    again = collect_tools(G)
    expect("registering twice gives independent schema objects",
           again[0]["schema"] is not registered[0]["schema"])


def test_text_hygiene():
    for path in (PLUGIN_DIR / "group.py", __import__("pathlib").Path(__file__)):
        body = path.read_text(encoding="utf-8")
        expect(f"no em dash in {path.name}", chr(0x2014) not in body)


for case in (test_name_helpers, test_compose, test_pin_down, test_send_mention, test_create_note, test_list_notes,
             test_edit_note, test_reminders, test_polls, test_members, test_registration, test_text_hygiene):
    case()

if problems:
    print(f"\nFAIL - test_zalo_group: {len(problems)} lỗi: " + ", ".join(problems))
    sys.exit(1)
print("\nOK - test_zalo_group: tất cả pass")
