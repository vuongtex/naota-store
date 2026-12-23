"""Nói chuyện với một máy chủ MCP qua stdin/stdout, theo bản quy định 2025-03-26.

Mỗi thông điệp là một dòng JSON-RPC. Thứ tự một phiên: initialize, notifications/initialized, tools/list,
rồi các tools/call. https://modelcontextprotocol.io/specification
"""
import json
import os
import queue
import shutil
import subprocess
import threading
import time

BAN = "2025-03-26"
NODE = shutil.which("node")


def moi_truong(them):
    """Môi trường sạch: bỏ mọi biến NHANH_ đang có trên máy, rồi mới thêm biến của test."""
    sach = {k: v for k, v in os.environ.items() if not k.upper().startswith("NHANH_")}
    sach.update(them)
    return sach


class _May:
    def __init__(self, tep_vao, bien):
        self.p = subprocess.Popen([NODE, str(tep_vao)], env=moi_truong(bien), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.dong, self.loi, self.tho = queue.Queue(), [], bytearray()
        threading.Thread(target=self._doc_ra, daemon=True).start()
        threading.Thread(target=self._doc_loi, daemon=True).start()

    def _doc_ra(self):
        for dong in self.p.stdout:
            self.tho += dong
            self.dong.put(dong)
        self.dong.put(None)

    def _doc_loi(self):
        for dong in self.p.stderr:
            self.loi.append(dong.decode("utf-8", "replace"))

    def gui(self, thong_diep):
        self.p.stdin.write((json.dumps(thong_diep, ensure_ascii=False) + "\n").encode("utf-8"))
        self.p.stdin.flush()

    def cho(self, ma, han=120):
        """Đợi câu trả lời mang đúng mã. Hết hạn hoặc máy chủ tắt thì trả một lỗi giả để test nêu ra."""
        het = time.monotonic() + han
        while True:
            try:
                dong = self.dong.get(timeout=max(0.05, het - time.monotonic()))
            except queue.Empty:
                return {"error": {"message": f"không có trả lời cho mã {ma} sau {han} giây"}}
            if dong is None:
                return {"error": {"message": f"máy chủ tắt trước khi trả lời mã {ma}"}}
            try:
                thu = json.loads(dong.decode("utf-8"))
            except ValueError:
                continue
            if thu.get("id") == ma:
                return thu

    def dong_lai(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()


def phien(tep_vao, bien, cac_lenh):
    """Một phiên đủ lễ nghi. Trả (tool theo tên, kết quả initialize, kết quả từng lệnh gọi, chữ ở stderr)."""
    may = _May(tep_vao, bien)
    try:
        may.gui({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": BAN, "capabilities": {}, "clientInfo": {"name": "test-kho", "version": "1"}}})
        chao = may.cho(1, 30).get("result") or {}
        may.gui({"jsonrpc": "2.0", "method": "notifications/initialized"})
        may.gui({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = {t["name"]: t for t in (may.cho(2, 30).get("result") or {}).get("tools") or []}
        ket_qua = []
        for i, (ten, doi_so) in enumerate(cac_lenh, start=10):
            may.gui({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": ten, "arguments": doi_so}})
            tra = may.cho(i)
            ket_qua.append(tra.get("result") if "result" in tra else
                           {"isError": True, "content": [{"type": "text", "text": json.dumps(tra.get("error"), ensure_ascii=False)}]})
    finally:
        may.dong_lai()
    return tools, chao, ket_qua, "".join(may.loi)


def phien_tho(tep_vao, bien, cac_manh, nghi=0.15):
    """Đẩy từng mảnh byte vào stdin, nghỉ giữa các mảnh, đóng stdin rồi đọc hết stdout.

    Trả (các dòng JSON đã đọc được, toàn bộ byte máy chủ in ra)."""
    may = _May(tep_vao, bien)
    try:
        for manh in cac_manh:
            may.p.stdin.write(manh)
            may.p.stdin.flush()
            time.sleep(nghi)
    finally:
        may.dong_lai()
    time.sleep(0.1)
    dong = []
    for d in bytes(may.tho).split(b"\n"):
        if d.strip():
            try:
                dong.append(json.loads(d.decode("utf-8")))
            except ValueError:
                dong.append({"_khong_doc_duoc": d.decode("utf-8", "replace")})
    return dong, bytes(may.tho)
