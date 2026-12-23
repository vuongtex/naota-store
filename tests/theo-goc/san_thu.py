"""A throwaway store and author repos for the theo-goc tests. No network: git may only use files."""
import atexit
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
KHO_THAT = Path(os.environ.get("KHO_GOC") or GOC)       # where the sibling tools are


def gop_cong_cu(den: Path):
    """The tools as they sit together in the store: siblings first, then the files under test."""
    for o in (KHO_THAT, GOC):
        for t in (o / "tools").glob("*.py"):
            if o == GOC or t.name != "theo-goc.py":
                shutil.copyfile(t, den / t.name)


CONG_CU = GOC / "tools"
if not (CONG_CU / "dong-goi.py").exists():      # tested outside the store, with KHO_GOC set
    CONG_CU = Path(tempfile.mkdtemp(prefix="tgt-cc-"))
    atexit.register(shutil.rmtree, CONG_CU, True)
    gop_cong_cu(CONG_CU)
sys.path.insert(0, str(CONG_CU))

THE = {"name": {"vi": "Tiệm bánh", "en": "Bakery"}, "description": {"vi": "Nhào bột, nướng, bày quầy.", "en": "Knead, bake, display."},
       "category_label": {"vi": "Bán hàng", "en": "Sales"}, "category": "ban-hang", "author": "Lò Bánh Gió", "license": "MIT"}


def anh_png(mau: int) -> bytes:
    def khuc(loai, d):
        return struct.pack(">I", len(d)) + loai + d + struct.pack(">I", zlib.crc32(loai + d))
    return b"\x89PNG\r\n\x1a\n" + khuc(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) \
        + khuc(b"IDAT", zlib.compress(bytes([0, mau]))) + khuc(b"IEND", b"")


def loi_dan(ten: str, chu: str) -> str:
    return f"---\nname: {ten}\ndescription: Dạy cách {ten}.\n---\n{chu}\n"


def don(d: Path):
    def ep(ham, p, _):
        os.chmod(p, stat.S_IWRITE)
        ham(p)
    shutil.rmtree(d, onerror=ep)


class San:
    def __init__(self):
        self.goc = Path(tempfile.mkdtemp(prefix="tgt-"))
        self.kho, self.hub = self.goc / "kho", self.goc / "hub"
        for d in ("packs", "dist", "theo-goc/dich", "tools"):
            (self.kho / d).mkdir(parents=True)
        gop_cong_cu(self.kho / "tools")
        shutil.copyfile(KHO_THAT / "plan-names.json", self.kho / "plan-names.json")
        (self.kho / "mcp").mkdir()          # kiem-tra.py wants the list, even an empty one
        (self.kho / "mcp" / "nguon.json").write_text('{"mcp": []}\n', encoding="utf-8")
        (self.kho / "index.json").write_text(json.dumps(
            {"format": "naota-pack-index", "format_version": 1, "updated": "2026-02-02", "packs": []}), encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_", "THEO_GOC"))}
        (self.goc / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@example.invalid\n[core]\n\tautocrlf = false\n"
                                            "[uploadpack]\n\tallowFilter = true\n\tallowAnySHA1InWant = true\n"
                                            "[init]\n\tdefaultBranch = main\n")
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(self.goc / "gitconfig"), GIT_ALLOW_PROTOCOL="file",
                        THEO_GOC_GIT_GOC=self.hub.as_uri() + "/", PYTHONDONTWRITEBYTECODE="1")

    def dong(self):
        don(self.goc)

    def git(self, d, *lenh, vao=None):
        r = subprocess.run(["git", *lenh], cwd=d, env=self.env, input=vao, capture_output=True)
        assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
        return r.stdout.decode("utf-8").strip()

    def day(self, repo: str, tep=None, bo=()) -> str:
        """Commit files to an author repo, creating it the first time."""
        d = self.hub / f"{repo}.git"
        if not d.exists():
            d.mkdir(parents=True)
            self.git(d, "init", "-q")
        for p, chu in (tep or {}).items():
            (d / p).parent.mkdir(parents=True, exist_ok=True)
            (d / p).write_bytes(chu.encode("utf-8") if isinstance(chu, str) else chu)
        for p in bo:
            (d / p).unlink()
        self.git(d, "add", "-A")
        self.git(d, "commit", "-q", "--allow-empty", "-m", "x")
        return self.git(d, "rev-parse", "HEAD")

    def cau_hinh(self, ma: str, **them):
        v = {"repo": "lo-banh/bep", "ref": "main", "hien_thi": THE, "lay": [{"thu_muc": "mon", "kieu": "skills"}], **them}
        (self.kho / "theo-goc" / f"{ma}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")

    def chay(self, *lenh, **env):
        ra = self.goc / "ra.txt"
        ra.write_bytes(b"")
        r = subprocess.run([sys.executable, str(self.kho / "tools" / "theo-goc.py"), *lenh], cwd=self.goc,
                           env={**self.env, "GITHUB_OUTPUT": str(ra), **env}, capture_output=True)
        self.chu = (r.stdout + r.stderr).decode("utf-8", "replace")
        self.ra = dict(d.split("=", 1) for d in ra.read_text(encoding="utf-8").splitlines())
        return r.returncode

    def index(self) -> dict:
        return {p["id"]: p for p in json.loads((self.kho / "index.json").read_text(encoding="utf-8"))["packs"]}

    def anh_chup(self) -> dict:
        return {p.relative_to(self.kho).as_posix(): p.read_bytes() for p in self.kho.rglob("*")
                if p.is_file() and p.relative_to(self.kho).parts[0] in ("packs", "dist", "index.json")}
