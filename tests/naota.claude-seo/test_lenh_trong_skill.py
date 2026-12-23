"""Câu lệnh in trong các skill của naota.claude-seo phải tới được trình khởi chạy của tác giả.

Skill và script do AgriciDaniel viết (claude-seo, MIT). Xem GHI-CONG.md.

Ba tình huống NAOTA có thể tạo ra:
  A. bộ não đã thay chuỗi ${CLAUDE_SKILL_DIR} bằng thư mục thật, và đang đứng ở một thư mục bất kỳ;
  B. chuỗi còn nguyên nhưng CLAUDE_SKILL_DIR là biến môi trường;
  C. chuỗi còn nguyên, biến không có, và đang đứng ở gốc bộ não.
Không tình huống nào có CLAUDE_PLUGIN_ROOT.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

for _luong in (sys.stdout, sys.stderr):
    _luong.reconfigure(encoding="utf-8", errors="replace")

GOC_KHO = Path(__file__).resolve().parents[2]
GOI = GOC_KHO / "packs" / "naota.claude-seo"
CAU_HINH = GOC_KHO / "theo-goc" / "naota.claude-seo.json"
BIEN = "${CLAUDE_SKILL_DIR}"
DUOI_LENH = "scripts/claude-seo"
LOI_CHAO = "Claude SEO managed Python runtime"

dat, truot = 0, []


def kiem(mo_ta, dung, chi_tiet=""):
    global dat
    if dung:
        dat += 1
    else:
        truot.append(mo_ta)
        print(f"TRƯỢT {mo_ta}" + (f"\n      {str(chi_tiet)[:900]}" if chi_tiet != "" else ""))


def lenh_goi(dong):
    """Phần của một dòng tính từ đầu lệnh tới hết đường dẫn trình khởi chạy. None nếu dòng không gọi nó."""
    i = dong.find(DUOI_LENH)
    if i < 0:
        return None
    het = i + len(DUOI_LENH)
    if dong[het:het + 1] not in ('"', "'", " ", "", "`"):
        return None                                   # là tên tệp khác, ví dụ scripts/claude-seo.ps1
    if dong[het:het + 1] in ('"', "'"):
        het += 1
    dau = dong[:het].lstrip()
    dau = re.sub(r"^(?:[-*>]\s+|\d+\.\s+|\$\s+)+", "", dau)    # gạch đầu dòng, dấu nhắc lệnh
    if dau.count("`") % 2:                             # lệnh nằm trong `...` giữa một câu văn
        dau = dau[dau.rfind("`") + 1:]
    return dau.strip() or None


def moi_lenh(thu_muc_skill):
    """Mọi cách gọi trình khởi chạy in trong các tệp .md của một skill."""
    ra = []
    for tep in sorted(thu_muc_skill.rglob("*.md")):
        for dong in tep.read_text(encoding="utf-8", errors="replace").splitlines():
            lenh = lenh_goi(dong)
            if lenh and lenh not in ra:
                ra.append(lenh)
    return ra


def cai_vao_bo_nao(dich):
    """Chép skill như NAOTA cài: <bộ não>/skills/<tên>/, mọi tệp quyền 0644."""
    shutil.copytree(GOI / "skills", dich / "skills")
    for tep in (dich / "skills").rglob("*"):
        if tep.is_file():
            tep.chmod(0o644)


def chay(lenh, o, them=None):
    moi_truong = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
    moi_truong.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}, **(them or {}))
    try:
        r = subprocess.run(["bash", "-c", lenh + " --help"], cwd=o, env=moi_truong, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
    except subprocess.TimeoutExpired:
        return False, "quá 180 giây"
    return r.returncode == 0 and LOI_CHAO in r.stdout, f"mã {r.returncode}: {(r.stderr or r.stdout).strip()[-300:]}"


def ba_tinh_huong(lenh, skill, nao, cho_khac):
    """Tên các tình huống mà lệnh KHÔNG chạy được."""
    that = (nao / "skills" / skill).as_posix()
    hong = []
    for ten, cau, o, them in (
            ("A", lenh.replace(BIEN, that), cho_khac, None),
            ("B", lenh, cho_khac, {"CLAUDE_SKILL_DIR": that}),
            ("C", lenh, nao, None)):
        duoc, vi_sao = chay(cau, o, them)
        if not duoc:
            hong.append(f"{ten} ({vi_sao})")
    return hong


def kiem_tinh():
    """Những điều kiểm được mà không cần chạy gì."""
    cau_hinh = json.loads(CAU_HINH.read_text(encoding="utf-8"))
    bo_qua = set(cau_hinh["lay"][0].get("bo_qua") or [])
    skills = sorted(p.name for p in (GOI / "skills").iterdir() if (p / "SKILL.md").is_file())
    kiem("gói có skill seo và trình khởi chạy của tác giả nằm trong đó", (GOI / "skills" / "seo" / DUOI_LENH).is_file(), skills[:5])
    kiem("hai skill cần phần mở rộng của tác giả không nằm trong gói", not bo_qua & set(skills), bo_qua & set(skills))

    bien_plugin, thieu, so_duong = [], [], 0
    for tep in sorted((GOI / "skills").rglob("*.md")):
        chu = tep.read_text(encoding="utf-8", errors="replace")
        skill = tep.relative_to(GOI / "skills").parts[0]
        if re.search(r"CLAUDE_PLUGIN_ROOT\}?[/\\]", chu):
            bien_plugin.append(tep.relative_to(GOI).as_posix())
        for m in re.finditer(re.escape(BIEN) + r"(/[A-Za-z0-9_./-]+)", chu):
            duong = m[1].rstrip("./")
            if chu[m.end():m.end() + 1] in ("<", "*", "{", "$", "["):
                continue                               # mẫu có chỗ điền, không phải một tệp cụ thể
            dich = Path(os.path.normpath(GOI / "skills" / skill / duong.lstrip("/")))
            so_duong += 1
            trong_goi = dich.relative_to(GOI / "skills").parts if dich.is_relative_to(GOI / "skills") else ()
            if trong_goi and trong_goi[0] in bo_qua:
                continue                               # trỏ sang skill cố ý không lấy
            if not dich.exists():
                thieu.append(f"{tep.relative_to(GOI).as_posix()} -> {duong}")
    kiem("không tệp .md nào dùng biến chỉ có ở plugin làm đường dẫn", not bien_plugin, bien_plugin)
    kiem("mọi đường dẫn viết qua ${CLAUDE_SKILL_DIR} đều trỏ tới tệp có trong gói", not thieu, thieu[:8])
    kiem("có đường dẫn để kiểm (nếu là 0 thì phép kiểm trên vô nghĩa)", so_duong > 0, so_duong)
    return cau_hinh, skills


def kiem_chay(cau_hinh, skills):
    """Chạy thật: skill nào nhắc trình khởi chạy thì phải có lệnh chạy được trong cả ba tình huống."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
        nao = Path(tam) / "Bộ não có dấu cách"
        cho_khac = Path(tam) / "chỗ khác"
        cho_khac.mkdir()
        cai_vao_bo_nao(nao)

        co_goi, da_thu = 0, {}
        for skill in skills:
            lenh = moi_lenh(GOI / "skills" / skill)
            nhac = any(DUOI_LENH in t.read_text(encoding="utf-8", errors="replace") for t in (GOI / "skills" / skill).rglob("*.md"))
            if not nhac:
                continue
            co_goi += 1
            # Tác giả còn in vài cách gọi cho kiểu cài khác (chạy từ thư mục repo, cài vào ~/.claude). Những cách đó
            # không dành cho NAOTA. Lệnh dành cho NAOTA là lệnh viết qua ${CLAUDE_SKILL_DIR}: tất cả phải chạy được.
            cua_naota = [c for c in lenh if BIEN in c]
            loi = {}
            for cau in cua_naota:
                loi[cau] = da_thu.setdefault((skill, cau), ba_tinh_huong(cau, skill, nao, cho_khac))
            kiem(f"{skill}: có lệnh gọi trình khởi chạy viết cho NAOTA, và lệnh nào như vậy cũng chạy được",
                 bool(cua_naota) and not any(loi.values()), {c: h for c, h in loi.items() if h} or f"không có lệnh nào dùng {BIEN}")
        kiem("có ít nhất một skill gọi trình khởi chạy", co_goi > 0)

        # Cấu hình đồng bộ: áp các cặp thay thế lên chính cách viết của tác giả, kết quả cũng phải chạy được.
        # Nhờ vậy sửa cấu hình sai là thấy đỏ ngay, không phải chờ tới lúc dựng lại gói.
        cap = cau_hinh["lay"][0].get("viet_lai") or []
        mau = [c["cu"] for c in cap]
        sau = []
        for cau in mau:
            for c in cap:
                cau = cau.replace(c["cu"], c["moi"])
            sau.append(cau)
        kiem("cấu hình: thay xong không còn biến chỉ có ở plugin", not any("CLAUDE_PLUGIN_ROOT" in s for s in sau), sau)
        kiem("cấu hình: chuỗi để Claude Code thay vẫn còn", all(BIEN in s for s in sau), sau)
        lenh_moi = [s for s in map(lenh_goi, sau) if s]
        kiem("cấu hình: có cặp dành cho trình khởi chạy", bool(lenh_moi), sau)
        for cau in lenh_moi:
            hong = ba_tinh_huong(cau, "seo-page" if "seo-page" in skills else skills[0], nao, cho_khac)
            kiem("cấu hình: lệnh sau khi thay chạy được trong cả ba tình huống", not hong, hong)


if __name__ == "__main__":
    cau_hinh, skills = kiem_tinh()
    if shutil.which("bash") is None:
        print("Máy không có bash: bỏ qua phần chạy lệnh, chỉ kiểm phần tĩnh.")
    else:
        kiem_chay(cau_hinh, skills)
    print(f"lệnh trong skill claude-seo: đạt {dat}, trượt {len(truot)}")
    sys.exit(1 if truot else 0)
