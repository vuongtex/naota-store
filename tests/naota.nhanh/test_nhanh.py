"""Máy chủ MCP nhanh-mcp của kho: hỏi đơn, doanh thu, hàng tồn, khách trên một Nhanh.vn giả.

    python tests/naota.nhanh/test_nhanh.py

Cần node. Không có node thì báo một dòng rồi thoát 0. Không gọi ra mạng: máy chủ MCP được trỏ về 127.0.0.1.
NHANH_MCP_ENTRY=<tệp> để thử một tệp khởi động khác thay cho mcp-nguon/nhanh-mcp/index.js.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import _mcp_stdio as mcp
import _nhanh_gia as gia
from _nhanh_gia import KHOA, NGAY, SO, T0, dau_ngay_vn

for _luong in (sys.stdout, sys.stderr):
    _luong.reconfigure(encoding="utf-8", errors="replace")

KHO = Path(__file__).resolve().parents[2]
NGUON = KHO / "mcp-nguon" / "nhanh-mcp"
TEP_VAO = Path(os.environ.get("NHANH_MCP_ENTRY") or NGUON / "index.js")
TEP_KET_NOI = KHO / "packs" / "naota.nhanh" / "connectors" / "nhanh.json"

dat, truot = 0, []


def kiem(mo_ta, dung, chi_tiet=""):
    global dat
    if dung:
        dat += 1
    else:
        truot.append(mo_ta)
        print(f"TRƯỢT {mo_ta}" + (f"\n      {str(chi_tiet)[:700]}" if chi_tiet != "" else ""))


def chu(kq):
    return "".join(p.get("text", "") for p in (kq or {}).get("content") or [])


def json_cuoi(van_ban):
    """Khối JSON đi sau dòng tóm tắt của các tool trả danh sách."""
    dau = min([i for i in (van_ban.find("["), van_ban.find("{")) if i >= 0] or [0])
    cuoi = max(van_ban.rfind("]"), van_ban.rfind("}"))
    return json.loads(van_ban[dau:cuoi + 1])


def doc_json(van_ban):
    try:
        return json.loads(van_ban)
    except ValueError:
        return {}


def hoi(bien, *lenh, tep=None):
    """Một phiên MCP. Trả (kết quả từng lệnh, các lần Nhanh.vn giả được gọi trong phiên đó)."""
    _, _, kq, _ = mcp.phien(tep or TEP_VAO, bien, list(lenh))
    return kq, SO.lay()


def soi_goi(ten_tgz):
    """Nhờ công cụ của kho so các tệp .tgz của nhanh-mcp với mã nguồn. Gọi nó như một lệnh, thoát 0 là khớp.

    Chạy trong một bản kho thu nhỏ chỉ có nhanh-mcp, để lỗi của máy chủ MCP khác không làm test này đỏ theo.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
        nho = Path(tam) / "kho"
        shutil.copytree(KHO / "tools", nho / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(NGUON, nho / "mcp-nguon" / "nhanh-mcp", ignore=shutil.ignore_patterns("node_modules"))
        (nho / "mcp").mkdir()
        so = json.loads((KHO / "mcp" / "nguon.json").read_text(encoding="utf-8"))
        so["mcp"] = [m for m in so["mcp"] if m.get("ten") == "nhanh-mcp"]
        (nho / "mcp" / "nguon.json").write_text(json.dumps(so, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        for tep in (KHO / "mcp").glob("nhanh-mcp-*.tgz"):
            shutil.copy2(tep, nho / "mcp" / tep.name)
        r = subprocess.run([sys.executable, str(nho / "tools" / "mcp_dong_goi.py")], cwd=nho, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300,
                           env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    return r.returncode == 0 and ten_tgz in r.stdout, (r.returncode, (r.stdout + r.stderr)[-500:])


def main():
    may, goc = gia.mo_may()
    DU = {"NHANH_ACCESS_TOKEN": KHOA, "NHANH_APP_ID": "7001", "NHANH_BUSINESS_ID": "55",
          "NHANH_API_BASE": goc, "NHANH_TEST_SPACING_MS": "0"}

    def shop(ten, **them):
        return {**DU, "NHANH_BUSINESS_ID": ten, **them}

    ket_noi = json.loads(TEP_KET_NOI.read_text(encoding="utf-8"))

    # ============================================================ lời chào và danh sách tool
    tools, chao, _, loi = mcp.phien(TEP_VAO, DU, [])
    SO.lay()
    kiem("initialize trả tên máy chủ, bản quy định và khả năng tools",
         chao.get("serverInfo", {}).get("name") == "nhanh-mcp" and chao.get("protocolVersion") == "2025-03-26"
         and "tools" in chao.get("capabilities", {}), (chao, loi[-300:]))
    MONG = {
        "check_token": ({}, []),
        "get_orders": ({"fromDate": "string", "toDate": "string", "statuses": "array", "maxPages": "number"}, []),
        "get_revenue_report": ({"fromDate": "string", "toDate": "string"}, ["fromDate", "toDate"]),
        "get_top_products": ({"fromDate": "string", "toDate": "string", "top": "number"}, ["fromDate", "toDate"]),
        "get_inventory": ({"keyword": "string", "categoryId": "number", "maxPages": "number"}, []),
        "get_customers": ({"keyword": "string", "maxPages": "number"}, []),
    }
    kiem("tools/list có đúng sáu tool", set(tools) == set(MONG), sorted(tools))
    kiem("tool_meta.read của kết nối kể đúng sáu tool đó", set(ket_noi["tool_meta"]["read"]) == set(MONG), ket_noi["tool_meta"])
    kiem("tool dùng để thử kết nối có thật và không cần tham số",
         ket_noi["validate"]["tool"] in tools and ket_noi["validate"].get("args") == {})
    for ten, (thuoc_tinh, bat_buoc) in MONG.items():
        so_do = (tools.get(ten) or {}).get("inputSchema") or {}
        kieu = {k: v.get("type") for k, v in (so_do.get("properties") or {}).items()}
        kiem(f"{ten}: tham số, kiểu và mục bắt buộc",
             so_do.get("type") == "object" and kieu == thuoc_tinh and sorted(so_do.get("required") or []) == sorted(bat_buoc)
             and so_do.get("additionalProperties") is False, so_do)
        nhan = (tools.get(ten) or {}).get("annotations") or {}
        kiem(f"{ten}: ghi rõ là chỉ đọc", nhan.get("readOnlyHint") is True and nhan.get("destructiveHint") is False, nhan)
    kiem("statuses là danh sách số",
         ((tools.get("get_orders") or {}).get("inputSchema", {}).get("properties", {}).get("statuses") or {}).get("items") == {"type": "number"})
    bien_ket_noi = {f["env"] for f in ket_noi["auth"]["fields"]}
    kiem("kết nối hỏi đúng ba biến mà máy chủ đọc",
         bien_ket_noi == {"NHANH_ACCESS_TOKEN", "NHANH_APP_ID", "NHANH_BUSINESS_ID"}, bien_ket_noi)
    mo_ta = json.dumps(tools, ensure_ascii=False)
    kiem("không chỗ nào nói 45 ngày; get_orders nói 31 ngày",
         "45 ngày" not in mo_ta and "31 ngày" in (tools.get("get_orders") or {}).get("description", ""))

    # ============================================================ gửi gì lên Nhanh.vn
    kq, goi = hoi(DU, ("check_token", {}))
    kiem("check_token gọi đúng một lần tới /v3.0/app/checkaccesstoken", [g["route"] for g in goi] == ["/v3.0/app/checkaccesstoken"], goi)
    dau = goi[0] if goi else {}
    kiem("appId và businessId đi trên địa chỉ, khoá đi ở đầu Authorization, thân là JSON",
         dau.get("method") == "POST" and dau.get("query") == {"appId": "7001", "businessId": "55"}
         and dau.get("auth") == KHOA and dau.get("ctype", "").startswith("application/json"), dau)
    kiem("check_token trả khối data của Nhanh.vn", not kq[0].get("isError") and doc_json(chu(kq[0])).get("name") == "Shop Thử", kq)

    kq, goi = hoi(DU, ("get_orders", {"fromDate": "03/11/2026", "toDate": "04/11/2026", "statuses": [60, 63]}))
    kiem("get_orders đi theo con trỏ: hai trang", len(goi) == 2 and all(g["route"] == "/v3.0/order/list" for g in goi), goi)
    if len(goi) == 2:
        t1, t2 = goi[0]["body"], goi[1]["body"]
        kiem("trang đầu: lọc theo đầu và cuối ngày giờ Việt Nam, kèm trạng thái, 50 dòng, chưa có con trỏ",
             t1.get("filters") == {"createdAtFrom": T0, "createdAtTo": T0 + 2 * NGAY - 1, "statuses": [60, 63]}
             and t1.get("paginator") == {"size": 50}, t1)
        kiem("trang sau: chép nguyên paginator.next, giữ nguyên bộ lọc",
             t2.get("paginator") == {"size": 50, "next": {"id": 2}} and t2.get("filters") == t1.get("filters"), t2)
    van = chu(kq[0])
    kiem("get_orders báo số đơn rồi liệt kê đủ ba đơn", van.startswith("Có 3 đơn hàng")
         and [d["info"]["id"] for d in json_cuoi(van)] == [1, 2, 3], van[:300])

    kq, goi = hoi(DU, ("get_orders", {"maxPages": 1}))
    kiem("maxPages 1: dừng sau một trang, bộ lọc rỗng", len(goi) == 1 and goi[0]["body"] == {"filters": {}, "paginator": {"size": 50}}, goi)
    kiem("đọc chưa hết thì nói ngay ở đầu", chu(kq[0]).startswith("CHƯA ĐỦ DỮ LIỆU"), chu(kq[0])[:200])
    kq, _ = hoi(DU, ("get_orders", {}))
    kiem("không đưa ngày thì nói rõ là 31 ngày gần nhất", "31 ngày" in chu(kq[0]).split("\n")[0], chu(kq[0])[:200])

    kq, goi = hoi(DU, ("get_orders", {"toDate": "10/03/2026"}))
    kiem("chỉ đưa ngày cuối: hỏi 31 ngày tính tới ngày đó và nói ra ngày đầu",
         bool(goi) and goi[0]["body"]["filters"] == {"createdAtFrom": dau_ngay_vn(2026, 2, 8), "createdAtTo": dau_ngay_vn(2026, 3, 11) - 1}
         and "08/02/2026" in chu(kq[0]), (goi[:1], chu(kq[0])[:200]))

    kq, goi = hoi(DU, ("get_inventory", {"keyword": "Áo", "categoryId": 9, "maxPages": 1}))
    kiem("get_inventory gọi product/list, lọc theo name và categoryIds",
         len(goi) == 1 and goi[0]["route"] == "/v3.0/product/list"
         and goi[0]["body"] == {"filters": {"name": "Áo", "categoryIds": [9]}, "paginator": {"size": 50}}, goi)
    dong = json_cuoi(chu(kq[0]))
    kiem("get_inventory: tên cột và giá trị từng dòng", dong == [
        {"id": 7, "name": "Áo vàng", "code": "AV1", "totalStock": 12, "inventory": {"remain": 12}, "price": "100.000 VND"},
        {"id": 8, "name": "Mũ", "code": "", "totalStock": 4, "inventory": 4, "price": "N/A"},
    ], dong)

    kq, goi = hoi(DU, ("get_customers", {"keyword": "0901 234 567"}), ("get_customers", {"keyword": "lan"}))
    than = sorted(json.dumps(g["body"], sort_keys=True) for g in goi)
    kiem("get_customers gọi customer/list; từ khoá là số điện thoại thì thành filters.mobile",
         all(g["route"] == "/v3.0/customer/list" for g in goi) and than == sorted([
             json.dumps({"filters": {"mobile": "0901234567"}, "paginator": {"size": 100}}, sort_keys=True),
             json.dumps({"filters": {}, "paginator": {"size": 100}}, sort_keys=True)]), goi)
    theo_ten = json_cuoi(chu(kq[1]))
    kiem("từ khoá là tên thì tự lọc sau khi tải, giữ tên cột", theo_ten == [
        {"id": 11, "name": "Lan Anh", "phone": "0901234567", "email": "lan@example.com", "address": "HN",
         "totalOrders": 3, "totalMoney": "450.000 VND"}], theo_ten)
    for go in ("+84 901 234 567", "901234567"):
        _, goi = hoi(DU, ("get_customers", {"keyword": go}))
        kiem(f"số gõ kiểu {go} được hỏi theo dạng trong nước", [g["body"]["filters"] for g in goi] == [{"mobile": "0901234567"}], goi)

    # ============================================================ ngày tháng và khoảng 31 ngày
    kq, goi = hoi(DU, ("get_revenue_report", {"fromDate": "2026-01-01", "toDate": "31/03/2026"}))
    khoang = sorted({(g["body"]["filters"]["createdAtFrom"], g["body"]["filters"]["createdAtTo"]) for g in goi})
    dau_ky, cuoi_ky = dau_ngay_vn(2026, 1, 1), dau_ngay_vn(2026, 4, 1) - 1
    kiem("kỳ 90 ngày được hỏi thành ba khúc, mỗi khúc dưới 31 ngày, nối khít và phủ đúng kỳ",
         not kq[0].get("isError") and len(khoang) == 3 and khoang[0][0] == dau_ky and khoang[-1][1] == cuoi_ky
         and all(b - a < 31 * NGAY for a, b in khoang)
         and all(khoang[i][1] + 1 == khoang[i + 1][0] for i in range(len(khoang) - 1)), (khoang, chu(kq[0])[:200]))
    kiem("báo cáo doanh thu tải mỗi trang 100 dòng", bool(goi) and all(g["body"]["paginator"]["size"] == 100 for g in goi), goi[:1])

    kq, goi = hoi(DU, ("get_revenue_report", {"fromDate": "31/02/2026", "toDate": "01/03/2026"}),
                  ("get_top_products", {"fromDate": "hôm qua", "toDate": "01/03/2026"}))
    kiem("ngày không có thật hoặc không đọc được: từ chối trước khi gọi Nhanh.vn", all(k.get("isError") for k in kq) and not goi, kq)

    kq1, goi = hoi(shop("status"), ("get_revenue_report", {"fromDate": "01/01/2026", "toDate": "31/01/2026"}))
    mot = [g["body"]["filters"] for g in goi]
    kq2, goi = hoi(shop("status"), ("get_revenue_report", {"fromDate": "01/01/2026", "toDate": "01/02/2026"}))
    hai = [g["body"]["filters"] for g in goi]
    kiem("31 ngày vừa một lần hỏi, 32 ngày phải hai lần", len(mot) == 1 and len(hai) == 2
         and not kq1[0].get("isError") and not kq2[0].get("isError"), (mot, hai, chu(kq2[0])[:200]))
    kiem("khúc mới nhất được đọc trước", len(hai) == 2 and hai[0]["createdAtFrom"] > hai[1]["createdAtFrom"], hai)

    # ============================================================ báo cáo
    kq, _ = hoi(DU, ("get_revenue_report", {"fromDate": "03/11/2026", "toDate": "04/11/2026"}),
                ("get_top_products", {"fromDate": "03/11/2026", "toDate": "04/11/2026", "top": 1}))
    bc = doc_json(chu(kq[0]))
    kiem("báo cáo doanh thu có đủ các mục", set(bc) >= {"period", "totalOrders", "totalRevenue", "successOrders", "successRevenue",
                                                        "statusBreakdown", "dailyBreakdown"}, bc)
    kiem("doanh thu: tính mọi dòng hàng, đơn thành công tính riêng, trạng thái có tên",
         bc.get("totalOrders") == 3 and bc.get("totalRevenue") == "550.000 VND" and bc.get("successOrders") == 2
         and bc.get("successRevenue") == "500.000 VND" and bc.get("statusBreakdown") == {"Thanh cong": 2, "Khach huy": 1}, bc)
    kiem("doanh thu từng ngày theo ngày Việt Nam, xếp theo ngày", bc.get("dailyBreakdown") == [
        {"date": "03/11/2026", "revenue": "250.000 VND"}, {"date": "04/11/2026", "revenue": "300.000 VND"}], bc)
    top = json_cuoi(chu(kq[1]))
    kiem("hàng bán chạy xếp theo số lượng, giữ tên cột", top == [{"rank": 1, "name": "Áo vàng", "quantity": 5, "revenue": "500.000 VND"}], top)

    KY = {"fromDate": "01/11/2026", "toDate": "30/11/2026"}
    kq, _ = hoi(shop("status"), ("get_revenue_report", KY))
    bc = doc_json(chu(kq[0]))
    kiem("statusBreakdown dùng đúng tên không dấu mà quy trình đã lưu của khách so khớp",
         bc.get("statusBreakdown") == {**{v: 1 for v in gia.TEN_TRANG_THAI.values()}, "Status 99": 1}, bc.get("statusBreakdown"))
    kiem("báo cáo đọc đủ thì ghi complete: true và không có lời cảnh báo", bc.get("complete") is True and "note" not in bc, bc)
    kiem("báo cáo giải thích doanh thu của nó gồm gì",
         all(w in bc.get("revenueMeaning", "") for w in ("chiết khấu", "vận chuyển", "VAT", "đơn huỷ")), bc.get("revenueMeaning"))

    # ============================================================ đọc chưa hết thì phải nói
    kq, _ = hoi(shop("endless"), ("get_revenue_report", KY), ("get_top_products", KY), ("get_orders", {**KY, "maxPages": 2}))
    tho = chu(kq[0])
    bc = doc_json(tho)
    kiem("báo cáo doanh thu bị cắt: mở đầu bằng lời cảnh báo và ghi complete: false",
         bool(bc) and list(bc)[0] == "note" and "CHƯA ĐỦ" in bc["note"] and bc.get("complete") is False, tho[:400])
    kiem("báo cáo doanh thu đọc xa hơn 20 trang nhiều", bc.get("totalOrders") == 200, bc.get("totalOrders"))
    kiem("lời cảnh báo nêu ngày mà trước đó còn thiếu đơn", "22/11/2026" in bc.get("note", ""), bc.get("note"))
    kiem("hàng bán chạy và danh sách đơn bị cắt cũng mở đầu bằng lời cảnh báo",
         all(chu(k).startswith("CHƯA ĐỦ") for k in kq[1:]), [chu(k)[:200] for k in kq[1:]])
    kq, goi = hoi(shop("endless", NHANH_TEST_WALK_MS="300", NHANH_TEST_SPACING_MS="100"), ("get_revenue_report", KY))
    kiem("hết giờ thì dừng với báo cáo dở dang; các lần gọi cách nhau",
         2 <= len(goi) <= 5 and doc_json(chu(kq[0])).get("complete") is False, len(goi))
    kq, goi = hoi(shop("stuck"), ("get_inventory", {"maxPages": 30}))
    kiem("con trỏ đứng yên: dừng và báo là chưa đủ", len(goi) == 2 and "CHƯA ĐỦ" in chu(kq[0]), len(goi))

    # ============================================================ hàng tồn theo kho
    kq, _ = hoi(shop("stock"), ("get_inventory", {}))
    dong = json_cuoi(chu(kq[0]))
    kiem("inventory là nguyên giá trị Nhanh.vn trả, kể cả chi tiết từng kho",
         [d.get("inventory") for d in dong] == [gia.HANG_TON[0]["inventory"], gia.HANG_TON[1]["inventory"], 9, 6, 0], dong)
    kiem("totalStock là một con số", [d.get("totalStock") for d in dong] == [12, 4, 9, 6, None], dong)
    kq, _ = hoi(shop("empty"), ("get_inventory", {}))
    kiem("data là một đối tượng rỗng thì coi là không có dòng nào", chu(kq[0]).startswith("Có 0 "), chu(kq[0])[:200])

    # ============================================================ tìm khách
    hoi_ten = ["nguyen duc anh", "NGUYỄN ĐỨC", "duc.anh@example.com", "0000 0901", "00 0901"]
    kq, _ = hoi(shop("crowd"), *[("get_customers", {"keyword": k}) for k in hoi_ten])
    thay = [[c["id"] for c in json_cuoi(chu(k))] for k in kq]
    kiem("khách ở trang 11 vẫn tìm ra theo tên có dấu hay không dấu, theo email, theo một phần số điện thoại",
         thay == [[900, 901], [900, 901], [901], [901], [901]], thay)
    dong = json_cuoi(chu(kq[0])) or [{}, {}]
    kiem("tiền đã mua lấy từ totalAmount, kể cả khi bằng 0", [d.get("totalMoney") for d in dong] == ["1.250.000 VND", "0 VND"], dong)
    kiem("số đơn mà Nhanh.vn không cho thì ghi N/A và có giải thích",
         [d.get("totalOrders") for d in dong] == ["N/A", "N/A"] and "chưa mua" in chu(kq[0]), chu(kq[0])[:300])
    kiem("tìm đủ thì không có lời cảnh báo", thay[0] == [900, 901] and "CHƯA ĐỦ" not in chu(kq[0]))
    kq, goi = hoi(shop("hugecrowd"), ("get_customers", {"keyword": "không có ai"}))
    van = chu(kq[0])
    kiem("tìm theo tên đọc 40 trang, mỗi trang 100", len(goi) == 40 and all(g["body"]["paginator"]["size"] == 100 for g in goi), len(goi))
    kiem("tìm chưa hết thì nói khách vẫn có thể có trên Nhanh.vn",
         van.startswith("CHƯA ĐỦ") and "vẫn có thể có trên Nhanh.vn" in van, van[:300])

    # ============================================================ lỗi và giới hạn
    kq, _ = hoi(DU, ("get_orders", {"statuses": [999]}))
    loi_nhan = chu(kq[0])
    kiem("Nhanh.vn trả code 0: thành isError, có lý do, khoá bị che",
         kq[0].get("isError") is True and "ERR_400" in loi_nhan and KHOA not in loi_nhan and "***" in loi_nhan, loi_nhan)
    kq, goi = hoi({"NHANH_APP_ID": "7001", "NHANH_API_BASE": goc}, ("check_token", {}))
    kiem("thiếu khoá và mã cửa hàng: báo tên hai biến, chưa gọi đi đâu",
         kq[0].get("isError") is True and "NHANH_ACCESS_TOKEN" in chu(kq[0]) and "NHANH_BUSINESS_ID" in chu(kq[0]) and not goi, kq)

    # Chỉ thử phía được chấp nhận. Địa chỉ bị từ chối sẽ quay về máy thật của Nhanh.vn, mà test này không ra mạng.
    kq, goi = hoi({**DU, "NHANH_API_BASE": f"http://localhost:{may.server_port}/"}, ("check_token", {}))
    kiem("địa chỉ thử viết bằng tên localhost (có gạch chéo cuối) được nhận",
         not kq[0].get("isError") and [g["route"] for g in goi] == ["/v3.0/app/checkaccesstoken"], kq)
    ma_nguon = TEP_VAO.read_text(encoding="utf-8")
    kiem("chỉ cho đổi địa chỉ sang http trên chính máy này",
         "127\\.0\\.0\\.1|localhost|\\[::1\\]" in ma_nguon and 'LIVE_ORIGIN = "https://pos.open.nhanh.vn"' in ma_nguon)

    for ten in ("limit-429", "limit-ERR_429", "limit-ERR_EXCEEDED_RATE_LIMIT", "limit-http", "limit-html"):
        kq, _ = hoi(shop(ten), ("check_token", {}))
        loi_nhan = chu(kq[0])
        kiem(f"{ten}: được giải thích là gọi quá nhiều lần", kq[0].get("isError") is True and "gọi quá nhiều lần" in loi_nhan
             and (ten == "limit-html" or "15:32:00 ngày 05/12/2024" in loi_nhan), loi_nhan)
    _, goi = hoi(shop("limit-429"), ("check_token", {}))
    kiem("bị chặn vì gọi nhiều thì check_token không gọi thêm", len(goi) == 1, len(goi))

    # Nhanh.vn ghi trong tài liệu rằng checkaccesstoken cần secret key. Bị từ chối riêng ở đó chưa có nghĩa khoá hỏng.
    kq, goi = hoi(shop("needs-secret"), ("check_token", {}))
    kiem("check_token bị từ chối vì thiếu secret key: thử một lần đọc nhỏ để biết khoá còn dùng được",
         not kq[0].get("isError") and doc_json(chu(kq[0])).get("tokenWorks") is True and goi[-1]["route"] == "/v3.0/product/list", (goi, kq))
    kq, _ = hoi(shop("dead-token"), ("check_token", {}))
    kiem("khoá không đọc được gì thì báo là bị từ chối", kq[0].get("isError") is True, kq)
    huong_dan = json.dumps(ket_noi, ensure_ascii=False)
    kiem("hướng dẫn nối không gửi ai sang trang lấy khoá của bên thứ ba", "resproxy" not in huong_dan)

    # ============================================================ cắt dòng trên stdin
    def goi_ton(ma, tu_khoa):
        return json.dumps({"jsonrpc": "2.0", "id": ma, "method": "tools/call",
                           "params": {"name": "get_inventory", "arguments": {"keyword": tu_khoa}}}, ensure_ascii=False)

    LA = "Áo\u2028vàng\u2029x"
    dong, _ = mcp.phien_tho(TEP_VAO, DU, [(goi_ton(1, LA) + "\n").encode("utf-8")])
    goi = SO.lay()
    kiem("U+2028 và U+2029 nằm trong thông điệp không làm nó bị cắt đôi",
         [d.get("id") for d in dong] == [1] and bool(goi) and goi[0]["body"]["filters"]["name"] == LA, (dong, goi))
    dong, ra = mcp.phien_tho(TEP_VAO, DU, [(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "a\u2028b"}, ensure_ascii=False) + "\n").encode()])
    kiem("chiều ra thì hai ký tự đó được viết dạng thoát", len(dong) == 1 and "\u2028" in (dong[0].get("error") or {}).get("message", "")
         and "\u2028".encode() not in ra, ra)
    day = (goi_ton(3, "Mũ đỏ") + "\r\n\r\n" + goi_ton(4, "Đầm") + "\n" + goi_ton(5, "Ví")).encode("utf-8")
    cho = day.index("đ".encode()) + 1        # giữa một chữ dài hai byte
    dong, _ = mcp.phien_tho(TEP_VAO, DU, [day[:cho], day[cho:cho + 1], day[cho + 1:]])
    ten_hang = sorted({g["body"]["filters"]["name"] for g in SO.lay()})   # mỗi lệnh có thể tải hơn một trang
    kiem("chữ bị cắt giữa chừng, CRLF, dòng trống và dòng cuối không xuống dòng đều đọc được",
         sorted(d.get("id") or 0 for d in dong) == [3, 4, 5] and ten_hang == sorted(["Mũ đỏ", "Đầm", "Ví"]), (dong, ten_hang))

    # ============================================================ bản đóng gói mà khách tải
    goi_tin = json.loads((NGUON / "package.json").read_text(encoding="utf-8"))
    muc = next((m for m in json.loads((KHO / "mcp" / "nguon.json").read_text(encoding="utf-8"))["mcp"]
                if m.get("thu_muc") == "mcp-nguon/nhanh-mcp"), {})
    tgz = KHO / "mcp" / f"nhanh-mcp-{goi_tin['version']}.tgz"
    kiem("mcp/nguon.json ghi cùng số bản với package.json, và có tệp mang số bản đó",
         muc.get("phien_ban") == goi_tin["version"] and tgz.is_file(), (muc.get("phien_ban"), goi_tin.get("version")))
    kiem("gói không cần thư viện ngoài và có lệnh nhanh-mcp",
         not goi_tin.get("dependencies") and goi_tin.get("bin") == {"nhanh-mcp": "index.js"}, goi_tin)
    kiem("tệp .tgz có đúng sha256 đã ghi", tgz.is_file() and hashlib.sha256(tgz.read_bytes()).hexdigest() == muc.get("sha256"))
    kiem("công cụ đóng gói của kho xác nhận tệp .tgz khớp mã nguồn", *soi_goi(tgz.name))
    doi_so = ket_noi.get("args") or []
    kiem("kết nối chạy đúng tệp .tgz đó bằng lệnh nhanh-mcp",
         any(a.startswith("--package=") and a.endswith("/" + tgz.name) for a in doi_so) and doi_so[-1:] == ["nhanh-mcp"], doi_so)
    if tgz.is_file():
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam:
            with tarfile.open(tgz, "r:gz") as tar:
                tar.extractall(tam, filter="data")
            tools_goi, _, _, _ = mcp.phien(Path(tam) / "package" / "index.js", DU, [])
            SO.lay()
            kiem("index.js trong tệp .tgz đưa ra cùng sáu tool", set(tools_goi) == set(MONG), sorted(tools_goi))

    may.shutdown()


if __name__ == "__main__":
    if mcp.NODE is None:
        print("Máy không có node: bỏ qua test nhanh-mcp.")
        sys.exit(0)
    main()
    print(f"nhanh-mcp: đạt {dat}, trượt {len(truot)}")
    sys.exit(1 if truot else 0)
