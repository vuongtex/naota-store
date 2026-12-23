"""Một Nhanh.vn giả chạy trên chính máy này, để test máy chủ MCP mà không chạm tới mạng.

Nó ghi lại từng lần được gọi (cách gọi, đường dẫn, tham số, khoá, loại nội dung, thân JSON) và trả lời theo
"cửa hàng" ghi ở tham số businessId. Mỗi cửa hàng là một tình huống: hết trang, không bao giờ hết trang,
bị chặn vì gọi nhiều, khoá hỏng...
"""
import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

GIO_VN = timezone(timedelta(hours=7))
NGAY = 86400
KHOA = "nhanh-TOKEN-xyz-987"


def dau_ngay_vn(nam, thang, ngay):
    return int(datetime(nam, thang, ngay, tzinfo=GIO_VN).timestamp())


T0 = dau_ngay_vn(2026, 11, 3)

# Cửa hàng thường (businessId 55): ba đơn trên hai trang.
DON_TRANG_1 = [
    {"info": {"id": 1, "status": 60, "createdAt": T0 + 3600},
     "products": [{"productId": 7, "name": "Áo vàng", "price": "100000", "quantity": 2}]},
    {"info": {"id": 2, "status": 63, "createdAt": T0 + 3 * 3600},
     "products": [{"productId": 8, "productName": "Mũ", "price": 50000, "quantity": 1}]},
]
DON_TRANG_2 = [
    {"info": {"id": 3, "status": 60, "createdAt": T0 + NGAY + 60},
     "products": {"a": {"productId": 7, "name": "Áo vàng", "price": 100000, "quantity": 3}}},
]
# Tên trạng thái không dấu: các quy trình khách đã lưu so khớp theo đúng những chữ này.
TEN_TRANG_THAI = {
    42: "Dang dong goi", 43: "Cho thu gom", 40: "Da dong goi", 54: "Don moi", 55: "Dang xac nhan",
    56: "Da xac nhan", 57: "Cho khach xac nhan", 58: "Hang van chuyen huy", 59: "Dang chuyen", 60: "Thanh cong",
    61: "That bai", 63: "Khach huy", 64: "He thong huy", 68: "Het hang", 71: "Dang chuyen hoan",
    72: "Da chuyen hoan", 73: "Doi kho xuat hang", 74: "Xac nhan hoan",
}
TON_THEO_KHO = {"remain": 12, "available": 10, "shipping": 2,
                "depots": [{"id": 1, "remain": 5, "available": 4}, {"id": 2, "remain": 7, "available": 6}]}
HANG_TON = [
    {"id": 1, "name": "Áo", "prices": {"retail": 100000}, "inventory": TON_THEO_KHO},
    {"id": 2, "name": "Mũ", "inventory": {"depots": [{"id": 1, "remain": 3}, {"id": 2, "remain": 1}]}},
    {"id": 3, "name": "Tất", "inventory": 9},
    {"id": 4, "name": "Khăn", "remain": 6},
    {"id": 5, "name": "Dép"},
]


def nguoi(i, ten, **them):
    return {"id": i, "name": ten, "mobile": f"09{i:08d}", "email": "", **them}


def cua_hang_rieng(shop, duong, than):
    """Câu trả lời của các cửa hàng tình huống. None thì rơi về cửa hàng thường."""
    ke = (than.get("paginator") or {}).get("next") or {}
    loc = than.get("filters") or {}
    if shop == "endless" and duong == "/v3.0/order/list":
        # Không bao giờ hết trang: mỗi trang một đơn, đơn sau cũ hơn đơn trước một giờ.
        n = ke.get("id", 0)
        return {"code": 1, "data": [{"info": {"id": n, "status": 60, "createdAt": loc["createdAtTo"] - n * 3600},
                                     "products": [{"name": "Áo", "price": 1000, "quantity": 1}]}],
                "paginator": {"next": {"id": n + 1}}}
    if shop == "stuck":
        return {"code": 1, "data": [{"id": 1, "name": "Áo"}], "paginator": {"next": {"id": 5}}}
    if shop == "status":
        return {"code": 1, "data": [{"info": {"id": i, "status": st, "createdAt": T0}, "products": []}
                                    for i, st in enumerate([*TEN_TRANG_THAI, 99])], "paginator": {"next": None}}
    if shop == "stock":
        return {"code": 1, "data": HANG_TON, "paginator": {"next": []}}
    if shop == "empty":
        return {"code": 1, "data": {}}
    if shop in ("crowd", "hugecrowd"):
        # Mỗi trang ba người. "crowd" có 12 trang, người cần tìm ở trang 11. "hugecrowd" không bao giờ hết.
        trang = ke.get("id", 1)
        data = [nguoi(trang * 10 + k, f"Người {trang}-{k}") for k in range(3)]
        if trang == 11 and shop == "crowd":
            data[0] = nguoi(900, "Nguyễn Đức Ánh", totalAmount=1250000.0)
            data[1] = nguoi(901, "NGUYEN DUC ANH", email="Duc.Anh@Example.com", totalAmount=0)
        con = shop == "hugecrowd" or trang < 12
        return {"code": 1, "data": data, "paginator": {"next": {"id": trang + 1} if con else None}}
    if shop.startswith("limit-"):
        # Đúng hình dạng câu báo chặn trong tài liệu của Nhanh.vn: khoá `message`, không phải `messages`.
        return {"code": 0, "errorCode": {"limit-429": 429, "limit-html": "", "limit-http": ""}.get(shop, shop[6:]),
                "message": "Your app exceeded the API Rate Limit",
                "data": {"lockedSeconds": 10, "unlockedAt": 1733387520}}
    return None


def tra_loi(duong, than, shop="55"):
    """Câu trả lời soạn sẵn. order/list của cửa hàng thường có hai trang, còn lại một trang."""
    loc = than.get("filters") or {}
    if duong == "/v3.0/order/list" and "createdAtFrom" in loc:
        # Giới hạn có trong tài liệu: mỗi lần hỏi tối đa 31 ngày.
        if loc["createdAtTo"] - loc["createdAtFrom"] >= 31 * NGAY:
            return {"code": 0, "errorCode": "ERR_INVALID_FORM_FIELDS",
                    "messages": {"createdAtFrom": "chỉ hỗ trợ lấy đơn hàng trong 31 ngày"}}
    if shop == "dead-token" or (shop == "needs-secret" and duong.endswith("checkaccesstoken")):
        return {"code": 0, "errorCode": "ERR_400", "messages": ["thiếu secretKey"]}
    rieng = cua_hang_rieng(shop, duong, than)
    if rieng is not None:
        return rieng
    if duong == "/v3.0/app/checkaccesstoken":
        return {"code": 1, "data": {"businessId": 55, "name": "Shop Thử", "expiredAt": 1893456000}}
    if duong == "/v3.0/order/list":
        ke = (than.get("paginator") or {}).get("next")
        if loc.get("statuses") == [999]:
            return {"code": 0, "errorCode": "ERR_400", "messages": [f"token {KHOA} bị từ chối"]}
        if ke == {"id": 2}:
            return {"code": 1, "data": DON_TRANG_2}
        return {"code": 1, "data": DON_TRANG_1, "paginator": {"next": {"id": 2}}}
    if duong == "/v3.0/product/list":
        return {"code": 1, "data": [
            {"id": 7, "name": "Áo vàng", "code": "AV1", "price": 100000, "inventory": {"remain": 12}},
            {"idNhanh": 8, "name": "Mũ", "price": 0, "remain": 4},
        ], "paginator": {"next": {"id": 8}}}
    if duong == "/v3.0/customer/list":
        return {"code": 1, "data": [
            {"id": 11, "name": "Lan Anh", "mobile": "0901234567", "email": "lan@example.com",
             "address": "HN", "totalOrder": 3, "totalAmount": 450000.0},
            {"id": 12, "name": "Minh", "mobile": "0912345678", "email": "", "totalMoney": 0},
        ]}
    return {"code": 0, "errorCode": "NOT_FOUND", "messages": ["no route"]}


class SoGhi:
    """Sổ ghi các lần được gọi. lay() trả hết rồi xoá sổ."""

    def __init__(self):
        self._khoa, self._dong = threading.Lock(), []

    def them(self, dong):
        with self._khoa:
            self._dong.append(dong)

    def lay(self):
        with self._khoa:
            ra, self._dong = self._dong, []
        return ra


SO = SoGhi()


class _XuLy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def _gui(self, ma, loai, du_lieu):
        self.send_response(ma)
        self.send_header("Content-Type", loai)
        self.send_header("Content-Length", str(len(du_lieu)))
        self.end_headers()
        self.wfile.write(du_lieu)

    def _moi_cach(self):
        dia_chi = urlsplit(self.path)
        tham_so = dict(parse_qsl(dia_chi.query))
        tho = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            than = json.loads(tho.decode("utf-8")) if tho else {}
        except ValueError:
            than = {"_khong_phai_json": tho.decode("utf-8", "replace")}
        SO.them({"method": self.command, "route": dia_chi.path, "query": tham_so,
                 "auth": self.headers.get("Authorization"), "ctype": self.headers.get("Content-Type") or "", "body": than})
        shop = tham_so.get("businessId", "")
        if shop == "limit-html":
            return self._gui(429, "text/html; charset=utf-8", b"<html><body><h1>429 Too Many Requests</h1></body></html>")
        dap = json.dumps(tra_loi(dia_chi.path, than if isinstance(than, dict) else {}, shop), ensure_ascii=False).encode("utf-8")
        self._gui(429 if shop == "limit-http" else 200, "application/json; charset=utf-8", dap)

    do_POST = do_GET = do_PUT = _moi_cach


class _May(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128     # Windows mặc định chỉ giữ 5 kết nối chờ; máy chủ MCP gọi nhiều hơn thế cùng lúc

    def handle_error(self, request, client_address):
        # Máy chủ MCP tắt là các kết nối đang giữ bị ngắt ngang. Chuyện thường, không in ra cho rối.
        import sys
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def mo_may():
    """Mở máy giả trên một cổng trống của 127.0.0.1. Trả về (máy, địa chỉ gốc)."""
    may = _May(("127.0.0.1", 0), _XuLy)
    threading.Thread(target=may.serve_forever, daemon=True).start()
    return may, f"http://127.0.0.1:{may.server_port}"
