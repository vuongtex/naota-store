"""founder-pricing/van_westendorp.py: khoảng giá phải đi theo câu trả lời, không theo thứ gì khác.

Công cụ của Jake Schincariol (founder-skill, MIT), phát nguyên bản. Xem GHI-CONG.md.
"""
import csv
import tempfile
from pathlib import Path

from _khung import Bang, cau_tra_loi, gan, ghi_json

CONG_CU = "founder-pricing/van_westendorp.py"
b = Bang("khoảng giá")

# Bảy người, người sau trả lời cao hơn người trước 3 đồng ở cả bốn câu.
BAY_NGUOI = [(8 + 3 * i, 18 + 3 * i, 30 + 3 * i, 44 + 3 * i) for i in range(7)]


def ghi_csv(tep, hang, cot_thua=True):
    with open(tep, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow((["ai"] if cot_thua else []) + ["too_cheap", "cheap", "expensive", "too_expensive"])
        for i, h in enumerate(hang):
            w.writerow(([f"người {i}"] if cot_thua else []) + list(h))
    return tep


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
    tam = Path(tam)

    r = b.chay(CONG_CU, ghi_csv(tam / "goc.csv", BAY_NGUOI), "--json")
    goc = r.json() if r.ma == 0 else {}
    diem = goc.get("points") or {}
    b.kiem("đọc CSV có cột thừa, đếm đủ 7 người, không bỏ ai", r.ma == 0 and goc.get("n") == 7 and goc.get("dropped") == 0, (r.ma, r.loi, goc))
    # Người đứng giữa là người thứ tư: 17, 27, 39, 53.
    b.kiem("câu trả lời đứng giữa là của người thứ tư",
           goc.get("median") == {"too_cheap": 17.0, "cheap": 27.0, "expensive": 39.0, "too_expensive": 53.0}, goc.get("median"))
    b.kiem("khoảng chấp nhận chính là từ PMC tới PME", goc.get("range") == [diem.get("PMC"), diem.get("PME")], goc)
    b.kiem("OPP và IPP nằm trong khoảng chấp nhận",
           bool(diem) and all(diem["PMC"] <= diem[k] <= diem["PME"] for k in ("OPP", "IPP")), diem)
    b.kiem("khoảng giá nằm giữa câu thấp nhất và câu cao nhất", bool(diem) and 8 <= diem["PMC"] < diem["PME"] <= 62, diem)
    # Đáp số do chính công cụ in ra ngày 23/12/2026 với bảy người này; giữ làm mốc để biết khi nó đổi.
    moc = {"PMC": 21.02, "OPP": 26.06, "IPP": 32.99, "PME": 46.92}
    b.kiem("bốn điểm giá không lệch mốc quá 0,1", bool(diem) and all(gan(diem[k], v, 0.1) for k, v in moc.items()), diem)

    # Ai cũng trả lời cao thêm 100 đồng thì mọi điểm giá cao thêm đúng 100.
    cao = b.chay(CONG_CU, ghi_csv(tam / "cao.csv", [[v + 100 for v in h] for h in BAY_NGUOI]), "--json").json()
    b.kiem("mọi câu trả lời cộng 100 thì bốn điểm giá cộng 100",
           bool(diem) and all(gan(cao["points"][k], diem[k] + 100, 0.05) for k in diem), cao.get("points"))
    # Đổi sang loại tiền bằng một nửa giá trị (mọi số gấp đôi) thì các điểm giá cũng gấp đôi.
    doi = b.chay(CONG_CU, ghi_csv(tam / "doi.csv", [[v * 2 for v in h] for h in BAY_NGUOI], cot_thua=False), "--json").json()
    b.kiem("mọi câu trả lời gấp đôi thì bốn điểm giá gấp đôi",
           bool(diem) and all(gan(doi["points"][k], diem[k] * 2, 0.5) for k in diem), doi.get("points"))

    # Hai người trả lời hỏng: một người để giá "quá rẻ" cao hơn "quá đắt", một người bỏ trống một ô.
    lan = BAY_NGUOI + [(60, 40, 30, 20), (9, "", 31, 45)]
    r = b.chay(CONG_CU, ghi_csv(tam / "lan.csv", lan), "--json")
    co_hong = r.json() if r.ma == 0 else {}
    b.kiem("câu trả lời sai thứ tự và câu bỏ trống bị loại và được đếm", co_hong.get("n") == 7 and co_hong.get("dropped") == 2, co_hong)
    b.kiem("loại xong thì kết quả như khi không có hai người đó", co_hong.get("points") == diem, co_hong.get("points"))
    r = b.chay(CONG_CU, tam / "lan.csv")
    b.kiem("bản in thường nói rõ có 2 câu bị loại và đây là người mua giả lập",
           r.ma == 0 and "2 dropped" in r.ra and "imulated" in r.ra, r.ra[:300])

    # Thư mục câu trả lời của panel (mỗi người một tệp JSON) cho cùng kết quả với CSV.
    for i, h in enumerate(BAY_NGUOI):
        ghi_json(tam / "tra-loi" / f"P{i + 1:03d}.json", cau_tra_loi(f"P{i + 1:03d}", i % 2 == 0, gia=h))
    r = b.chay(CONG_CU, tam / "tra-loi", "--json")
    b.kiem("đọc thư mục câu trả lời của panel, ra cùng bốn điểm giá", r.ma == 0 and r.json().get("points") == diem, (r.ma, r.loi))

    # Đặt giá đang bán vào khoảng.
    for gia, cho in ((5, "below"), (30, "inside"), (300, "above")):
        r = b.chay(CONG_CU, tam / "goc.csv", "--price", gia)
        dong = [d for d in r.ra.splitlines() if "current price" in d]
        b.kiem(f"giá {gia} được xếp là {cho}", r.ma == 0 and len(dong) == 1 and cho in dong[0]
               and not any(k in dong[0] for k in ("below", "inside", "above") if k != cho), dong)

    ra = tam / "duong-gia.md"
    r = b.chay(CONG_CU, tam / "goc.csv", "--out", ra)
    b.kiem("--out ghi báo cáo ra tệp", r.ma == 0 and ra.is_file() and "PMC" in ra.read_text(encoding="utf-8"))

    # Không đủ người, hoặc đưa nhầm loại tệp: từ chối chứ không đoán.
    r = b.chay(CONG_CU, ghi_csv(tam / "it.csv", BAY_NGUOI[:4]))
    b.kiem("chỉ có 4 câu dùng được: thoát mã 2, không in khoảng giá", r.ma == 2 and r.loi.strip() and "PMC" not in r.ra, (r.ma, r.ra[:100], r.loi))
    r = b.chay(CONG_CU, ghi_csv(tam / "it2.csv", BAY_NGUOI[:4] + [(60, 40, 30, 20), (1, 2, "", 4)]))
    b.kiem("4 câu dùng được cộng 2 câu hỏng vẫn là chưa đủ", r.ma == 2, (r.ma, r.ra[:100]))
    (tam / "gia.txt").write_text("too_cheap,cheap,expensive,too_expensive\n1,2,3,4\n" * 6, encoding="utf-8")
    r = b.chay(CONG_CU, tam / "gia.txt")
    b.kiem("tệp không phải CSV hay thư mục: thoát mã 2", r.ma == 2 and r.loi.strip() and not r.ra.strip(), (r.ma, r.ra[:100]))

b.xong()
