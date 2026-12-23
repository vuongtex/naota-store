"""Reads one commit of a GitHub repo straight from git's object store.

There is deliberately no checkout: a working copy depends on the machine (line endings, symlinks
turned into plain files), while the objects are exactly what the author committed. Trees come
first without file contents, then only the blobs somebody asks for.
"""
import hashlib
import os
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple

from tg_cau_hinh import MA_COMMIT, LoiGoi

HAN_CAY = 180        # seconds for commits and folder lists
HAN_TEP = 900        # seconds for file contents
_CO_GIT = os.name == "nt" and getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0
# Variables that would point git at some other repository when this runs inside a git hook.
_GAY_LAC = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR",
            "GIT_NAMESPACE", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX", "GIT_SHALLOW_FILE")


class Tep(NamedTuple):
    ma: str
    lien_ket: bool     # recorded by git as a symbolic link


def ma_blob(du_lieu: bytes) -> str:
    """The name git gives to these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(du_lieu) + du_lieu).hexdigest()


def _dung_han(tien_trinh):
    """git starts helpers for the network; end them too, or they keep running after us."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(tien_trinh.pid)], capture_output=True,
                       creationflags=_CO_GIT)
    else:
        try:
            os.killpg(tien_trinh.pid, signal.SIGKILL)
        except OSError:
            pass
    tien_trinh.kill()
    tien_trinh.wait()


class RepoGoc:
    def __init__(self, repo: str, thu_muc: Path):
        goc = os.environ.get("THEO_GOC_GIT_GOC") or "https://github.com/"
        self.repo, self.dir = repo, thu_muc
        self._dau, self._cay, self._hong = {}, {}, {}
        thu_muc.mkdir(parents=True)
        self._git("init", "-q", "--bare", ".")
        for khoa, gia_tri in (("remote.goc.url", f"{goc}{repo}.git"), ("remote.goc.promisor", "true"),
                              ("remote.goc.partialclonefilter", "blob:none"), ("gc.auto", "0"),
                              ("maintenance.auto", "false"), ("http.lowSpeedLimit", "500"),
                              ("http.lowSpeedTime", "40")):
            self._git("config", khoa, gia_tri)

    def _git(self, *lenh, vao=b"", han=60) -> bytes:
        env = {k: v for k, v in os.environ.items() if k not in _GAY_LAC}
        env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="", SSH_ASKPASS="",
                   GIT_NO_LAZY_FETCH="1", LC_ALL="C")
        # Files instead of pipes: a helper that outlives git would hold a pipe open and block us.
        with tempfile.TemporaryFile() as tin, tempfile.TemporaryFile() as ra, tempfile.TemporaryFile() as loi:
            tin.write(vao)
            tin.seek(0)
            try:
                p = subprocess.Popen(["git", "-c", "credential.helper=", *lenh], cwd=self.dir, env=env, stdin=tin,
                                     stdout=ra, stderr=loi, creationflags=_CO_GIT, start_new_session=os.name != "nt")
            except OSError as e:
                raise LoiGoi(f"không chạy được git: {e}") from None
            try:
                ma = p.wait(han)
            except subprocess.TimeoutExpired:
                _dung_han(p)
                raise LoiGoi(f"{self.repo}: git {lenh[0]} chờ quá {han} giây, bỏ") from None
            except BaseException:
                _dung_han(p)
                raise
            ra.seek(0)
            loi.seek(0)
            if ma:
                raise LoiGoi(f"{self.repo}: git {lenh[0]} báo lỗi: {loi.read().decode('utf-8', 'replace').strip()[-400:]}")
            return ra.read()

    def _tai_cay(self, dich: str) -> str:
        self._git("fetch", "-q", "--depth=1", "--filter=blob:none", "--no-tags", "--no-recurse-submodules",
                  "goc", dich, han=HAN_CAY)
        return self._git("rev-parse", "--verify", "FETCH_HEAD^{commit}").decode().strip()

    def dau_nhanh(self, ref: str) -> str:
        """Commit that `ref` (a branch, or a full commit id) stands for now."""
        if ref in self._hong:       # several packs may share a repo: wait for a dead one only once
            raise LoiGoi(self._hong[ref])
        if ref not in self._dau:
            try:
                self._dau[ref] = self._tai_cay(ref if MA_COMMIT.fullmatch(ref) else f"refs/heads/{ref}")
            except LoiGoi as e:
                self._hong[ref] = str(e)
                raise
        return self._dau[ref]

    def cay(self, commit: str) -> dict:
        """{path: Tep} for every file of a commit. A path git cannot show as UTF-8 is an error."""
        if commit in self._cay:
            return self._cay[commit]
        if commit not in self._dau.values():
            self._tai_cay(commit)
        ra = {}
        for dong in self._git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if not dong:
                continue
            dau, _, ten = dong.partition(b"\t")
            che_do, loai, ma = dau.decode().split()
            if loai == "blob":
                ra[ten.decode("utf-8", "surrogateescape")] = Tep(ma, che_do == "120000")
        self._cay[commit] = ra
        return ra

    def doc(self, cac_ma) -> dict:
        """{blob id: bytes}, fetched in one round trip."""
        can = sorted(set(cac_ma))
        if not can:
            return {}
        gui = ("\n".join(can) + "\n").encode()
        self._git("-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "--filter=blob:none", "--no-tags",
                  "--no-recurse-submodules", "--no-write-fetch-head", "--stdin", "goc", vao=gui, han=HAN_TEP)
        khoi, vi_tri, ra = self._git("cat-file", "--batch", vao=gui, han=HAN_TEP), 0, {}
        for ma in can:
            het = khoi.index(b"\n", vi_tri)
            dau = khoi[vi_tri:het].split()
            if len(dau) != 3 or dau[1] != b"blob":
                raise LoiGoi(f"{self.repo}: không tải được nội dung {ma}")
            dai = int(dau[2])
            ra[ma] = khoi[het + 1:het + 1 + dai]
            vi_tri = het + 1 + dai + 1
        return ra
