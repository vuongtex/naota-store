"""founder-cfo/unit_economics.py: con số lãi lỗ phải đúng với đề bài.

Công cụ của Jake Schincariol (founder-skill, MIT), phát nguyên bản. Xem GHI-CONG.md.
"""
import tempfile
from pathlib import Path

from _khung import Bang, gan, ghi_json, quan_tra

CONG_CU = "founder-cfo/unit_economics.py"
b = Bang("tiền lãi")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
    tam = Path(tam)
    de = ghi_json(tam / "so.json", quan_tra())

    # ---- kế hoạch gốc
    r = b.chay(CONG_CU, de, "--json")
    so = r.json() if r.ma == 0 else {}
    b.kiem("chạy được và in JSON", r.ma == 0 and bool(so), r.loi)
    b.kiem("mỗi ly để lại 16, tức một nửa giá", gan(so.get("contribution"), 16) and gan(so.get("contribution_pct"), 0.5), so)
    b.kiem("phí của một ly là tổng các dòng phí", gan(so.get("variable_per_unit"), 16), so)
    b.kiem("lãi 25% doanh thu ở mức bán đã định", gan(so.get("margin_at_plan"), 0.25, 0.001), so)
    b.kiem("hoà vốn ở 10 ly một ngày", gan(so.get("breakeven_per_day"), 10), so)
    b.kiem("năm đầu thu 192000, lãi 48000", gan(so.get("year1_revenue"), 192000) and gan(so.get("year1_profit"), 48000), so)
    b.kiem("trừ vốn mở quán còn 39000", gan(so.get("year1_after_startup"), 39000), so)
    b.kiem("thu lại vốn ở tháng 3, cần sẵn 9000 tiền mặt", so.get("payback_month") == 3 and gan(so.get("cash_needed"), 9000), so)
    thang = so.get("months") or []
    b.kiem("đủ 12 tháng, mỗi tháng 500 ly và lãi 4000",
           len(thang) == 12 and all(gan(t["units"], 500) and gan(t["profit"], 4000) for t in thang), thang[:2])
    b.kiem("cột cộng dồn đi từ âm 5000 lên 39000",
           [round(t["cumulative"]) for t in thang[:3]] == [-5000, -1000, 3000] and round(thang[-1]["cumulative"]) == 39000 if thang else False)

    # ---- bản in cho người đọc và --out
    r = b.chay(CONG_CU, de)
    b.kiem("bản in thường nêu tên quán và con số hoà vốn", r.ma == 0 and "Quán trà đầu ngõ" in r.ra and "10" in r.ra, r.ra[:300])
    ra = tam / "bao-cao.md"
    r = b.chay(CONG_CU, de, "--out", ra)
    b.kiem("--out ghi báo cáo ra tệp", r.ma == 0 and ra.is_file() and "Quán trà đầu ngõ" in ra.read_text(encoding="utf-8"))

    # ---- thử "nếu như" mà không sửa tệp
    truoc = Path(de).read_bytes()
    nua = b.chay(CONG_CU, de, "--json", "--volume", "0.5").json()
    b.kiem("bán được một nửa: vừa hoà vốn, không bao giờ thu lại vốn",
           gan(nua.get("year1_profit"), 0) and nua.get("payback_month") is None and gan(nua.get("cash_needed"), 9000), nua)
    re = b.chay(CONG_CU, de, "--json", "--price", "16").json()
    b.kiem("bán bằng giá vốn: không có điểm hoà vốn, lỗ đủ 12 tháng phí cố định, có cảnh báo",
           re.get("breakeven_per_day") is None and gan(re.get("year1_profit"), -48000) and bool(re.get("flags")), re)
    b.kiem("giá vốn không đổi theo giá bán", gan(re.get("variable_per_unit"), 16) and gan(re.get("contribution"), 0), re)
    b.kiem("thử nếu như không sửa tệp đề bài", Path(de).read_bytes() == truoc)

    # ---- mấy tháng đầu bán chậm: tiền cần có phải tính cả các tháng lỗ
    # 3 tháng đầu 5 ly một ngày: 125 ly, để lại 2000, lỗ 2000 mỗi tháng. Sau đó 20 ly, lãi 4000.
    # Cộng dồn: -11000, -13000, -15000, rồi -11000, -7000, -3000, 1000. Đáy là 15000, dương lại ở tháng 7.
    cham = ghi_json(tam / "cham.json", quan_tra(ramp_per_day=[5, 5, 5] + [20] * 9))
    c = b.chay(CONG_CU, cham, "--json").json()
    b.kiem("bán chậm ba tháng: cần 15000 tiền mặt, không phải chỉ 9000 vốn mở quán", gan(c.get("cash_needed"), 15000), c.get("cash_needed"))
    b.kiem("bán chậm ba tháng: tháng 7 mới thu lại vốn, cả năm lãi 30000",
           c.get("payback_month") == 7 and gan(c.get("year1_profit"), 30000), {k: c.get(k) for k in ("payback_month", "year1_profit")})

    # ---- đề bài thiếu hoặc sai thì nói ra, không tự điền
    hong = {
        "thiếu giá bán": quan_tra(price=None),
        "một dòng phí không phải là số": quan_tra(variable=[{"label": "trà", "cost": "chín đồng"}]),
        "lịch bán năm đầu không đủ 12 tháng": quan_tra(ramp_per_day=[5, 10, 20]),
    }
    for ten, de_hong in hong.items():
        tep = ghi_json(tam / "hong.json", de_hong)
        ra = tam / "khong-duoc-co.md"
        r = b.chay(CONG_CU, tep, "--out", ra)
        b.kiem(f"{ten}: thoát mã 2, báo ở stderr, không in và không ghi báo cáo",
               r.ma == 2 and r.loi.strip() and not r.ra.strip() and not ra.exists(), (r.ma, r.ra[:200], r.loi[:200]))

b.xong()
