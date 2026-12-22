"""Contract and arithmetic test of the naota.pricing sample pack.

    python tests/naota.pricing/test_pricing.py
    NAOTA_OS_DIR=/path/to/naota python tests/naota.pricing/test_pricing.py   (also loads it the way NAOTA does)

The tool is pure standard library, so most of this file needs nothing but Python. No network.
What is guarded:

1. MANIFESTS. plugin.yaml and naota-pack.yaml agree with the code: one tool, read-only, the skill
   folder exists and its description fits the 150 character router limit.
2. SCHEMA. The argument names and types the engines already send, with only gia_von required.
3. ARITHMETIC. Margin is taken on the selling price, markup on the cost; VAT is added before the
   final round-up; the margin reported is the one the rounded price really gives.
4. INPUT READING. Prices pasted the Vietnamese way ("1.200.000", "12,5") are understood; bad or
   impossible input comes back as an `ERROR:` string, never as an exception.
"""
import importlib.util
import json
import math
import os
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import yaml

STORE = Path(__file__).resolve().parents[2]
PACK = STORE / "packs" / "naota.pricing"
ENTRY = PACK / "plugins" / "pricing" / "plugin.py"
TOOL = "naota_tinh_gia_ban"

problems = []


def check(label, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + label + ("" if ok or not detail else f"  [{detail}]"))
    if not ok:
        problems.append(label)


class FakeHost:
    def __init__(self):
        self.tools = {}

    def register_tool(self, **spec):
        self.tools[spec["name"]] = spec


def load(tag):
    spec = importlib.util.spec_from_file_location(f"pricing_pack_under_test_{tag}", str(ENTRY))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = load("plain")
host = FakeHost()
plugin.register(host)
tool = host.tools.get(TOOL) or {}


def price(args):
    answer = tool["handler"](args, host)
    assert isinstance(answer, str), "the handler must return a string"
    return answer


def priced(args):
    return json.loads(price(args))


def near(a, b, tol=0.011):
    return abs(a - b) <= tol


# ---------------------------------------------------------------- 1. manifests
check("registers exactly one tool, naota_tinh_gia_ban", list(host.tools) == [TOOL], list(host.tools))
plugin_manifest = yaml.safe_load((PACK / "plugins/pricing/plugin.yaml").read_text(encoding="utf-8"))
check("plugin.yaml: slug pricing, read-only, no hooks",
      plugin_manifest.get("slug") == "pricing" and plugin_manifest.get("min_mode") == "readonly"
      and plugin_manifest.get("hooks") == [])
check("plugin.yaml lists the registered tool", plugin_manifest.get("tools") == [TOOL])

pack = yaml.safe_load((PACK / "naota-pack.yaml").read_text(encoding="utf-8"))
check("naota-pack.yaml: id matches the folder", pack.get("id") == PACK.name)
check("naota-pack.yaml: replaces the old id", pack.get("replaces") == ["naota.tinh-gia"])
check("naota-pack.yaml: no connectors (a trial install stays clean)", "connectors" not in (pack.get("provides") or {}))
check("naota-pack.yaml: provides the plugin and the skill",
      (pack.get("provides") or {}).get("plugins") == ["plugins/pricing"]
      and (pack.get("provides") or {}).get("skills") == ["skills/dat-gia-ban"])
check("naota-pack.yaml: vi and en name and description",
      all(isinstance(pack.get(k), dict) and pack[k].get("vi") and pack[k].get("en") for k in ("name", "description")))
skill_text = (PACK / "skills/dat-gia-ban/SKILL.md").read_text(encoding="utf-8")
skill = yaml.safe_load(skill_text.split("---")[1])
check("skill: description at most 150 characters and names the tool",
      0 < len(skill.get("description") or "") <= 150 and TOOL in skill["description"])
check("skill: group and English description", bool(skill.get("group")) and bool(skill.get("description_en")))
for path in [p for p in PACK.rglob("*") if p.suffix in (".py", ".md", ".yaml")] + [Path(__file__)]:
    check(f"{path.name}: no em dash", "\u2014" not in path.read_text(encoding="utf-8"))

# ---------------------------------------------------------------- 2. schema
schema = tool.get("schema") or {}
check("read-only level", tool.get("min_mode") == "readonly")
check("has a description and an emoji", bool(tool.get("description")) and bool(tool.get("emoji")))
check("object schema with only gia_von required", schema.get("type") == "object" and schema.get("required") == ["gia_von"])
check("argument names and types unchanged",
      {k: v.get("type") for k, v in (schema.get("properties") or {}).items()}
      == {"gia_von": "number", "bien_loi_nhuan": "number", "ty_le_markup": "number", "vat": "number",
          "lam_tron": "number"}, schema)

# ---------------------------------------------------------------- 3. arithmetic
RESULT_KEYS = {"gia_niem_yet", "gia_truoc_vat", "gia_von", "lai_moi_don_vi", "bien_loi_nhuan_thuc",
               "markup_tuong_duong", "vat", "lam_tron_theo", "dat_theo", "tom_tat"}

default = priced({"gia_von": 120000})
check("result keys", set(default) == RESULT_KEYS, sorted(default))
# 120000 / (1 - 0.30) = 171428.57, rounded up to the next 1000.
check("default 30% margin, rounded up to 1000", default["gia_niem_yet"] == 172000 and default["dat_theo"] == "bien_loi_nhuan")
check("real margin after rounding", near(default["bien_loi_nhuan_thuc"], (172000 - 120000) / 172000 * 100))
check("profit and equivalent markup", default["lai_moi_don_vi"] == 52000 and near(default["markup_tuong_duong"], 43.33))
check("defaults echoed: VAT 0, step 1000", default["vat"] == 0 and default["lam_tron_theo"] == 1000)
check("summary sentence present", isinstance(default["tom_tat"], str) and "172.000" in default["tom_tat"], default["tom_tat"])

markup = priced({"gia_von": 120000, "ty_le_markup": 30})
check("markup 30% on cost gives 156000", markup["gia_niem_yet"] == 156000 and markup["dat_theo"] == "markup")
check("markup result: real margin 23.08, markup 30", near(markup["bien_loi_nhuan_thuc"], 23.08) and markup["markup_tuong_duong"] == 30)
check("markup wins over a margin given alongside",
      priced({"gia_von": 100, "ty_le_markup": 50, "bien_loi_nhuan": 10, "lam_tron": 0})["gia_niem_yet"] == 150)

vat = priced({"gia_von": 100000, "bien_loi_nhuan": 20, "vat": 10, "lam_tron": 5000})
# 100000 / 0.8 = 125000, * 1.1 = 137500, rounded up to 140000; pre-tax 140000 / 1.1.
check("VAT added before rounding the sticker price", vat["gia_niem_yet"] == 140000, vat)
check("pre-tax price backed out of the sticker", near(vat["gia_truoc_vat"], 140000 / 1.1))
check("real margin measured on the pre-tax price",
      near(vat["bien_loi_nhuan_thuc"], (140000 / 1.1 - 100000) / (140000 / 1.1) * 100))
check("summary mentions VAT when there is VAT", "VAT" in vat["tom_tat"] and "VAT" not in default["tom_tat"])

for cost, extra, want in ((100000, {"ty_le_markup": 10}, 110000), (70000, {"bien_loi_nhuan": 30}, 100000),
                          (50000, {"ty_le_markup": 0, "vat": 10}, 55000), (110000, {"ty_le_markup": 0}, 110000)):
    got = priced({"gia_von": cost, **extra})
    check(f"a round price is not pushed up: {cost} {extra}", got["gia_niem_yet"] == want, got)
missed = []
for cost in range(1000, 400000, 1000):
    for mark in range(0, 101, 5):
        whole = cost * (100 + mark)      # hundredths, exact in integers
        want = -(-whole // 100000) * 1000
        if plugin.quote(cost, markup=mark)["gia_niem_yet"] != want:
            missed.append((cost, mark))
check("8,000 prices round exactly as whole-number arithmetic does", not missed, missed[:5])
check("a price just above a step still goes up", plugin.quote(100001, markup=10)["gia_niem_yet"] == 111000)
exact = priced({"gia_von": 12.5, "lam_tron": 0})
check("lam_tron 0 keeps the exact price", near(exact["gia_niem_yet"], 12.5 / 0.7) and exact["bien_loi_nhuan_thuc"] == 30)
check("rounding never goes down", priced({"gia_von": 1000, "bien_loi_nhuan": 0, "lam_tron": 1000})["gia_niem_yet"] == 1000
      and priced({"gia_von": 1001, "bien_loi_nhuan": 0, "lam_tron": 1000})["gia_niem_yet"] == 2000)
loss = priced({"gia_von": 100, "bien_loi_nhuan": -10, "lam_tron": 0})
check("a negative margin is allowed and shows as a loss", loss["lai_moi_don_vi"] < 0 and near(loss["bien_loi_nhuan_thuc"], -10))
free = priced({"gia_von": 100, "ty_le_markup": -100, "lam_tron": 0})
check("a zero price does not divide by zero", free["gia_niem_yet"] == 0 and free["bien_loi_nhuan_thuc"] == 0)
check("empty optional arguments fall back to the defaults",
      priced({"gia_von": 100, "bien_loi_nhuan": "", "vat": None, "lam_tron": ""})["gia_niem_yet"] == 1000)

# The pure rule, used without the JSON wrapper.
rule = plugin.quote(120000, margin=30)
check("quote(): same numbers as the tool, no summary", rule["gia_niem_yet"] == 172000 and "tom_tat" not in rule)
for cost in (1, 999, 12345.67, 250000, 3_000_000):
    for margin in (0, 15, 30, 60, 95):
        for step in (0, 100, 1000, 10000):
            got = plugin.quote(cost, margin=margin, vat=8, step=step)
            wanted = cost / (1 - margin / 100) * 1.08
            ceiling = math.ceil(round(wanted / step, 6)) * step if step else wanted
            if not near(got["gia_niem_yet"], round(ceiling, 2)) or got["gia_niem_yet"] + 0.01 < round(wanted, 2):
                check(f"grid cost={cost} margin={margin} step={step}", False, got)
check("grid of costs, margins and steps follows the rule", True)

# ---------------------------------------------------------------- 4. input reading
check("thousand dots are read", priced({"gia_von": "1.200.000", "lam_tron": 0})["gia_von"] == 1200000)
CLEAR = {"1500.50": 1500.5, "1500,50": 1500.5, "1.500,50": 1500.5, "1,500.50": 1500.5, "1,200,000": 1200000,
         "1 200 000": 1200000, "1.200.000đ": 1200000, "120.5": 120.5, "0,500": 0.5, "0.500": 0.5,
         "1234.567": 1234.57, "1500000 VND": 1500000}
for text, value in CLEAR.items():
    got = priced({"gia_von": text, "lam_tron": 0})
    check(f"cost {text!r} can only be {value}", got["gia_von"] == value and "da_hieu" not in got, got)
for text in ("1.500", "1,500"):
    got = priced({"gia_von": text, "lam_tron": 0})
    check(f"cost {text!r} is 1500 and says so", got["gia_von"] == 1500 and "1.500" in got["da_hieu"]["gia_von"]
          and got["tom_tat"].startswith("Hãy đọc lại"), got)
got = priced({"gia_von": 1000, "vat": "8,125", "lam_tron": 0})
check("percent with a comma is a decimal, and says so", got["vat"] == 8.12 and "8,12" in got["da_hieu"]["vat"], got)
for text in ("1.2.3", "1.50.000", "1,5.0,0", "12.34.567", "1.200.00", "120k", "1.5tr", "--5", "1e5", "nan", "inf",
             "mười", ".5", "5.", "1..500", "1.200,000,000"):
    out = plugin.handle({"gia_von": text}, None)
    check(f"cost {text!r} is refused, not guessed", out.startswith("ERROR:") and "gia_von" in out, out)
for args in ({"gia_von": True}, {"gia_von": float("nan")}, {"gia_von": [1]}, {"gia_von": 100, "ty_le_markup": -150},
             {"gia_von": 100, "vat": "1.500"}):
    out = plugin.handle(args, None)
    check(f"{args} is refused", out.startswith("ERROR:"), out)
check("summary writes numbers the Vietnamese way", "1.200.000" in priced({"gia_von": 1200000})["tom_tat"])
check("decimal comma is read", priced({"gia_von": "12,5", "lam_tron": 0})["gia_von"] == 12.5)
check("numbers as text with spaces", priced({"gia_von": " 50000 ", "vat": "8"})["vat"] == 8)

BAD = [None, {}, {"gia_von": ""}, {"gia_von": "abc"}, {"gia_von": 0}, {"gia_von": -1},
       {"gia_von": 100, "bien_loi_nhuan": 100}, {"gia_von": 100, "bien_loi_nhuan": 150},
       {"gia_von": 100, "bien_loi_nhuan": "x"}, {"gia_von": 100, "ty_le_markup": "x"},
       {"gia_von": 100, "vat": -1}, {"gia_von": 100, "vat": "y"},
       {"gia_von": 100, "lam_tron": -1}, {"gia_von": 100, "lam_tron": "z"},
       {"gia_von": [1, 2]}]
for args in BAD:
    try:
        answer = price(args)
    except Exception as error:  # noqa: BLE001
        answer = f"raised {error!r}"
    check(f"bad input {args}: ERROR string", answer.startswith("ERROR:"), answer[:80])
check("margin of 100 explains the markup mix-up",
      "ty_le_markup" in price({"gia_von": 100, "bien_loi_nhuan": 100}))
check("a markup does not hide an impossible margin",
      price({"gia_von": 100, "ty_le_markup": 20, "bien_loi_nhuan": 100}).startswith("ERROR:"))

# ---------------------------------------------------------------- the real NAOTA loader, when a checkout is there
naota = os.environ.get("NAOTA_OS_DIR")
server = Path(naota).resolve() / "server" if naota else None
if server and (server / "plugins_host.py").is_file():
    os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="naota-pricing-pack-"))
    sys.path.insert(0, str(server))
    import plugins_host

    real = plugins_host._import_entry("pricing", "test", ENTRY)
    real_host = FakeHost()
    real.register(real_host)
    check("loads through plugins_host._import_entry",
          list(real_host.tools) == [TOOL]
          and json.loads(real_host.tools[TOOL]["handler"]({"gia_von": 120000}, real_host))["gia_niem_yet"] == 172000)
else:
    print("skip NAOTA loader check (NAOTA_OS_DIR not set)")

if problems:
    print(f"\nFAIL - test_pricing: {len(problems)} check(s) failed")
    sys.exit(1)
print("\nOK - test_pricing: all checks pass")
