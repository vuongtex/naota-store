"""Contract test of the naota.crm pack: its plugin against the REAL inbox store of a NAOTA checkout.

    NAOTA_OS_DIR=/path/to/naota python tests/naota.crm/test_crm.py

No network and no real brain: the inbox database lives in a throwaway NAOTA_STATE_DIR and the CSV
export goes to a throwaway folder. What is guarded:

1. MANIFESTS. plugin.yaml lists exactly the tools the code registers; naota-pack.yaml declares the
   plugin, skill, agent and workflow folders that really exist; the skill description fits the
   150 character router limit.
2. LEVELS AND SCHEMAS. Six tools read, two write lightly (safe). Nothing is `full`, because nothing
   here may act outside Naota. Argument names and types stay as the engines already call them.
3. RETURN SHAPES. Each tool answers with the JSON keys the skill, the agent and the workflow read.
4. BAD INPUT. Wrong or missing arguments come back as `ERROR:` strings, never as exceptions.
5. CORE TOO OLD. Without the CRM layer of `conversations`, every tool refuses cleanly and the
   readiness check gives a reason without the ERROR prefix.
"""
import csv
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

STORE = Path(__file__).resolve().parents[2]
PACK = STORE / "packs" / "naota.crm"
NAOTA = Path(os.environ.get("NAOTA_OS_DIR") or (STORE.parent / "naota")).resolve()
SERVER = NAOTA / "server"
if not (SERVER / "conversations.py").is_file():
    raise SystemExit(f"NAOTA checkout not found at {NAOTA} (set NAOTA_OS_DIR)")
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))

SCRATCH = Path(tempfile.mkdtemp(prefix="naota-crm-pack-"))
os.environ["NAOTA_STATE_DIR"] = str(SCRATCH / "state")

import yaml  # noqa: E402

import conversations as inbox  # noqa: E402

problems = []


def check(label, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + label + ("" if ok or not detail else f"  [{detail}]"))
    if not ok:
        problems.append(label)


if str(SCRATCH) not in str(inbox.DB_PATH):
    print(f"FAIL the inbox database is not in the scratch folder: {inbox.DB_PATH}. Stopping.")
    sys.exit(1)


def load_plugin(tag):
    path = PACK / "plugins" / "crm" / "plugin.py"
    spec = importlib.util.spec_from_file_location(f"crm_pack_under_test_{tag}", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeHost:
    """Stands in for the plugin context of NAOTA: collects tools, knows the open brain."""

    def __init__(self, vault_root):
        self.vault_root = vault_root
        self.tools = {}

    def register_tool(self, **spec):
        self.tools[spec["name"]] = spec

    def call(self, name, args=None):
        answer = self.tools[name]["handler"](args, self)
        assert isinstance(answer, str), f"{name} must return a string, got {type(answer)}"
        return answer


def as_json(text):
    try:
        return json.loads(text)
    except Exception:
        return None


def front_matter(path):
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---")[1])


# ---------------------------------------------------------------- 1. manifests
plugin_code = load_plugin("main")
vault = SCRATCH / "brain"
vault.mkdir()
host = FakeHost(str(vault))
plugin_code.register(host)

EXPECTED_LEVELS = {
    "crm_khach_hang": "readonly",
    "crm_ho_so_khach": "readonly",
    "crm_hoi_thoai": "readonly",
    "crm_tim_tin": "readonly",
    "crm_cho_tra_loi": "readonly",
    "crm_thong_ke": "readonly",
    "crm_gan_tag": "safe",
    "crm_xuat_csv": "safe",
}
plugin_manifest = yaml.safe_load((PACK / "plugins" / "crm" / "plugin.yaml").read_text(encoding="utf-8"))
check("plugin.yaml: slug is crm", plugin_manifest.get("slug") == "crm")
check("plugin.yaml: floor level is readonly", plugin_manifest.get("min_mode") == "readonly")
check("plugin.yaml: no hooks", plugin_manifest.get("hooks") == [])
check("plugin.yaml lists exactly the registered tools",
      sorted(plugin_manifest.get("tools") or []) == sorted(host.tools), sorted(host.tools))
check("the code registers the eight crm_ tools", set(host.tools) == set(EXPECTED_LEVELS), sorted(host.tools))

pack_manifest = yaml.safe_load((PACK / "naota-pack.yaml").read_text(encoding="utf-8"))
check("naota-pack.yaml: id matches the folder", pack_manifest.get("id") == PACK.name)
check("naota-pack.yaml: still replaces the old id", pack_manifest.get("replaces") == ["naota.khach-hang-crm"])
check("naota-pack.yaml: vi and en name and description",
      all(isinstance(pack_manifest.get(k), dict) and pack_manifest[k].get("vi") and pack_manifest[k].get("en")
          for k in ("name", "description")))
provides = pack_manifest.get("provides") or {}
check("provides: the crm plugin", provides.get("plugins") == ["plugins/crm"])
check("provides: the care skill", provides.get("skills") == ["skills/cham-soc-khach-hang"])
check("provides: the agent", provides.get("agents") == ["cs-cham-soc-khach"])
check("provides: the workflow", provides.get("workflows") == ["ra-soat-khach-hang-ngay"])
check("every declared folder or file exists",
      (PACK / "plugins/crm/plugin.py").is_file()
      and (PACK / "skills/cham-soc-khach-hang/SKILL.md").is_file()
      and (PACK / "agents/cs-cham-soc-khach.md").is_file()
      and (PACK / "workflows/ra-soat-khach-hang-ngay.md").is_file())

skill = front_matter(PACK / "skills/cham-soc-khach-hang/SKILL.md")
check("skill: description at most 150 characters", 0 < len(skill.get("description") or "") <= 150)
check("skill: has group and English description", bool(skill.get("group")) and bool(skill.get("description_en")))
agent = front_matter(PACK / "agents/cs-cham-soc-khach.md")
check("agent: slug and skills", agent.get("slug") == "cs-cham-soc-khach"
      and "cham-soc-khach-hang" in (agent.get("skills") or []) and agent.get("model") == "")
flow = front_matter(PACK / "workflows/ra-soat-khach-hang-ngay.md")
steps = flow.get("steps") or []
check("workflow: one step run by the pack agent, with {{input}}",
      len(steps) == 1 and steps[0].get("agent") == "cs-cham-soc-khach" and "{{input}}" in steps[0].get("task", ""))

for path in [p for p in PACK.rglob("*") if p.suffix in (".py", ".md", ".yaml")] + [Path(__file__)]:
    check(f"{path.name}: no em dash", "\u2014" not in path.read_text(encoding="utf-8"))

# ---------------------------------------------------------------- 2. levels and schemas
SCHEMA_TYPES = {
    "crm_khach_hang": {"kenh": "string", "tag": "string", "q": "string", "ngay": "integer", "limit": "integer"},
    "crm_ho_so_khach": {"khach_id": "integer", "q": "string", "so_tin": "integer"},
    "crm_hoi_thoai": {"hoi_thoai_id": "integer", "kenh": "string", "bot_id": "string", "chua_doc": "boolean",
                      "q": "string", "limit": "integer"},
    "crm_tim_tin": {"q": "string", "kenh": "string", "limit": "integer"},
    "crm_cho_tra_loi": {"gio": "number", "limit": "integer"},
    "crm_thong_ke": {"ngay": "integer", "kenh": "string", "bot_id": "string"},
    "crm_gan_tag": {"khach_id": "integer", "them": "array", "bo": "array", "tags": "array", "ghi_chu": "string"},
    "crm_xuat_csv": {"kenh": "string", "tag": "string", "q": "string", "ngay": "integer"},
}
REQUIRED = {"crm_tim_tin": ["q"], "crm_gan_tag": ["khach_id"]}
for name, spec in sorted(host.tools.items()):
    schema = spec["schema"]
    props = schema.get("properties") or {}
    check(f"{name}: level {EXPECTED_LEVELS[name]}", spec["min_mode"] == EXPECTED_LEVELS[name], spec["min_mode"])
    check(f"{name}: object schema", schema.get("type") == "object")
    check(f"{name}: argument names and types unchanged",
          {key: value.get("type") for key, value in props.items()} == SCHEMA_TYPES[name], props)
    check(f"{name}: required arguments", schema.get("required") == REQUIRED.get(name, []), schema.get("required"))
    check(f"{name}: array arguments hold strings",
          all(value.get("items") == {"type": "string"} for value in props.values() if value.get("type") == "array"))
    check(f"{name}: has a description and an emoji", bool(spec.get("description")) and bool(spec.get("emoji")))
    check(f"{name}: readiness check says ready", callable(spec.get("check_fn")) and spec["check_fn"]() is None)
check("no two tools share one schema object",
      len({id(spec["schema"]["properties"]) for spec in host.tools.values()}) == len(host.tools))

# ---------------------------------------------------------------- seed the inbox
start = time.time()
TELEGRAM = {"channel": "telegram", "account_id": "bot_1", "account_name": "Bot Shop", "bot_id": "bot_1",
            "chat_type": "private", "sender_type": "customer"}
lan = inbox.ghi_su_kien({**TELEGRAM, "external_chat_id": "11", "sender_id": "11", "sender_name": "Nguyễn Lan",
                         "text": "còn màu be không", "external_message_id": "m1", "created_at": start - 2 * 86400})
inbox.ghi_su_kien({**TELEGRAM, "external_chat_id": "11", "sender_type": "ai", "sender_name": "Bot Shop",
                   "text": "Dạ còn ạ", "created_at": start - 2 * 86400 + 30})
nam = inbox.ghi_su_kien({**TELEGRAM, "external_chat_id": "22", "sender_id": "22", "sender_name": "Trần Nam",
                         "text": "giá sỉ bao nhiêu", "external_message_id": "m2", "created_at": start - 4 * 3600})
inbox.ghi_su_kien({**TELEGRAM, "external_chat_id": "-5", "chat_type": "supergroup", "chat_title": "Nhóm khách sỉ",
                   "sender_id": "11", "sender_name": "Nguyễn Lan", "text": "cho hỏi size 42",
                   "external_message_id": "g1", "created_at": start - 1800})
inbox.ghi_su_kien({"channel": "zalo_personal", "account_id": "z1", "account_name": "Zalo Shop",
                   "external_chat_id": "u9", "sender_type": "customer", "sender_id": "u9",
                   "sender_name": "Lan Phạm", "text": "alo shop", "external_message_id": "z1",
                   "created_at": start - 300})
lan_id, nam_id = lan["customer_id"], nam["customer_id"]

PERSON_KEYS = {"id", "ten", "kenh", "tai_khoan", "id_tren_kenh", "tags", "ghi_chu", "so_tin", "lan_dau", "lan_cuoi"}
THREAD_KEYS = {"id", "ten", "kenh", "bot_id", "loai", "che_do", "khach_id", "tin_cuoi", "nguoi_noi_cuoi", "luc",
               "chua_doc", "so_tin", "tags"}
MESSAGE_KEYS = {"id", "ai", "ten", "luc", "loai", "text"}

# ---------------------------------------------------------------- 3. return shapes
listed = as_json(host.call("crm_khach_hang"))
check("crm_khach_hang: so_khach and khach", listed and set(listed) == {"so_khach", "khach"}
      and listed["so_khach"] == 3 == len(listed["khach"]), listed)
check("crm_khach_hang: every customer has the documented keys",
      listed and all(set(person) == PERSON_KEYS for person in listed["khach"]))
check("crm_khach_hang: newest activity first", listed and listed["khach"][0]["ten"] == "Lan Phạm")
telegram_only = as_json(host.call("crm_khach_hang", {"kenh": " Telegram "}))
check("crm_khach_hang: channel filter is trimmed and lower-cased", telegram_only and telegram_only["so_khach"] == 2)
check("crm_khach_hang: text filter", as_json(host.call("crm_khach_hang", {"q": "Nam"}))["so_khach"] == 1)
check("crm_khach_hang: a bad limit falls back to the default",
      as_json(host.call("crm_khach_hang", {"limit": "nhiều"}))["so_khach"] == 3)
check("crm_khach_hang: limit is honoured", as_json(host.call("crm_khach_hang", {"limit": 1}))["so_khach"] == 1)
check("crm_khach_hang: works with no args at all", as_json(host.call("crm_khach_hang", None))["so_khach"] == 3)
stamp = listed["khach"][0]["lan_cuoi"]
check("crm_khach_hang: times read YYYY-MM-DD HH:MM", len(stamp) == 16 and stamp[4] == "-" and stamp[13] == ":", stamp)

profile = as_json(host.call("crm_ho_so_khach", {"khach_id": lan_id, "so_tin": 1}))
check("crm_ho_so_khach: khach and hoi_thoai", profile and set(profile) == {"khach", "hoi_thoai"})
check("crm_ho_so_khach: private chat and group both listed",
      profile and sorted(t["loai"] for t in profile["hoi_thoai"]) == ["nhóm", "riêng"], profile)
check("crm_ho_so_khach: each thread has its latest messages, capped by so_tin",
      profile and all(set(t) == THREAD_KEYS | {"tin_gan_nhat"} and len(t["tin_gan_nhat"]) == 1
                      and set(t["tin_gan_nhat"][0]) >= MESSAGE_KEYS for t in profile["hoi_thoai"]))
ambiguous = as_json(host.call("crm_ho_so_khach", {"q": "Lan"}))
check("crm_ho_so_khach: two matches -> list to ask back",
      ambiguous and ambiguous.get("nhieu_ket_qua") is True and len(ambiguous["khach"]) == 2 and ambiguous.get("goi_y"))
single = as_json(host.call("crm_ho_so_khach", {"q": "Trần Nam"}))
check("crm_ho_so_khach: one match -> the profile", single and single["khach"]["id"] == nam_id)
nobody = host.call("crm_ho_so_khach", {"q": "không ai tên này"})
check("crm_ho_so_khach: no match is a plain sentence, not an error", as_json(nobody) is None
      and not nobody.startswith("ERROR:"), nobody)

threads = as_json(host.call("crm_hoi_thoai"))
check("crm_hoi_thoai: so_hoi_thoai and hoi_thoai", threads and set(threads) == {"so_hoi_thoai", "hoi_thoai"}
      and threads["so_hoi_thoai"] == 4 and all(set(t) == THREAD_KEYS for t in threads["hoi_thoai"]), threads)
check("crm_hoi_thoai: channel filter", as_json(host.call("crm_hoi_thoai", {"kenh": "zalo_personal"}))["so_hoi_thoai"] == 1)
unread = as_json(host.call("crm_hoi_thoai", {"chua_doc": True}))
check("crm_hoi_thoai: unread filter keeps only unread threads",
      unread and all(t["chua_doc"] > 0 for t in unread["hoi_thoai"]))
one = as_json(host.call("crm_hoi_thoai", {"hoi_thoai_id": lan["conversation_id"]}))
check("crm_hoi_thoai: one thread gives hoi_thoai and tin",
      one and set(one) == {"hoi_thoai", "tin"} and len(one["tin"]) == 2
      and [m["ai"] for m in one["tin"]] == ["customer", "ai"], one)
check("crm_hoi_thoai: limit on one thread", len(as_json(host.call(
    "crm_hoi_thoai", {"hoi_thoai_id": lan["conversation_id"], "limit": 1}))["tin"]) == 1)

found = as_json(host.call("crm_tim_tin", {"q": "size 42"}))
check("crm_tim_tin: so_tin and tin with the documented keys",
      found and found["so_tin"] == 1
      and set(found["tin"][0]) == {"hoi_thoai_id", "khach", "kenh", "ai", "luc", "text"}
      and found["tin"][0]["kenh"] == "telegram", found)
check("crm_tim_tin: channel filter", as_json(host.call("crm_tim_tin", {"q": "size 42", "kenh": "zalo"}))["so_tin"] == 0)

waiting = as_json(host.call("crm_cho_tra_loi"))
check("crm_cho_tra_loi: default two hours, only Nam waits",
      waiting and waiting["nguong_gio"] == 2.0 and waiting["so_hoi_thoai"] == 1
      and waiting["hoi_thoai"][0]["khach_id"] == nam_id, waiting)
check("crm_cho_tra_loi: keys and caveat", waiting and set(waiting) == {"nguong_gio", "so_hoi_thoai", "luu_y", "hoi_thoai"}
      and bool(waiting["luu_y"]) and set(waiting["hoi_thoai"][0]) == THREAD_KEYS | {"cho_da_gio"})
check("crm_cho_tra_loi: hours waited is about four", abs(waiting["hoi_thoai"][0]["cho_da_gio"] - 4.0) <= 0.2)
check("crm_cho_tra_loi: zero hours lists all three unanswered threads",
      as_json(host.call("crm_cho_tra_loi", {"gio": 0}))["so_hoi_thoai"] == 3)
check("crm_cho_tra_loi: text hours are read", as_json(host.call("crm_cho_tra_loi", {"gio": "3"}))["so_hoi_thoai"] == 1)
negative = as_json(host.call("crm_cho_tra_loi", {"gio": -5}))
check("crm_cho_tra_loi: a negative threshold searches from zero but echoes the input",
      negative["so_hoi_thoai"] == 3 and negative["nguong_gio"] == -5.0)

stats = as_json(host.call("crm_thong_ke"))
check("crm_thong_ke: keys", stats and set(stats) == {"hoi_thoai", "khach", "so_ngay", "khach_moi_theo_ngay", "tag",
                                                     "cho_tra_loi"}, stats)
check("crm_thong_ke: numbers", stats and stats["khach"] == 3 and stats["so_ngay"] == 7 and isinstance(stats["hoi_thoai"], dict))
check("crm_thong_ke: days are capped at 365", as_json(host.call("crm_thong_ke", {"ngay": 9999}))["so_ngay"] == 365)

# ---------------------------------------------------------------- tags, notes, CSV
tagged = as_json(host.call("crm_gan_tag", {"khach_id": lan_id, "them": ["VIP", "Quan tâm"]}))
check("crm_gan_tag: ok and the customer back", tagged and tagged.get("ok") is True
      and set(tagged["khach"]) == PERSON_KEYS and tagged["khach"]["tags"] == ["VIP", "Quan tâm"], tagged)
step = as_json(host.call("crm_gan_tag", {"khach_id": lan_id, "them": "Đã mua, ", "bo": ["VIP"]}))
check("crm_gan_tag: comma text adds, list removes", step["khach"]["tags"] == ["Quan tâm", "Đã mua"], step)
replaced = as_json(host.call("crm_gan_tag", {"khach_id": lan_id, "tags": "A,B", "them": ["B", "C"], "bo": "A"}))
check("crm_gan_tag: replace, then add, then remove", replaced["khach"]["tags"] == ["B", "C"], replaced)
noted = as_json(host.call("crm_gan_tag", {"khach_id": lan_id, "ghi_chu": "thích màu be"}))
check("crm_gan_tag: note saved and tags kept", noted["khach"]["ghi_chu"] == "thích màu be"
      and noted["khach"]["tags"] == ["B", "C"])
check("crm_khach_hang: tag filter sees the new tag",
      [p["id"] for p in as_json(host.call("crm_khach_hang", {"tag": "C"}))["khach"]] == [lan_id])
cleared = as_json(host.call("crm_gan_tag", {"khach_id": lan_id, "tags": [], "ghi_chu": ""}))
check("crm_gan_tag: empty list and empty note clear both", cleared["khach"]["tags"] == []
      and cleared["khach"]["ghi_chu"] == "")
host.call("crm_gan_tag", {"khach_id": nam_id, "them": ["Đã hỏi giá"]})

exported = as_json(host.call("crm_xuat_csv", {"kenh": "telegram"}))
check("crm_xuat_csv: keys", exported and set(exported) == {"ok", "so_khach", "file", "goi_y"}
      and exported["ok"] is True and exported["so_khach"] == 2, exported)
csv_path = vault / exported["file"]
check("crm_xuat_csv: file under exports/ named khach-hang-*.csv",
      exported["file"].startswith("exports/khach-hang-") and exported["file"].endswith(".csv") and csv_path.is_file())
raw = csv_path.read_bytes()
check("crm_xuat_csv: starts with a UTF-8 BOM for Excel", raw.startswith(b"\xef\xbb\xbf"))
rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
check("crm_xuat_csv: header row", rows[0] == ["id", "ten", "kenh", "tai_khoan", "id_tren_kenh", "tags", "ghi_chu",
                                             "so_tin", "lan_dau", "lan_cuoi"], rows[0])
check("crm_xuat_csv: one row per customer, tags joined", len(rows) == 3
      and any(row[1] == "Trần Nam" and row[5] == "Đã hỏi giá" for row in rows[1:]), rows)
check("crm_xuat_csv: link hint names the file", exported["file"] in exported["goi_y"])
check("crm_xuat_csv: no blank line between rows", b"\r\r\n" not in raw)
real_person = plugin_code._person
nasty = ['=HYPERLINK("http://x","bấm")', "+1+cmd|' /C calc'!A0", "-2+3", "@SUM(A1)", "\t=1+1", " =1+1", "\r=1"]
harmless = ["Trần Nam", "+84901234567", "a=b", "5 - 3", ""]
for text in nasty + harmless:
    plugin_code._person = lambda row, text=text: {**real_person(row), "ten": text, "ghi_chu": text, "tags": [text]}
    book = vault / as_json(host.call("crm_xuat_csv", {"kenh": "telegram"}))["file"]
    row = list(csv.reader(io.StringIO(book.read_bytes().decode("utf-8-sig"), newline="")))[1]
    want = "'" + text if text in nasty else text
    check(f"crm_xuat_csv: {text!r} cannot run as a formula", {row[1], row[5], row[6]} == {want}, row)
plugin_code._person = real_person
no_brain = FakeHost(None)
plugin_code.register(no_brain)
check("crm_xuat_csv: no open brain -> ERROR", no_brain.call("crm_xuat_csv").startswith("ERROR:"))

# ---------------------------------------------------------------- 4. bad input
BAD_CALLS = [
    ("crm_ho_so_khach", {}),
    ("crm_ho_so_khach", {"khach_id": "abc"}),
    ("crm_ho_so_khach", {"khach_id": 987654}),
    ("crm_hoi_thoai", {"hoi_thoai_id": "abc"}),
    ("crm_hoi_thoai", {"hoi_thoai_id": 987654}),
    ("crm_tim_tin", {}),
    ("crm_tim_tin", {"q": "   "}),
    ("crm_cho_tra_loi", {"gio": "hai"}),
    ("crm_gan_tag", {}),
    ("crm_gan_tag", {"khach_id": "abc"}),
    ("crm_gan_tag", {"khach_id": 987654}),
]
for name, args in BAD_CALLS:
    try:
        answer = host.call(name, args)
    except Exception as error:  # noqa: BLE001
        answer = f"raised {error!r}"
    check(f"{name} {args}: answers ERROR", answer.startswith("ERROR:"), answer[:80])

# ---------------------------------------------------------------- 5. core without the CRM layer
real_module = sys.modules.pop("conversations")
sys.modules["conversations"] = type(sys)("conversations")   # an inbox store from before the CRM layer
try:
    old_core = FakeHost(str(vault))
    load_plugin("old_core").register(old_core)
    reasons = {name: spec["check_fn"]() for name, spec in old_core.tools.items()}
    check("old core: readiness gives a reason without the ERROR prefix",
          all(reason and not reason.startswith("ERROR") for reason in reasons.values()), reasons)
    check("old core: every tool refuses with ERROR",
          all(old_core.call(name, {"q": "x", "khach_id": 1}).startswith("ERROR:") for name in old_core.tools))
finally:
    sys.modules["conversations"] = real_module

# ---------------------------------------------------------------- long output is cut
cut = plugin_code._reply({"x": "a" * (plugin_code.OUTPUT_CHAR_CAP + 100)})
check("very long output is cut near the cap", plugin_code.OUTPUT_CHAR_CAP < len(cut) < plugin_code.OUTPUT_CHAR_CAP + 200)

try:
    inbox.close()   # release the SQLite file so the scratch folder can go on Windows too
except Exception:  # noqa: BLE001
    pass
shutil.rmtree(SCRATCH, ignore_errors=True)
if problems:
    print(f"\nFAIL - test_crm: {len(problems)} check(s) failed")
    sys.exit(1)
print("\nOK - test_crm: all checks pass")
