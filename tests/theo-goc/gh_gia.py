"""Stand-in for the `gh` program: pull requests live in the JSON file named by GH_GIA."""
import json
import os
import re
import sys
from pathlib import Path

tep = Path(os.environ["GH_GIA"])
ds = json.loads(tep.read_text(encoding="utf-8")) if tep.exists() else []
a = sys.argv[1:]


def sau(co):
    return a[a.index(co) + 1] if co in a else None


def than():
    return Path(sau("--body-file")).read_text(encoding="utf-8") if "--body-file" in a else sau("--body")


assert a[0] == "pr", a
viec = a[1]
if viec == "list":
    if sau("--state") == "open":
        print(next((p["so"] for p in ds if p["mo"]), ""))
    else:
        dau = re.search(r"dau-van: \w+", sau("--jq")).group()
        print(sum(not p["mo"] and dau in p["than"] for p in ds))
elif viec == "create":
    if os.environ.get("GH_CAM"):
        raise SystemExit(os.environ["GH_CAM"])
    ds.append({"so": len(ds) + 1, "mo": True, "ten": sau("--title"), "than": than(), "sua": 0})
else:
    p = ds[int(a[2]) - 1]
    if viec == "edit":
        p.update(than=than(), ten=sau("--title") or p["ten"], sua=p["sua"] + 1)
    elif viec == "close":
        p["mo"] = False
    else:
        raise SystemExit(f"gh_gia: không biết {a}")
tep.write_text(json.dumps(ds), encoding="utf-8")
