"""founder-consumer/panel.py: sổ sách của nhóm người mua giả lập.

Công cụ của Jake Schincariol (founder-skill, MIT), phát nguyên bản. Xem GHI-CONG.md.
Điều quan trọng nhất: công cụ không bao giờ trả lời thay người mua, và không đếm câu trả lời hỏng.
"""
import json
import tempfile
from collections import Counter
from pathlib import Path

from _khung import Bang, cau_tra_loi, ghi_json, ho_so_khach

CONG_CU = "founder-consumer/panel.py"
b = Bang("người mua")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
    tam = Path(tam)
    khach = ghi_json(tam / "khach.json", ho_so_khach())
    loi_chao = tam / "loi-chao.md"
    loi_chao.write_text("Trà sữa ít ngọt, 32 một ly, lấy sau 3 phút.", encoding="utf-8")

    def panel(thu_muc, *doi_so, vao=None):
        return b.chay(CONG_CU, "--dir", tam / thu_muc, *doi_so, vao=vao)

    def chia(thu_muc, so_nguoi, hat):
        r = panel(thu_muc, "init", "--customer", khach, "--pitch", loi_chao, "--n", so_nguoi, "--seed", hat)
        tep = tam / thu_muc / "personas.json"
        return r, (json.loads(tep.read_text(encoding="utf-8")) if tep.is_file() else [])

    # ---- chia người: cùng hạt giống thì cùng người, đúng tỉ lệ nhóm
    r, a = chia("a", 18, 31)
    b.kiem("chia được 18 người, mã P001 tới P018", r.ma == 0 and [p["id"] for p in a] == [f"P{i:03d}" for i in range(1, 19)], r.loi)
    _, a2 = chia("a2", 18, 31)
    _, khac = chia("khac", 18, 32)
    b.kiem("cùng hồ sơ, cùng số người, cùng hạt giống: đúng những người đó", a == a2 and bool(a))
    b.kiem("hạt giống khác: người khác", bool(khac) and khac != a)
    # Tỉ lệ 7 và 2 trên 18 người là 14 và 4.
    b.kiem("18 người chia theo tỉ lệ 7 và 2 thành 14 và 4",
           Counter(p["segment"] for p in a) == {"nhân viên văn phòng": 14, "chủ tiệm gần đó": 4}, Counter(p["segment"] for p in a))
    _, le = chia("le", 10, 31)
    dem = Counter(p["segment"] for p in le)
    # 10 người theo tỉ lệ 7 và 2 là 7,78 và 2,22: làm tròn thành 8 và 2.
    b.kiem("10 người chia thành 8 và 2, không ai bị rơi mất", dem == {"nhân viên văn phòng": 8, "chủ tiệm gần đó": 2}, dem)
    b.kiem("thu nhập mỗi người nằm trong khoảng của nhóm mình", all(
        (24000 <= p["income"] <= 36000) if p["segment"] == "nhân viên văn phòng" else (40000 <= p["income"] <= 60000) for p in a),
        [(p["segment"], p["income"]) for p in a][:4])

    r = panel("thieu", "init", "--customer", ghi_json(tam / "thieu.json", {"business": "Quán trà"}), "--pitch", loi_chao)
    b.kiem("hồ sơ khách thiếu mục: thoát mã 2, không chia ai", r.ma == 2 and not (tam / "thieu" / "personas.json").exists(), (r.ma, r.loi))

    # ---- nhóm 5 người để theo dõi câu trả lời
    r, nam = chia("nam", 5, 8)
    goc = tam / "nam"
    r = panel("nam", "prompts", "--wave", 2)
    de = sorted((goc / "briefs").glob("*.md"))
    b.kiem("viết đủ 5 đề, chia đợt 2 người", r.ma == 0 and len(de) == 5 and "3 waves" in r.ra, r.ra[:200])
    chu_de = de[0].read_text(encoding="utf-8") if de else ""
    b.kiem("đề mang lời chào hàng và hồ sơ của đúng người đó",
           "Trà sữa ít ngọt" in chu_de and nam[0]["name"] in chu_de and "P001" in chu_de, chu_de[:200])
    b.kiem("chưa ai trả lời thì chưa có tệp câu trả lời nào", not list((goc / "answers").glob("*.json")))
    r = panel("nam", "tally")
    b.kiem("chưa có câu trả lời: không chịu đếm, không ghi kết quả", r.ma != 0 and not (goc / "results.json").exists(), (r.ma, r.ra[:200]))
    r = panel("nam", "check")
    b.kiem("check kể đủ 5 người còn thiếu", r.ma == 1 and all(f"P00{i}" in r.ra for i in range(1, 6)), r.ra)

    # ---- nhận câu trả lời: đúng thì giữ, sai thì từ chối và không giữ
    ghi_json(goc / "answers" / "P001.json", cau_tra_loi("P001", True))
    r = panel("nam", "save", "P002", vao="Đây là câu trả lời của tôi:\n" + json.dumps(cau_tra_loi("P002", False, "price"), ensure_ascii=False))
    b.kiem("save nhận câu trả lời dán kèm lời dẫn", r.ma == 0 and (goc / "answers" / "P002.json").is_file(), (r.ma, r.loi))
    tu_choi = {
        "lý do không có trong danh sách": ("P003", json.dumps(cau_tra_loi("P003", True, "thấy vui"), ensure_ascii=False)),
        "quyết định không phải đúng hoặc sai": ("P003", json.dumps(cau_tra_loi("P003", "có lẽ"), ensure_ascii=False)),
        "thiếu phần quyết định": ("P003", json.dumps({"id": "P003", "reason": "ừ"})),
        "không có JSON": ("P003", "Tôi sẽ mua."),
        "người không có trong nhóm": ("P041", json.dumps(cau_tra_loi("P041", True))),
    }
    for ten, (ma, chu) in tu_choi.items():
        r = panel("nam", "save", ma, vao=chu)
        b.kiem(f"save từ chối: {ten}", r.ma != 0 and not (goc / "answers" / f"{ma}.json").exists(), (r.ma, r.ra[:150], r.loi[:150]))

    # Hai tệp do agent phụ tự ghi thẳng mà hỏng: phải bị nêu tên và không được đếm.
    ghi_json(goc / "answers" / "P004.json", cau_tra_loi("P004", True, "vì thích"))
    ghi_json(goc / "answers" / "P005.json", cau_tra_loi("P005", "yes"))
    r = panel("nam", "check")
    b.kiem("check nêu P003 thiếu, P004 và P005 hỏng, không nêu người đã trả lời đúng",
           r.ma == 1 and all(m in r.ra for m in ("P003", "P004", "P005")) and "P001" not in r.ra and "P002" not in r.ra, r.ra)
    r = panel("nam", "prompts")
    b.kiem("người đã trả lời đúng không bị phát đề lại", r.ma == 0 and "P001=" not in r.ra and "P002=" not in r.ra and "P003=" in r.ra, r.ra[:300])

    r = panel("nam", "tally")
    kq_tep = goc / "results.json"
    kq = json.loads(kq_tep.read_text(encoding="utf-8")) if kq_tep.is_file() else {}
    b.kiem("đếm đúng 2 câu hợp lệ: 1 mua, 1 không", r.ma == 0 and (kq.get("dealt"), kq.get("answered"), kq.get("buys"), kq.get("passes")) == (5, 2, 1, 1)
           and kq.get("buy_rate") == 0.5, (r.ma, r.loi, kq))
    b.kiem("ba người không có câu trả lời hợp lệ được kể tên và nằm ngoài phép đếm",
           sorted(x[0] for x in kq.get("skipped") or []) == ["P003", "P004", "P005"], kq.get("skipped"))
    ly_do = {x[0]: x[1] for x in (kq.get("why_not") or []) + (kq.get("why_yes") or [])}
    b.kiem("lý do được đếm theo đúng câu trả lời", ly_do == {"price": 1, "need": 1}, ly_do)
    bao_cao = (goc / "results.md").read_text(encoding="utf-8") if (goc / "results.md").is_file() else ""
    b.kiem("bản kết quả nói rõ đây là người mua giả lập và ai bị bỏ ra", "imulated" in bao_cao and "P003" in bao_cao, bao_cao[:300])
    b.kiem("công cụ không tự ghi thêm câu trả lời nào", sorted(f.name for f in (goc / "answers").glob("*.json"))
           == ["P001.json", "P002.json", "P004.json", "P005.json"])
    r = panel("nam", "status")
    b.kiem("status báo 5 người, 2 đã trả lời", r.ma == 0 and "5" in r.ra and "2 answered" in r.ra, r.ra)

b.xong()
