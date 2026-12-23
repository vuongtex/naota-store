"""Runs the shell steps of .github/workflows/theo-goc.yml against a local store and a stand-in `gh`.

Needs bash and PyYAML; skipped without them."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from san_thu import GOC, San, anh_png, loi_dan  # noqa: E402

try:
    import yaml
except ImportError:
    yaml = None


def tim_bash():
    git = shutil.which("git")
    if os.name == "nt" and git:         # the bash of Windows itself is WSL
        for cha in Path(git).resolve().parents:
            if (cha / "bin" / "bash.exe").is_file():
                return str(cha / "bin" / "bash.exe")
        return None
    return shutil.which("bash")


BASH = tim_bash()
NHANH = "theo-goc/tu-dong"


@unittest.skipUnless(yaml and BASH, "cần bash và PyYAML")
class QuyTrinh(unittest.TestCase):
    def setUp(self):
        self.s, self.cam = San(), ""
        s = self.s
        self.addCleanup(s.dong)
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào."), "mon/mi/lo.png": anh_png(1), "LICENSE": "ok\n"})
        s.day("quan/tra", {"mon/tra/SKILL.md": loi_dan("tra", "Pha."), "mon/tra/am.png": anh_png(1), "LICENSE": "ok\n"})
        s.cau_hinh("naota.banh")
        s.cau_hinh("naota.tra", repo="quan/tra")
        assert s.chay() == 0, s.chu
        s.git(s.kho, "init", "-q")
        s.git(s.kho, "add", "-A")
        s.git(s.kho, "commit", "-q", "-m", "x")
        s.git(s.goc, "clone", "-q", "--bare", str(s.kho), "kho.git")
        self.xa = s.goc / "kho.git"
        (s.goc / "bin").mkdir()
        (s.goc / "bin" / "gh").write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" '
                                          f'"{(Path(__file__).parent / "gh_gia.py").as_posix()}" "$@"\n', newline="\n")
        (s.goc / "bin" / "gh").chmod(0o755)
        (s.goc / "bin" / "python").write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$@"\n', newline="\n")
        (s.goc / "bin" / "python").chmod(0o755)
        self.viec = yaml.safe_load((GOC / ".github/workflows/theo-goc.yml").read_text(encoding="utf-8"))["jobs"]["theo-goc"]

    def _thay(self, chu):
        """The few GitHub expressions the file uses."""
        def mot(m):
            e = m.group(1).strip()
            if e == "runner.temp":
                return self.s.goc.as_posix()
            _, buoc, _, khoa = e.split(".")
            return self.ra.get(buoc, {}).get(khoa, "")
        return re.sub(r"\$\{\{(.*?)\}\}", mot, chu)

    def _co_chay(self, dk, hong):
        if hong and "always()" not in dk:
            return False
        py = re.sub(r"steps\.(\w+)\.outputs\.(\w+)", lambda m: repr(self.ra.get(m[1], {}).get(m[2], "")), dk)
        py = py.replace("always()", "True").replace("&&", " and ").replace("||", " or ")
        return bool(eval(py)) if dk else True  # noqa: S307 - our own workflow file

    def ngay(self) -> bool:
        """One run of the workflow on a fresh clone; True when it ends green."""
        s, self.ra, hong, self.log = self.s, {}, False, ""
        lam = s.goc / f"lam{len(list(s.goc.glob('lam*')))}"
        s.git(s.goc, "clone", "-q", str(self.xa), str(lam))
        for b in self.viec["steps"]:
            if "pip install" in b.get("run", ""):
                continue            # no network here; this Python has PyYAML already
            if "run" not in b or not self._co_chay(b.get("if", ""), hong):
                continue
            out = s.goc / "out.txt"
            out.write_bytes(b"")
            env = {**s.env, "GITHUB_OUTPUT": out.as_posix(), "NHANH": NHANH, "GH_GIA": str(s.goc / "pr.json"),
                   "PYTHONUTF8": "1",
                   "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "chu/kho",
                   "GITHUB_STEP_SUMMARY": (s.goc / "tom-tat.md").as_posix(), "GH_CAM": self.cam, **{k: self._thay(v) for k, v in b.get("env", {}).items()}}
            lenh = f'export PATH="$(cd "{(s.goc / "bin").as_posix()}" && pwd):$PATH"\n' + b["run"]
            (s.goc / "buoc.sh").write_text(lenh, encoding="utf-8", newline="\n")
            r = subprocess.run([BASH, "--noprofile", "--norc", "-eo", "pipefail", (s.goc / "buoc.sh").as_posix()],
                               cwd=lam, env=env, capture_output=True)
            self.log += f"== {b.get('name')} ({r.returncode})\n" + (r.stdout + r.stderr).decode("utf-8", "replace")
            hong = hong or r.returncode != 0
            if "id" in b:
                self.ra[b["id"]] = dict(d.split("=", 1) for d in out.read_text(encoding="utf-8").splitlines())
        return not hong

    def pr(self):
        t = self.s.goc / "pr.json"
        return json.loads(t.read_text(encoding="utf-8")) if t.exists() else []

    def dau(self, nhanh):
        r = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/heads/{nhanh}"], cwd=self.xa, env=self.s.env,
                           capture_output=True, text=True)
        return r.stdout.strip()

    def test_mot_tuan(self):
        s = self.s
        truoc = self.dau("main")
        self.assertTrue(self.ngay(), self.log)
        self.assertEqual((self.dau("main"), self.dau(NHANH), self.pr()), (truoc, "", []), "ngày không có gì")

        # A picture goes out, words are offered.
        s.day("quan/tra", {"mon/tra/am.png": anh_png(2)})
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào lâu hơn.")})
        self.assertTrue(self.ngay(), self.log)
        self.assertNotEqual(self.dau("main"), truoc, self.log)
        chinh = s.git(self.xa, "show", "main:index.json")
        self.assertIn("naota-tra-1.0.1.zip", chinh)
        self.assertNotIn("naota-banh-1.0.1.zip", chinh)
        (p,) = self.pr()
        self.assertTrue(p["mo"] and "### naota.banh 1.0.1" in p["than"] and "naota.tra" not in p["than"], p)
        nhanh = self.dau(NHANH)

        self.assertTrue(self.ngay(), self.log)
        self.assertEqual((self.dau(NHANH), self.pr()), (nhanh, [p]), "lời mời y cũ thì để yên")

        # New words: same pull request, new content and new text. A broken repo turns the run red only.
        tra, giau = s.hub / "quan" / "tra.git", s.hub / "giau"
        tra.rename(giau)
        s.day("lo-banh/bep", {"mon/mi/them.md": "Rắc mè.\n"})
        self.assertFalse(self.ngay())
        (p,) = self.pr()
        self.assertIn("them.md", p["than"], self.log)
        self.assertNotEqual(self.dau(NHANH), nhanh)

        # Author takes it all back, but one repo is still broken: no proof for everything, keep the offer.
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào.")}, bo=["mon/mi/them.md"])
        self.assertFalse(self.ngay())
        self.assertTrue(self.pr()[0]["mo"])
        giau.rename(tra)
        self.assertTrue(self.ngay(), self.log)
        self.assertEqual((self.pr()[0]["mo"], self.dau(NHANH)), (False, ""), "đã rút lời mời")

        # Same words again: offered again. The owner closes it: not offered again.
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào lâu hơn.")})
        self.assertTrue(self.ngay(), self.log)
        ds = self.pr()
        self.assertEqual([x["mo"] for x in ds], [False, True])
        ds[1]["mo"] = False
        (s.goc / "pr.json").write_text(json.dumps(ds), encoding="utf-8")
        self.assertTrue(self.ngay(), self.log)
        self.assertEqual(self.pr(), ds)

    def test_kho_cam_actions_mo_pull_request(self):
        s = self.s
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào lâu hơn.")})
        self.cam = "pull request create failed: GraphQL: GitHub Actions is not permitted to create or approve pull requests"
        self.assertTrue(self.ngay(), self.log)
        nhanh = self.dau(NHANH)
        self.assertTrue(nhanh and not self.pr())
        self.assertRegex(self.log, r"::warning.*https://github\.com/chu/kho/compare/main\.\.\.theo-goc/tu-dong")
        self.assertIn("### naota.banh 1.0.1", (s.goc / "tom-tat.md").read_text(encoding="utf-8"))
        self.assertTrue(self.ngay(), self.log)
        self.assertEqual(self.dau(NHANH), nhanh, "không đẩy lại")
        self.assertIn("::warning", self.log)
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào.")})
        self.assertTrue(self.ngay(), self.log)
        self.assertEqual(self.dau(NHANH), "", "rút cả khi không có pull request")
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào nữa.")})
        self.cam = "HTTP 502"
        self.assertFalse(self.ngay(), "lỗi khác thì vẫn đỏ")

    def test_goi_moi_khai_ma_chua_co_trong_danh_muc(self):
        """The store checker is red until the new pack is in, which must not block the offer itself."""
        s, truoc = self.s, self.dau("main")
        s.day("vuon/rau", {"mon/rau/SKILL.md": loi_dan("rau", "Rửa."), "LICENSE": "ok\n"})
        s.cau_hinh("naota.rau", repo="vuon/rau")
        s.git(s.kho, "add", "-A")
        s.git(s.kho, "commit", "-q", "-m", "x")
        s.git(s.kho, "push", "-q", str(self.xa), "HEAD:main")
        self.assertNotEqual(self.dau("main"), truoc)
        s.day("quan/tra", {"mon/tra/am.png": anh_png(2)})
        self.assertFalse(self.ngay(), "phần tự phát hành bị chặn thì phải đỏ")
        self.assertNotIn("naota-tra-1.0.1.zip", s.git(self.xa, "show", "main:index.json"))
        self.assertIn("### naota.rau 1.0.0", self.pr()[0]["than"], self.log)
        self.assertNotIn("naota-tra-1.0.1.zip", s.git(self.xa, "show", f"{NHANH}:index.json"))


if __name__ == "__main__":
    unittest.main()
