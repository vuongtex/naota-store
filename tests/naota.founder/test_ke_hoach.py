"""founder-plan/compile.py: kết luận phải tính từ số liệu, không ai viết tay được.

Công cụ của Jake Schincariol (founder-skill, MIT), phát nguyên bản. Xem GHI-CONG.md.
"""
import tempfile
from pathlib import Path

from _khung import SKILLS, Bang, cau_tra_loi, ghi_json, ho_so_khach, quan_tra

CONG_CU = "founder-plan/compile.py"
b = Bang("kế hoạch")


def ket_luan(r):
    dong = [d for d in r.ra.splitlines() if d.startswith("Verdict:")]
    return dong[0].split(":", 1)[1].strip().rstrip(".") if dong else None


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
    tam = Path(tam)
    f = tam / "founder"
    f.mkdir()

    # ---- chưa có con số nào
    r = b.chay(CONG_CU, "--dir", f, "--check")
    b.kiem("thư mục trống: kết luận Incomplete, mã thoát khác 0", ket_luan(r) == "Incomplete" and r.ma != 0, (r.ma, r.ra[:200], r.loi[:200]))

    # ---- nhóm 3 người mua: 1 mua, 2 không. Có nhóm mua mà chưa có số liệu tiền thì vẫn là Incomplete.
    khach = ghi_json(tam / "khach.json", ho_so_khach())
    (tam / "chao.md").write_text("Trà sữa ít ngọt, 32 một ly.", encoding="utf-8")
    b.chay("founder-consumer/panel.py", "--dir", f / "panel", "init", "--customer", khach, "--pitch", tam / "chao.md", "--n", 3, "--seed", 5)
    for ma, mua in (("P001", True), ("P002", False), ("P003", False)):
        ghi_json(f / "panel" / "answers" / f"{ma}.json", cau_tra_loi(ma, mua, "need" if mua else "habit"))
    r = b.chay("founder-consumer/panel.py", "--dir", f / "panel", "tally")
    b.kiem("đếm nhóm mua: 1 trên 3", r.ma == 0 and (f / "panel" / "results.json").is_file(), (r.ma, r.loi))
    r = b.chay(CONG_CU, "--dir", f, "--check")
    b.kiem("có người mua nhưng chưa có số liệu tiền: vẫn Incomplete", ket_luan(r) == "Incomplete" and r.ma != 0, r.ra[:300])

    # ---- thêm số liệu của quán trà (lãi, hoà vốn 10 ly trong sức bán 40 ly)
    ghi_json(f / "numbers.json", quan_tra())
    r = b.chay(CONG_CU, "--dir", f, "--check")
    b.kiem("quán có lãi, 1 trên 3 người mua, mốc mặc định 25%: Profitable, mã thoát 0", ket_luan(r) == "Profitable" and r.ma == 0, r.ra[:400])
    r = b.chay(CONG_CU, "--dir", f, "--check", "--min-buy-rate", "0.34")
    b.kiem("nâng mốc lên 34%: Not yet, mã thoát khác 0, có nêu con số 1 trên 3",
           ket_luan(r) == "Not yet" and r.ma != 0 and "1 of 3" in r.ra, r.ra[:400])
    r = b.chay(CONG_CU, "--dir", f, "--check", "--min-buy-rate", "0.33")
    b.kiem("mốc 33% thì 1 trên 3 vẫn đạt", ket_luan(r) == "Profitable" and r.ma == 0, r.ra[:300])
    b.kiem("--check không ghi bản kế hoạch", not (f / "business-plan.md").exists())

    # ---- ghi bản kế hoạch
    r = b.chay(CONG_CU, "--dir", f)
    ban = (f / "business-plan.md").read_text(encoding="utf-8") if (f / "business-plan.md").is_file() else ""
    b.kiem("ghi business-plan.md, kết luận ở ngay đầu", r.ma == 0 and "Verdict: Profitable" in ban.replace("*", "")[:300], (r.ma, ban[:200]))
    b.kiem("bản kế hoạch mang số của quán và nói người mua là giả lập", "Quán trà đầu ngõ" in ban and "9,000" in ban and "imulated" in ban)
    b.kiem("bản kế hoạch kể những phần chưa làm (hội đồng, đối thủ, giá...)",
           all(s in ban for s in ("founder-board", "founder-competitors", "founder-pricing")), ban[-600:])
    khac = tam / "ban-khac.md"
    r = b.chay(CONG_CU, "--dir", f, "--out", khac)
    b.kiem("--out ghi ra chỗ khác", r.ma == 0 and khac.is_file())

    # ---- từng phép kiểm tiền hỏng thì kết luận đổi theo
    hong = {
        "bán bằng giá vốn": quan_tra(price=16),
        "năm đầu lỗ (bán 6 ly một ngày)": quan_tra(plan_per_day=6),
        "hoà vốn vượt sức bán (chỉ bán được 8 ly một ngày)": quan_tra(capacity_per_day=8, plan_per_day=8),
    }
    for ten, de in hong.items():
        ghi_json(f / "numbers.json", de)
        r = b.chay(CONG_CU, "--dir", f, "--check")
        b.kiem(f"{ten}: Not yet", ket_luan(r) == "Not yet" and r.ma != 0, r.ra[:400])

    # ---- công cụ tìm phần tính tiền ở thư mục skill bên cạnh, dù đứng ở đâu mà gọi
    ghi_json(f / "numbers.json", quan_tra())
    r = b.chay(CONG_CU, "--dir", f, "--check", o=tam)
    b.kiem("gọi từ thư mục khác vẫn tính được", ket_luan(r) == "Profitable", (r.ma, r.loi[:300]))
    b.kiem("phần tính tiền nằm ở skill bên cạnh", (SKILLS / "founder-cfo" / "unit_economics.py").is_file())

b.xong()
