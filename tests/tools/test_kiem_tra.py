"""The gate (`tools/kiem-tra.py`) stops what must never reach a customer, and only that.

    python tests/tools/test_kiem_tra.py

Every case builds a tiny store for an imaginary bicycle workshop in a temp folder, spoils one thing and asks the
checker. A case passes when the verdict is right and the fault line starts with the pack id (or the file name)
that is at fault. The wording of the sentences is free and is not tested.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
TOOLS = STORE / "tools"
sys.path.insert(0, str(TOOLS))


def _load(file_name):
    spec = importlib.util.spec_from_file_location(file_name.replace("-", "_")[:-3] + "_under_test", TOOLS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load("kiem-tra.py")
packer = _load("dong-goi.py")

LONG_DASH = "\u2014"
PHOTO = b"\x89PNG\r\n\x1a\n" + b"wheel" * 11
COMMIT = "5e" * 20
MCP_URL = gate.mcp_dong_goi.URL_GOC
WATCH_FILES = gate.chinh_chu.cac_tep
PACK = "naota.bike-desk"
OTHER = "naota.spare-parts"


def template(**changes):
    """A connector a careful author would hand in. A value of None removes the field."""
    con = {"id": "workshop", "name": "Workshop", "category": "Bán hàng", "description": "Sổ sửa xe của tiệm",
           "transport": "http", "url": "https://workshop.example/mcp", "icon": "assets/wheel.png",
           "default_perm": "readonly", "risk": "Bot có thể báo huỷ một lịch sửa xe thật.",
           "tool_meta": {"read": ["find_bike", "show_*"], "write": ["note_repair", "*"], "danger": ["scrap_bike"]}}
    con.update(changes)
    return {k: v for k, v in con.items() if v is not None}


def levels(read=(), write=(), danger=(), catch_all=True):
    return {"read": list(read), "write": list(write) + (["*"] if catch_all else []), "danger": list(danger)}


def by_npx(*args, **more):
    return template(transport="stdio", url=None, command="npx", args=list(args), **more)


class Shop:
    """A store on disk: packs, their zips and the catalog. Written by hand so the checker is the only judge."""

    def __init__(self, root):
        self.root = root
        for name in ("packs", "dist", "mcp", "chinh-chu", "theo-goc"):
            (root / name).mkdir()
        self.catalog = {"format": "naota-pack-index", "format_version": 1, "updated": "2026-12-23", "packs": []}
        self.write("plan-names.json", {"format": "naota-plan-names", "format_version": 1, "updated": "2026-12-01",
                                       "providers": {"claude": {"max_5x": "Max 5x"}}, "pending": {}})
        self.write("mcp/nguon.json", {"_doc": "thử", "mcp": []})

    def write(self, rel, content):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
            path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def pack(self, pid=PACK, connector=None, extra_yaml="", card=None, files=None, kind=None):
        """A pack folder and its catalog entry. Without a connector it is a skill pack."""
        if connector is None:
            provides, card_provides = "provides: {skills: [skills/true-a-wheel]}\n", {"skills": ["true-a-wheel"]}
            content = {"skills/true-a-wheel/SKILL.md": "---\nname: true-a-wheel\n---\nCân lại vành xe.\n"}
        else:
            provides, card_provides = "provides:\n  connectors:\n    - connectors/workshop.json\n", {"connectors": ["workshop"]}
            content = {"connectors/workshop.json": connector if isinstance(connector, str) else json.dumps(connector, ensure_ascii=False),
                       "assets/wheel.png": PHOTO}
        content["naota-pack.yaml"] = (
            f"format: naota-pack\nspec: 1\nid: {pid}\nversion: 0.3.0\n"
            'name:\n  vi: "Bàn sửa xe"\n  en: "Bike desk"\n'
            'description:\n  vi: "Ghi xe vào sửa, nhắc khách tới lấy"\n  en: "Log repairs"\n'
            "author:\n  name: Tâm\nlicense: Apache-2.0\n" + extra_yaml + provides)
        content.update(files or {})
        for rel, value in content.items():
            self.write(f"packs/{pid}/{rel}", value)
        entry = {"id": pid, "kind": kind or ("connector" if connector is not None else "skill"), "version": "0.3.0",
                 "name": {"vi": "Bàn sửa xe", "en": "Bike desk"},
                 "description": {"vi": "Ghi xe vào sửa, nhắc khách tới lấy", "en": "Log repairs"},
                 "author": {"name": "Tâm"}, "license": "Apache-2.0", "provides": card_provides}
        if connector is not None:
            entry["icon"] = f"packs/{pid}/assets/wheel.png"
        entry.update(card or {})
        self.catalog["packs"].append(entry)
        return self.root / "packs" / pid

    def card(self, pid=PACK):
        return next(e for e in self.catalog["packs"] if e["id"] == pid)

    def release(self):
        """Zip every pack with the real packer and fill in `download`."""
        for entry in self.catalog["packs"]:
            folder = self.root / "packs" / entry["id"]
            if folder.is_dir() and "download" not in entry:
                target = self.root / "dist" / packer.ten_zip(entry["id"], entry["version"])
                packer.viet_zip(folder, target)
                blob = target.read_bytes()
                entry["download"] = {"url": "dist/" + target.name, "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob)}
        self.save()

    def save(self):
        self.write("index.json", self.catalog)


class GateCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cong-soat-")).resolve()
        self.shop = Shop(self.root)
        self.shop.pack(OTHER)          # a good neighbour: its faults would show a check leaking across packs
        # The watch-file module looks beside its own file; point it at the store under test.
        gate.chinh_chu.cac_tep = lambda: sorted((self.root / "chinh-chu").glob("*.json"))

    def tearDown(self):
        gate.chinh_chu.cac_tep = WATCH_FILES
        shutil.rmtree(self.root, ignore_errors=True)

    def fresh(self):
        """Throw the store away and start a new one, for the next case of a table."""
        self.tearDown()
        self.setUp()

    def verdict(self, then=None):
        """Release what is not released yet, run `then` (spoiling after the release), ask the checker."""
        self.shop.release()
        if then:
            then()
        faults, packs, cards = gate.kiem_kho(self.root)
        return faults

    def assertGreen(self, then=None):
        faults = self.verdict(then)
        self.assertEqual(faults, [])

    def assertStopped(self, who=PACK, then=None):
        faults = self.verdict(then)
        mine = [f for f in faults if f.startswith(who + ":")]
        self.assertTrue(mine, f"expected a fault line for {who}, got {faults}")
        leaked = [f for f in faults if f.startswith(OTHER + ":")]
        self.assertEqual(leaked, [], "the good pack was blamed")
        return mine

    def with_template(self, **changes):
        self.shop.pack(connector=template(**changes))


class Levels(GateCase):
    """A bot must not spend money or do harm without being asked."""

    def test_a_careful_template_passes(self):
        self.with_template()
        self.assertGreen()

    def test_money_tools_belong_in_danger_and_nowhere_else(self):
        for name in ("pay_mechanic", "refund_deposit", "buyTyres", "wallet_topup", "chuyen_khoan", "charges_create",
                     "capture_charges", "createinvoice", "createpayment", "makepayment", "checkOutCart", "renews_plan",
                     "createcharge", "capturecharge", "createtransfer", "createsubscription", "renewsubscription"):
            for group in ("read", "write"):
                with self.subTest(name=name, group=group):
                    self.fresh()
                    self.with_template(tool_meta=levels(**{group: [name]}))
                    self.assertStopped()
        self.fresh()
        self.with_template(tool_meta=levels(danger=["pay_mechanic", "refund_deposit"]))
        self.assertGreen()

    def test_nobody_can_wave_a_money_tool_through(self):
        self.with_template(tool_meta=levels(write=["pay_mechanic"]), ghi_da_can_nhac=["pay_mechanic"])
        self.assertStopped()

    def test_a_money_name_among_the_reviewed_is_a_fault_by_itself(self):
        self.with_template(ghi_da_can_nhac=["refund_everyone"])
        self.assertStopped()

    def test_harmful_names_need_danger_or_a_reviewer(self):
        for name in ("delete_ticket", "send_reminder", "runJob", "place_order"):
            with self.subTest(name=name):
                self.fresh()
                self.with_template(tool_meta=levels(write=[name]))
                self.assertStopped()
        self.fresh()
        self.with_template(tool_meta=levels(write=["remove_sticker", "remove_frame"]), ghi_da_can_nhac=["remove_sticker"])
        mine = self.assertStopped()
        self.assertTrue(any("remove_frame" in f for f in mine))
        self.assertFalse(any("`remove_sticker`" in f and "remove_frame" not in f for f in mine), "the reviewed name was blamed")

    def test_a_reviewed_harmful_name_passes(self):
        self.with_template(tool_meta=levels(read=["get_post_count"], write=["remove_sticker"]),
                           ghi_da_can_nhac=["remove_sticker", "GET_POST_COUNT"])
        self.assertGreen()

    def test_look_ups_and_look_alikes_pass(self):
        self.with_template(tool_meta=levels(read=["get_order", "list_invoices", "runtime_info", "list_payouts", "list_charges",
                                                  "read_deposit_history", "check_output"],
                                            write=["reorder_queue", "payload_preview", "dropdown_values"]))
        self.assertGreen()

    def test_tools_the_vendor_adds_later_never_count_as_reads(self):
        for meta in (levels(read=["find_bike"], write=["note_repair"], catch_all=False), levels(read=["*"]),
                     levels(read=["*bike*"]), levels(read=["**"]), None, ["*"]):
            with self.subTest(meta=meta):
                self.fresh()
                self.with_template(tool_meta=meta)
                self.assertStopped()
        self.fresh()
        self.with_template(tool_meta={"read": ["find_*", "*_seen", "check_*_status"], "danger": ["*"]})
        self.assertGreen()

    def test_patterns_that_let_a_whole_family_through(self):
        for group, pattern in (("write", "pay_*"), ("write", "*_refund"), ("read", "*payment*"), ("read", "delete_*"),
                               ("read", "send_*")):
            with self.subTest(pattern=pattern, group=group):
                self.fresh()
                self.with_template(tool_meta=levels(**{group: [pattern]}))
                self.assertStopped()
        self.fresh()
        # A harmful family among the writes is the author's call: live templates rely on it.
        self.with_template(tool_meta=levels(write=["remove_*"], danger=["delete_*", "pay_*"]))
        self.assertGreen()

    def test_a_danger_tool_that_a_read_entry_also_catches(self):
        for read in (["find_*"], ["Find_And_Mail"]):
            with self.subTest(read=read):
                self.fresh()
                self.with_template(tool_meta=levels(read=read, danger=["find_and_mail"]))
                self.assertStopped()

    def test_danger_needs_a_word_for_the_owner(self):
        self.with_template(risk="   ")
        self.assertStopped()

    def test_nothing_dangerous_needs_no_risk_text(self):
        self.with_template(risk=None, tool_meta=levels(read=["find_bike"]))
        self.assertGreen()

    def test_default_level(self):
        for value in ("full", "Full", "", True, 2):
            with self.subTest(value=value):
                self.fresh()
                self.with_template(default_perm=value)
                self.assertStopped()
        for value in ("safe", "readonly", None):
            with self.subTest(value=value):
                self.fresh()
                self.with_template(default_perm=value)
                self.assertGreen()


class Templates(GateCase):
    """Nothing leaks, every button works, no unreleased code runs."""

    def test_credentials_in_the_address(self):
        for url in ("https://w.example/mcp?token=1", "https://w.example/mcp?a=1&Api_Key=2", "https://w.example/mcp?jwt=1",
                    "https://w.example/mcp?access_token=1", "https://w.example/mcp?PASSWORD=1", "https://w.example/mcp?secret=1",
                    "https://tam:khoa@w.example/mcp", "https://w.example/mcp#token=1", "https://w.example/mcp;api_key=1",
                    "https://w.example/mcp;v=2;Secret=1/tools", "https://w.example/token=1/mcp", "https://w.example/a/access_token=1",
                    "https://w.example/mcp?x=1#y=2&password=3", "https://w.example/mcp%3Ftoken=1"):
            with self.subTest(url=url):
                self.fresh()
                self.with_template(url=url)
                self.assertStopped()
        for url in ("https://w.example/mcp?view=repairs&page=2", "https://w.example/mcp;v=2#section=tools",
                    "https://token.example/secret/mcp"):
            with self.subTest(url=url):
                self.fresh()
                self.with_template(url=url)
                self.assertGreen()

    def test_fields_the_card_needs(self):
        for field in ("id", "name", "category", "description", "transport"):
            with self.subTest(field=field):
                self.fresh()
                self.with_template(**{field: None})
                self.assertStopped()

    def test_files_that_are_not_a_template(self):
        for text in ("{bike", "[]", '"workshop"'):
            with self.subTest(text=text):
                self.fresh()
                self.shop.pack(connector=text)
                self.assertStopped()
        self.fresh()
        folder = self.shop.pack(connector=template())
        (folder / "connectors/workshop.json").unlink()
        self.assertStopped()

    def test_icons(self):
        for icon in ("/static/wheel.png", "assets/wheel.svg", "WHEEL.SVG", "assets/missing.png", ""):
            with self.subTest(icon=icon):
                self.fresh()
                self.with_template(icon=icon)
                self.assertStopped()
        self.fresh()
        self.with_template(icon="bicycle")
        self.assertGreen()

    def test_code_must_be_a_release_that_follows_latest(self):
        for args in (["-y", "workshop-mcp"], ["-y", "workshop-mcp@2.1.0"], ["-y", "git+https://git.example/workshop"],
                     ["-y"], ["-y", "../workshop"]):
            with self.subTest(args=args):
                self.fresh()
                self.shop.pack(connector=by_npx(*args))
                self.assertStopped()
        self.fresh()
        self.shop.pack(connector=by_npx("-y", "workshop-mcp@2.1.0"))
        self.assertTrue(any("workshop-mcp@latest" in f for f in self.assertStopped()), "the fault should show what to write")

    def test_latest_or_a_written_reason(self):
        self.shop.pack(connector=by_npx("-y", "workshop-mcp@latest"))
        self.shop.pack("naota.bike-pinned", by_npx("-y", "workshop-mcp@2.1.0", ngoai_le_ban_chinh_thuc="Bản 2.2 in sai phiếu."))
        self.assertGreen()

    def test_old_commands(self):
        now = ["-y", "workshop-mcp@latest"]
        for old in ({"command": "npx"}, {"command": "npx", "args": "-y workshop"}, "npx workshop", {"command": "npx", "args": now}):
            with self.subTest(old=old):
                self.fresh()
                self.shop.pack(connector=by_npx(*now, lenh_cu=[old]))
                self.assertStopped()
        self.fresh()
        self.shop.pack(connector=by_npx(*now, lenh_cu=[{"command": "npx", "args": ["-y", "workshop-mcp"]}]))
        self.assertGreen()


class OwnServers(GateCase):
    """Connectors on a file the store hosts in mcp/."""

    def setUp(self):
        super().setUp()
        self.files = [f"spoke-mcp-1.0.0-{COMMIT[:7]}.tgz", f"spoke-mcp-1.1.0-{COMMIT[:7]}.tgz"]
        sums = []
        for name in self.files:
            self.shop.write("mcp/" + name, name.encode())
            sums.append(hashlib.sha256(name.encode()).hexdigest())
        self.entry = {"ten": "spoke-mcp", "phien_ban": "1.1.0", "sha256": sums[1], "repo": "https://git.example/spoke",
                      "commit": COMMIT, "giay_phep": "MIT", "lenh": ["spoke-mcp"],
                      "ban_cu": [{"phien_ban": "1.0.0", "sha256": sums[0]}]}
        self.shop.write("mcp/nguon.json", {"_doc": "thử", "mcp": [self.entry]})

    def on(self, name, old=()):
        command = lambda n: {"command": "npx", "args": ["-y", "--package=" + MCP_URL + n, "spoke-mcp"]}
        self.shop.pack(connector=by_npx(*command(name)["args"], ngoai_le_ban_chinh_thuc="Tác giả chưa đưa lên npm.",
                                        lenh_cu=[command(n) for n in old]))

    def test_current_file_with_its_whole_history(self):
        self.on(self.files[1], old=[self.files[0]])
        self.assertGreen()

    def test_an_address_once_shipped_is_missing(self):
        self.on(self.files[1])
        self.assertTrue(any(self.files[0] in f for f in self.assertStopped()))

    def test_files_nobody_listed(self):
        self.on("ghost-mcp-1.0.0.tgz")
        self.assertStopped()
        self.fresh()
        self.on(self.files[1], old=[self.files[0], "ghost-mcp-1.0.0.tgz"])
        self.assertStopped()

    def test_faults_of_the_mcp_folder_are_passed_on(self):
        self.on(self.files[1], old=[self.files[0]])
        for label, spoil in (("stray", lambda: self.shop.write("mcp/stray.tgz", b"x")),
                             ("changed", lambda: self.shop.write("mcp/" + self.files[0], b"changed")),
                             ("commit", lambda: self.shop.write("mcp/nguon.json", {"mcp": [{**self.entry, "commit": COMMIT[:9]}]})),
                             ("lenh", lambda: self.shop.write("mcp/nguon.json", {"mcp": [{k: v for k, v in self.entry.items() if k != "lenh"}]}))):
            with self.subTest(label=label):
                faults = self.verdict(spoil)
                self.assertTrue(any(f.startswith("mcp:") for f in faults), faults)
                self.shop.write("mcp/nguon.json", {"_doc": "thử", "mcp": [self.entry]})
                (self.root / "mcp/stray.tgz").unlink(missing_ok=True)
                self.shop.write("mcp/" + self.files[0], self.files[0].encode())


class Manifests(GateCase):
    def spoil(self, old, new):
        path = self.shop.pack() / "naota-pack.yaml"
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")

    def test_what_naota_needs_to_read_a_pack(self):
        for old, new in ((f"id: {PACK}", "id: naota.bike-shed"), ("version: 0.3.0\n", ""), ("format: naota-pack", "format: zip"),
                         ("spec: 1", "spec: 3"), ('name:\n  vi: "Bàn sửa xe"\n  en: "Bike desk"\n', "name: Bàn sửa xe\n"),
                         ('description:\n  vi: "Ghi xe vào sửa, nhắc khách tới lấy"\n  en: "Log repairs"\n', ""),
                         ("license: Apache-2.0", "license: [Apache")):
            with self.subTest(new=new):
                self.fresh()
                self.spoil(old, new)
                self.assertStopped()
        self.fresh()
        (self.shop.pack() / "naota-pack.yaml").unlink()
        self.assertStopped()

    def test_ids_are_english(self):
        for pid in ("naota.sua-xe-dap", "naota.nhac-lich-khach", "naota.quan-ly-kho", "naota.bao-cao-doanh-thu", "naota.noi-dung",
                    "naota.chien-dich", "naota.ho-tro", "naota.ke-hoach", "naota.van-don", "naota.pheu", "naota.khach", "naota.dich"):
            with self.subTest(pid=pid):
                self.fresh()
                self.shop.pack(pid)
                self.assertStopped(pid)
        self.fresh()
        for pid in ("naota.chain-lube", "naota.to-do", "naota.chat-bot", "naota.kiotviet", "naota.nhanh", "naota.tin-can",
                    "naota.sapo", "naota.van-tracker", "naota.content-plan"):
            self.shop.pack(pid)
        self.assertGreen()

    def test_every_live_id_passes(self):
        for folder in sorted((STORE / "packs").iterdir()):
            if folder.is_dir():
                self.assertEqual(gate.soat_goi.ten_goi.kiem(folder), [], folder.name)

    def test_files_fetched_at_install(self):
        github = 'fetch: {kind: github, repo: "tam/bike-skills", ref: "%s", path: "%s"%s}\n'
        plugin = 'fetch: {kind: claude-plugin, plugin: "%s", marketplace: "%s"}\n'
        official = "anthropics/claude-plugins-official"
        good = (github % (COMMIT, "skills/road", ", only: [brakes, gear.shift_2]"), plugin % ("bike-tools", official))
        bad = (github % ("main", "skills", ""), github % (COMMIT[:10], "skills", ""), github % (COMMIT, "../skills", ""),
               github % (COMMIT, "/skills", ""), github % (COMMIT, "D:/skills", ""), github % (COMMIT, "a//b", ""),
               github % (COMMIT, "", ""), github % (COMMIT, "skills", ', only: ["Brakes"]'), github % (COMMIT, "skills", ", only: brakes"),
               (github % (COMMIT, "skills", "")).replace("tam/bike-skills", "git.example/tam/bike-skills"),
               plugin % ("bike-tools", "tam/market"), plugin % ("", official), "fetch: {kind: ftp}\n", "fetch: everything\n")
        for yaml_text, stopped in [(g, False) for g in good] + [(b, True) for b in bad]:
            with self.subTest(yaml_text=yaml_text):
                self.fresh()
                self.shop.pack(extra_yaml=yaml_text)
                self.assertStopped() if stopped else self.assertGreen()

    def test_licence_consent(self):
        terms = 'license_terms: {name: "Bike 2", url: "https://workshop.example/terms", vi: "Không bán lại.", en: "No resale."}\n'
        cases = ((terms, False), (terms.replace('url: "https://workshop.example/terms", ', ""), False),
                 (terms.replace("https:", "http:"), True), (terms.replace(', en: "No resale."', ""), True),
                 (terms.replace("Bike 2", ""), True), ("license_terms: Apache-2.0\n", True))
        for yaml_text, stopped in cases:
            with self.subTest(yaml_text=yaml_text):
                self.fresh()
                self.shop.pack(extra_yaml=yaml_text)
                self.assertStopped() if stopped else self.assertGreen()


class Cards(GateCase):
    """The Store shows what will be installed."""

    def test_card_fields_follow_the_manifest(self):
        for change in ({"version": "0.3.1"}, {"name": {"vi": "Bàn sửa xe", "en": "Bike desks"}}, {"description": {"vi": "Ghi xe vào sửa, nhắc khách tới lấy"}},
                       {"license": "MIT"}, {"license": None}, {"author": {"name": "Tân"}}, {"provides": {"connectors": ["garage"]}}):
            with self.subTest(change=change):
                self.fresh()
                self.shop.pack(connector=template())
                self.assertStopped(then=lambda: (self.shop.card().update(change), self.shop.save()))
        self.fresh()
        self.shop.pack(connector=template(), card={"provides": {}})
        self.assertGreen()

    def test_text_longer_than_the_app_shows(self):
        for field, short, limit in (("name", "Bàn sửa xe", 120), ("description", "Ghi xe vào sửa, nhắc khách tới lấy", 300)):
            for length, stopped in ((limit, False), (limit + 1, True)):
                with self.subTest(field=field, length=length):
                    self.fresh()
                    path = self.shop.pack() / "naota-pack.yaml"
                    path.write_text(path.read_text(encoding="utf-8").replace(f'"{short}"', '"' + "x" * length + '"'), encoding="utf-8", newline="\n")
                    self.shop.card()[field]["vi"] = "x" * length
                    self.assertStopped() if stopped else self.assertGreen()

    def test_card_icon(self):
        for icon in ("https://cdn.example/wheel.png", "/wheel.png", f"packs/{OTHER}/assets/wheel.png", f"packs/{PACK}/assets/none.png",
                     f"packs/{PACK}/assets/wheel.svg", f"packs/{PACK}/naota-pack.yaml", None, ""):
            with self.subTest(icon=icon):
                self.fresh()
                self.shop.pack(connector=template(), card={"icon": icon})
                self.assertStopped()

    def test_the_zip_is_the_pack(self):
        def spoiled(change):
            self.fresh()
            folder = self.shop.pack(connector=template())
            card = self.shop.card()
            return lambda: (change(folder, card), self.shop.save())

        changes = {
            "sha256": lambda f, c: c["download"].update(sha256="0" * 64),
            "size": lambda f, c: c["download"].update(size=c["download"]["size"] + 1),
            "zip gone": lambda f, c: (self.root / c["download"]["url"]).unlink(),
            "no download": lambda f, c: c.pop("download"),
            "file changed": lambda f, c: (f / "assets/wheel.png").write_bytes(PHOTO + b"!"),
            "file added": lambda f, c: (f / "notes.md").write_text("x", encoding="utf-8"),
            "file renamed": lambda f, c: (f / "assets/wheel.png").rename(f / "assets/rim.png"),
            "zip elsewhere": lambda f, c: ((self.root / c["download"]["url"]).rename(self.root / "pack.zip"),
                                           c["download"].update(url="../" + self.root.name + "/pack.zip")),
        }
        for label, change in changes.items():
            with self.subTest(label=label):
                self.assertStopped(then=spoiled(change))

    def test_a_file_that_is_no_zip(self):
        self.shop.pack(connector=template())

        def spoil():
            card = self.shop.card()
            (self.root / card["download"]["url"]).write_bytes(b"flat tyre")
            card["download"].update(sha256=hashlib.sha256(b"flat tyre").hexdigest(), size=9)
            self.shop.save()
        self.assertStopped(then=spoil)

    def test_leftovers_of_a_local_run(self):
        folder = self.shop.pack(connector=template())
        # On disk they are not part of the pack, so nothing differs.
        self.assertGreen(then=lambda: (self.shop.write(f"packs/{PACK}/__pycache__/m.pyc", b"x"), self.shop.write(f"packs/{PACK}/.DS_Store", b"x")))
        # Inside the zip they are: build one by hand that carries a leftover.
        card = self.shop.card()
        target = self.root / card["download"]["url"]
        with zipfile.ZipFile(target, "a") as archive:
            archive.writestr("__pycache__/m.pyc", b"x")
        blob = target.read_bytes()
        card["download"].update(sha256=hashlib.sha256(blob).hexdigest(), size=len(blob))
        self.shop.save()
        shutil.rmtree(folder / "__pycache__")
        self.assertStopped()

    def test_catalog_and_folders_match(self):
        self.shop.catalog["packs"].append({"id": "naota.ghost", "kind": "skill"})
        self.assertStopped("naota.ghost")
        self.fresh()
        self.shop.pack()
        self.shop.catalog["packs"].pop()
        self.assertStopped()

    def test_a_catalog_nobody_can_read(self):
        spoils = {"format": lambda: self.shop.catalog.update(format="bike-index"),
                  "format_version": lambda: self.shop.catalog.update(format_version=2),
                  "twice": lambda: self.shop.catalog["packs"].append(dict(self.shop.card(OTHER))),
                  "not a map": lambda: self.shop.catalog["packs"].append("bike")}
        for label, spoil in spoils.items():
            with self.subTest(label=label):
                self.fresh()
                self.assertStopped("index.json", then=lambda: (spoil(), self.shop.save()))
        for label, spoil in (("broken", lambda: self.shop.write("index.json", "{bike")), ("gone", lambda: (self.root / "index.json").unlink())):
            with self.subTest(label=label):
                self.fresh()
                self.assertTrue(any(f.startswith("index.json:") for f in self.verdict(spoil)))


class Upstream(GateCase):
    SOURCE = {"repo": "tam/bike-agents", "ref": "main", "commit": COMMIT, "synced": "2026-12-19"}
    CONFIG = {"repo": "tam/bike-agents", "ref": "main", "tach": "naota.bike-agent-"}

    def follow(self, source=None, config=CONFIG, child=None):
        self.shop.pack(card={"upstream": source or self.SOURCE})
        if config:
            self.shop.write(f"theo-goc/{PACK}.json", config)
        if child is not None:
            self.shop.pack(child.get("id", "naota.bike-agent-fitter"), kind=child.get("kind", "agent"),
                           card={"thuoc_goi": child.get("parent", PACK), **child.get("more", {})})

    def test_a_pack_that_follows_a_repo(self):
        self.follow()
        self.assertGreen()

    def test_what_breaks_the_link(self):
        for field, value in (("repo", "tan/bike-agents"), ("repo", "https://git.example/tam/bike-agents"), ("ref", "next"),
                             ("commit", COMMIT[:8]), ("commit", None), ("synced", "19/12/2026"), ("synced", None)):
            with self.subTest(field=field, value=value):
                self.fresh()
                self.follow(source={**self.SOURCE, field: value})
                self.assertStopped()
        self.fresh()
        self.follow(config=None)
        self.assertStopped()

    def test_a_config_without_a_follower(self):
        self.shop.pack()
        self.shop.write(f"theo-goc/{PACK}.json", self.CONFIG)
        self.assertStopped()

    def test_agents_split_off_a_bundle(self):
        self.follow(child={})
        self.assertGreen()
        for label, child in (("foreign id", {"id": "naota.saddle"}), ("not an agent", {"kind": "skill"}),
                             ("own upstream", {"more": {"upstream": self.SOURCE}}), ("no such bundle", {"parent": "naota.nowhere"})):
            with self.subTest(label=label):
                self.fresh()
                self.follow(child=child)
                self.assertStopped(child.get("id", "naota.bike-agent-fitter"))
        self.fresh()
        self.follow(config={"repo": "tam/bike-agents", "ref": "main"}, child={})
        self.assertStopped("naota.bike-agent-fitter")


class StoreFiles(GateCase):
    GOOD = {"format": "naota-plan-names", "format_version": 1, "updated": "2026-12-01",
            "providers": {"codex": {"plus": "Plus"}}, "pending": {}}

    def test_plan_names(self):
        bad = ({**self.GOOD, "format": "names"}, {**self.GOOD, "format_version": 2}, {**self.GOOD, "updated": "tháng 12"},
               {k: v for k, v in self.GOOD.items() if k != "providers"}, {**self.GOOD, "providers": {"bikeai": {}}},
               {**self.GOOD, "providers": {"codex": {"Plus": "Plus"}}}, {**self.GOOD, "providers": {"codex": {"pl-us": "Plus"}}},
               {**self.GOOD, "providers": {"codex": {"plus": "Plus?"}}}, {**self.GOOD, "providers": {"codex": {"plus": "P" * 41}}},
               {**self.GOOD, "providers": {"codex": {"plus": " Plus"}}}, {**self.GOOD, "providers": {"codex": {"plus": ""}}},
               {**self.GOOD, "providers": {"codex": "Plus"}}, {**self.GOOD, "pending": {"codex": {"plus": "?"}}}, [], "{")
        for doc in bad:
            with self.subTest(doc=doc):
                faults = self.verdict(lambda: self.shop.write("plan-names.json", doc))
                self.assertTrue(any(f.startswith("plan-names.json:") for f in faults), faults)
        for name in ("Plus", "Max 20x", "X", "Go+", "Pro.5-b", "Kim Cương", "N" * 40):
            with self.subTest(name=name):
                doc = {**self.GOOD, "providers": {"codex": {"a_1": name}, "agy": {}}, "pending": {"codex": {"b": "?"}}}
                self.assertEqual(self.verdict(lambda: self.shop.write("plan-names.json", doc)), [])
        (self.root / "plan-names.json").unlink()
        self.assertTrue(any(f.startswith("plan-names.json:") for f in self.verdict()))

    def test_the_long_dash_in_what_the_store_writes(self):
        text = f"sửa xe {LONG_DASH} lấy liền"
        for rel in ("README.md", "CONTRIBUTING.md", "tools/helper.py", "theo-goc/dich/bike.json", "plan-names.json"):
            with self.subTest(rel=rel):
                self.fresh()
                content = {**self.GOOD, "note": text} if rel == "plan-names.json" else {"note": text} if rel.endswith(".json") else "# " + text
                faults = self.verdict(lambda: self.shop.write(rel, content))
                self.assertTrue(any(f.startswith(rel + ":") for f in faults), faults)
        self.shop.pack(connector=template(description=text))
        self.assertStopped()
        self.fresh()
        self.shop.pack(extra_yaml=f'homepage: "{text}"\n')
        self.assertStopped()

    def test_prose_of_other_authors_is_left_alone(self):
        self.shop.pack(files={"docs/author.md": f"brakes {LONG_DASH} gears\n", "skills/true-a-wheel/SKILL.md": f"a {LONG_DASH} b\n"})
        self.assertGreen()

    def test_the_tools_themselves_have_no_long_dash(self):
        for path in sorted(TOOLS.glob("*.py")):
            self.assertNotIn(LONG_DASH, path.read_text(encoding="utf-8"), path.name)

    def test_watch_files_are_checked_by_their_own_module(self):
        self.shop.write("chinh-chu/workshop.json", "{")
        self.assertTrue(any(f.startswith("chinh-chu/workshop.json:") for f in self.verdict()))
        gate.chinh_chu.cac_tep = lambda: [self.root / "chinh-chu/a.json"]
        doc, structure = gate.chinh_chu.doc, gate.chinh_chu.loi_cau_truc
        gate.chinh_chu.doc = lambda path: {"seen": True}
        gate.chinh_chu.loi_cau_truc = lambda content, root: ["passed on"] if content == {"seen": True} and Path(root) == self.root else []
        try:
            self.assertIn("chinh-chu/a.json: passed on", self.verdict())
        finally:
            gate.chinh_chu.doc, gate.chinh_chu.loi_cau_truc = doc, structure


class QuietRepack(GateCase):
    """The same version packed again under <id>-<version>-r2.zip: the card says which file is the one."""

    def repack(self, times=2):
        folder = self.shop.pack(connector=template())
        self.shop.release()
        card = self.shop.card()
        first = self.root / card["download"]["url"]
        manifest = folder / "naota-pack.yaml"
        manifest.write_text(manifest.read_text(encoding="utf-8") + "# the workshop moved its notes\n", encoding="utf-8", newline="\n")
        target = self.root / "dist" / packer.ten_zip(PACK, card["version"], times)
        packer.viet_zip(folder, target)
        blob = target.read_bytes()
        return card, first, {"url": "dist/" + target.name, "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob)}

    def test_the_card_may_point_to_a_repacked_file(self):
        for times in (2, 3, 12):
            with self.subTest(times=times):
                self.fresh()
                card, first, download = self.repack(times)
                self.assertEqual(download["url"], f"dist/{PACK.replace('.', '-')}-0.3.0-r{times}.zip")
                card["download"] = download
                self.shop.save()
                self.assertGreen()
                self.assertTrue(first.is_file(), "the file customers already fetched stays")

    def test_the_older_file_no_longer_matches_the_folder(self):
        card, first, download = self.repack()
        self.assertStopped()            # the card still points to the first file
        self.fresh()
        card, first, download = self.repack()
        card["download"] = {**download, "url": "dist/" + first.name}
        self.shop.save()
        self.assertStopped()

    def test_packing_names(self):
        self.assertEqual(packer.ten_zip("naota.bike.desk", "1.2.3"), "naota-bike-desk-1.2.3.zip")
        self.assertEqual(packer.ten_zip("naota.bike.desk", "1.2.3", 1), "naota-bike-desk-1.2.3.zip")
        self.assertEqual(packer.ten_zip("naota.bike.desk", "1.2.3", 4), "naota-bike-desk-1.2.3-r4.zip")
        for bad in (0, -1, True, "2", 2.0, None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                packer.ten_zip("naota.bike", "1.0.0", bad)
        shelf = self.root / "dist"
        shelf.mkdir(exist_ok=True)
        self.assertEqual(packer.lan_ke("naota.bike", "1.0.0", shelf), 1)
        (shelf / "naota-bike-1.0.0.zip").write_bytes(b"1")
        (shelf / "naota-bike-1.0.1-r2.zip").write_bytes(b"other version")
        (shelf / "naota-bike-shop-1.0.0-r7.zip").write_bytes(b"other pack")
        self.assertEqual(packer.lan_ke("naota.bike", "1.0.0", shelf), 2)
        (shelf / "naota-bike-1.0.0-r5.zip").write_bytes(b"5")
        (shelf / "naota-bike-1.0.0-rx.zip").write_bytes(b"not ours")
        self.assertEqual(packer.lan_ke("naota.bike", "1.0.0", shelf), 6, "a gap is never filled: that name may have been published")
        self.assertEqual(packer.lan_ke("naota.bike", "1.0.2", shelf), 1)


class NameRules(unittest.TestCase):
    """luat_ten_tool on its own: the same names, without a store around them."""

    def setUp(self):
        self.rules = gate.soat_khuon.luat_ten_tool

    def test_money_in_every_spelling(self):
        for name in ("charges_create", "capture_charges", "createinvoice", "createpayment", "makepayment", "checkOutCart",
                     "check_out", "renews_plan", "subscribes_user", "customer_subscribing", "invoicing_start", "autopay",
                     "refunded_mark", "purchasing_flow", "CHARGES-CAPTURE"):
            self.assertTrue(self.rules.khop(name, self.rules.TIEN), name)

    def test_looking_is_still_not_spending(self):
        for name in ("list_charges", "get_invoice", "list_invoices", "list_payments", "list_refunds", "read_deposit_history",
                     "get_wallet_balance", "payload_preview", "check_output", "stop_uploading", "list_subscribers",
                     "manage_notification_subscription", "show_plans"):
            self.assertFalse(self.rules.khop(name, self.rules.TIEN), name)


class WholeRun(GateCase):
    def test_one_run_reports_everything_and_writes_nothing(self):
        self.shop.pack("naota.bike-a", template(risk=""))
        self.shop.pack("naota.bike-b", template(default_perm="full"))
        self.shop.pack("naota.bike-c", "{broken")
        self.shop.pack("naota.bike-d", template())
        self.shop.release()
        self.shop.card("naota.bike-d")["download"]["size"] = 3
        self.shop.save()
        before = {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.root.rglob("*")}
        faults, packs, cards = gate.kiem_kho(self.root)
        self.assertEqual((packs, cards), (5, 5))
        for pid in ("naota.bike-a", "naota.bike-b", "naota.bike-c", "naota.bike-d"):
            self.assertTrue(any(f.startswith(pid + ":") for f in faults), pid)
        self.assertFalse(any(f.startswith(OTHER + ":") for f in faults))
        self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.root.rglob("*")})

    def test_exit_code_and_the_green_word(self):
        self.shop.pack(connector=template())
        self.shop.release()
        old_root, gate.GOC = gate.GOC, self.root
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = gate.main()
            self.assertEqual(code, 0)
            self.assertIn("XANH", out.getvalue())
            self.assertIn("2", out.getvalue())
            (self.root / "packs" / PACK / "assets/wheel.png").write_bytes(b"bent")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = gate.main()
            self.assertEqual(code, 1)
            self.assertNotIn("XANH", out.getvalue())
            self.assertTrue(any(line.startswith(PACK + ":") for line in out.getvalue().splitlines()))
        finally:
            gate.GOC = old_root

    def test_the_live_store_is_read_without_a_crash(self):
        faults, packs, cards = gate.kiem_kho(STORE)
        self.assertGreater(packs, 300)
        self.assertEqual(packs, cards)
        self.assertFalse([f for f in faults if "dữ liệu lạ" in f], "a check gave up on real data")

    def test_doors_other_benches_use(self):
        folder = self.shop.pack(connector=template(default_perm="full"))
        log = gate.SoLoi()
        gate.kiem_khuon(folder, folder / "connectors/workshop.json", log)
        self.assertEqual(len(log.loi), 1)
        self.assertTrue(log.loi[0].startswith(PACK + ":"))
        log = gate.SoLoi()
        gate.kiem_manifest(folder, log)
        self.assertEqual(log.loi, [])


if __name__ == "__main__":
    unittest.main()
