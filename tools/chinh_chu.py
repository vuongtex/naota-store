"""Theo dõi MCP do chính hãng chạy trên máy của họ.

Loại này phải đăng nhập mới cho xem tool, nên không mở thử được. Bù lại, hãng để ảnh chụp từng tool trong mã nguồn của
mỗi bản phát hành. Module này giữ tệp theo dõi (chinh-chu/*.json) và biết đọc các ảnh chụp đó.

kiem-tra.py dùng cac_tep, doc, loi_cau_truc: ba hàm này không ra mạng và không cần NAOTA.
"""
import io
import json
import re
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

THU_MUC_THEO_DOI = Path(__file__).resolve().parent.parent / "chinh-chu"
NHAN = ("?", "read", "write", "destructive")  # nhẹ tới nặng

_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/(?!\.{1,2}$)[A-Za-z0-9._-]+")
_GOI_TO_NHAT = 100 * 2**20
_BUNG_TO_NHAT = 2**30
_CHO_MANG = 30


class KhongDocDuoc(Exception):
    """Không lấy được bản phát hành. Người đọc nhật ký sẽ thấy nguyên câu này."""


# ---------------------------------------------------------------- tệp theo dõi

def cac_tep():
    return sorted(THU_MUC_THEO_DOI.glob("*.json"))


def doc(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _la_chu(x):
    return isinstance(x, str) and bool(x.strip()) and x.isprintable()


def _toan_ten(x):
    return isinstance(x, list) and all(_la_chu(m) for m in x)


def _dang_ghi(d, truong):
    """Mở đầu câu báo: cho người sửa thấy đúng cái mình đã gõ."""
    if truong not in d:
        return f"Tệp thiếu `{truong}`."
    chu = json.dumps(d[truong], ensure_ascii=False)
    return f"`{truong}` đang là {chu if len(chu) <= 120 else chu[:120] + '...'}."


def loi_cau_truc(content, store_root):
    if not isinstance(content, dict):
        return ['Tệp phải mở đầu bằng { và có các trường như "repo": "tiem-hoa/mcp-server". Tệp này đang là '
                f"{json.dumps(content, ensure_ascii=False)[:120]}"]
    return [*_loi_nguon(content), *_loi_khuon(content, Path(store_root)), *_loi_bo_tool(content)]


def _loi_nguon(d):
    repo, thu_muc = d.get("repo"), d.get("snapshots")
    if not (isinstance(repo, str) and _REPO.fullmatch(repo)):
        yield _dang_ghi(d, "repo") + ' Chỉ ghi tên chủ và tên kho, ví dụ "tiem-hoa/mcp-server".'
    if not _la_chu(thu_muc) or "\\" in thu_muc or not thu_muc.strip("/") or ".." in thu_muc.split("/"):
        yield _dang_ghi(d, "snapshots") + ' Ghi thư mục có các tệp .snap, ví dụ "src/tools/snapshots".'
    if not _la_chu(d.get("da_soat")):
        yield _dang_ghi(d, "da_soat") + ' Ghi tag của bản đã đọc, ví dụ "v3.2.0".'


def _loi_khuon(d, goc):
    dau, duong = _dang_ghi(d, "connector"), d.get("connector")
    if not _la_chu(duong):
        yield dau + ' Ghi đường dẫn tới khuôn, ví dụ "packs/naota.tiemhoa/connectors/tiemhoa.json".'
        return
    tep = (goc / duong).resolve()
    if not tep.is_relative_to(goc.resolve()) or not tep.is_file():
        yield dau + " Trong kho không có tệp đó. Xem lại tên gói và tên tệp, kể cả chữ hoa chữ thường."
        return
    try:
        khuon = doc(tep)
    except ValueError as e:
        yield f"{dau} Tệp đó viết sai JSON: {e}."
        return
    kieu = khuon.get("transport") if isinstance(khuon, dict) else None
    if kieu != "http":
        yield f'{dau} Khuôn đó có transport là {kieu!r}, cần "http". Có thể bạn trỏ nhầm sang khuôn khác.'


def _loi_bo_tool(d):
    vi_du = '{"read": ["xem_hoa"], "write": ["sua_gia"]}'
    tools = d.get("tools")
    if not isinstance(tools, dict):
        yield f"{_dang_ghi(d, 'tools')} Ghi như {vi_du}, hoặc {{}} nếu chưa xem bản nào."
    else:
        yield from _loi_nhan(tools, vi_du)
    lenh = d.get("lenh", {})
    if not isinstance(lenh, dict) or not all(_la_chu(t) and _toan_ten(ds) for t, ds in lenh.items()):
        yield _dang_ghi(d, "lenh") + ' Mỗi tool đi với một danh sách, ví dụ {"don_hoa": ["tao", "huy"]}.'
    if not _toan_ten(d.get("tool_chi_o_ban_tu_xa", [])):
        yield _dang_ghi(d, "tool_chi_o_ban_tu_xa") + ' Ghi thành danh sách, ví dụ ["hoi_tro_ly"].'


def _loi_nhan(tools, vi_du):
    dang_cu = all(isinstance(v, str) for v in tools.values())  # {tên: nhãn}, gồm cả {}
    dong = [(nhan, [ten]) for ten, nhan in tools.items()] if dang_cu else tools.items()
    o_nhan = {}
    for nhan, cac_ten in dong:
        if nhan not in NHAN:
            yield f"`tools` có nhãn {nhan!r}. Đổi thành một trong các nhãn: {' '.join(NHAN)}."
        if not _toan_ten(cac_ten):
            yield f"`tools` có {nhan!r} đi với {cac_ten!r}. Phải là danh sách tên tool, ví dụ {vi_du}."
            continue
        for ten in cac_ten:
            if ten in o_nhan:
                yield f"`tools` ghi {ten!r} hai lần, ở {o_nhan[ten]!r} và {nhan!r}. Xoá bớt một chỗ."
            o_nhan[ten] = nhan


def bo_da_soat(d):
    """({tên: nhãn}, {tên: tập lệnh}) của tệp đã qua loi_cau_truc, đọc được cả dạng cũ."""
    nhan_cua = {}
    for khoa, gia_tri in d["tools"].items():
        if isinstance(gia_tri, str):
            nhan_cua[khoa] = gia_tri
        else:
            nhan_cua.update(dict.fromkeys(gia_tri, khoa))
    return nhan_cua, {t: set(ds) for t, ds in d.get("lenh", {}).items() if ds}


def khac_nhau(cu, moi):
    """Mỗi chỗ khác giữa hai bộ (nhãn, lệnh) là một câu."""
    (nhan_cu, lenh_cu), (nhan_moi, lenh_moi) = cu, moi
    cau = []
    for ten in sorted(nhan_cu.keys() | nhan_moi.keys()):
        if ten not in nhan_cu:
            cau.append(f"tool mới: {ten} (hãng ghi {nhan_moi[ten]})")
        elif ten not in nhan_moi:
            cau.append(f"tool đã bỏ: {ten}")
        else:
            if nhan_cu[ten] != nhan_moi[ten]:
                cau.append(f"tool đổi nhãn: {ten}, từ {nhan_cu[ten]} sang {nhan_moi[ten]}")
            truoc, sau = lenh_cu.get(ten, set()), lenh_moi.get(ten, set())
            cau += [f"{ten} có lệnh mới: {x}" for x in sorted(sau - truoc)]
            cau += [f"{ten} đã bỏ lệnh: {x}" for x in sorted(truoc - sau)]
    return cau


def ghi_moc(path, tag, bo):
    """Lưu bộ vừa xem. Trả về False nếu tệp vốn đã đúng."""
    path = Path(path)
    chu = path.read_text(encoding="utf-8")
    d = json.loads(chu)
    if bo_da_soat(d) == bo:
        if d["da_soat"] == tag:
            return False
        # Bộ không đổi thì chỉ thay đúng một giá trị, để người duyệt PR thấy đúng một dòng.
        moi, so_lan = re.subn(r'("da_soat"\s*:\s*)"(?:[^"\\]|\\.)*"',
                              lambda m: m[1] + json.dumps(tag, ensure_ascii=False), chu)
        if so_lan == 1 and json.loads(moi) == {**d, "da_soat": tag}:
            _luu(path, moi)
            return True
    nhan_cua, lenh = bo
    d["da_soat"] = tag
    d["tools"] = {n: ds for n in NHAN if (ds := sorted(t for t, x in nhan_cua.items() if x == n))}
    if lenh:
        d["lenh"] = {t: sorted(lenh[t]) for t in sorted(lenh)}
    else:
        d.pop("lenh", None)
    _luu(path, json.dumps(d, ensure_ascii=False, indent=2))
    return True


def _luu(path, chu):
    path.write_text(chu.rstrip() + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- ảnh chụp tool

def nhan_cua_hang(tool):
    goi_y = tool.get("annotations")
    goi_y = goi_y if isinstance(goi_y, dict) else {}
    chi_doc = goi_y.get("readOnlyHint")
    if chi_doc is True:
        return "read"
    if chi_doc is False:
        # Hãng phải nói rõ là True. Đoán hộ khi hãng im lặng thì hầu như tool ghi nào cũng thành phá huỷ.
        return "destructive" if goi_y.get("destructiveHint") is True else "write"
    return "?"


def lenh_con(schema, khoa):
    """Các lệnh mà một tool nhận qua tham số `khoa`, theo enum trong schema của nó."""
    try:
        ds = schema["properties"][khoa]["enum"]
    except (KeyError, TypeError, IndexError):
        return set()
    return {x for x in ds if isinstance(x, str)} if isinstance(ds, list) else set()


def gop_anh(cac_anh):
    """{tên: (nhãn nặng nhất, [schema])}. Một tool có thể có nhiều ảnh."""
    kq = {}
    for anh in cac_anh:
        ten = anh.get("name") if isinstance(anh, dict) else None
        if not isinstance(ten, str) or not ten:
            continue
        nhan, schema = kq.get(ten, ("?", []))
        kq[ten] = max(nhan, nhan_cua_hang(anh), key=NHAN.index), [*schema, anh.get("inputSchema")]
    return kq


# ---------------------------------------------------------------- bản phát hành trên GitHub

class _DungOChuyenHuong(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _con_lai(han):
    con = han - time.monotonic()
    if con <= 0:
        raise KhongDocDuoc("GitHub trả lời quá chậm, đã hết giờ")
    return min(con, _CHO_MANG)


def _mo(url, han, theo_chuyen_huong=True):
    may = urllib.request.build_opener(*([] if theo_chuyen_huong else [_DungOChuyenHuong]))
    yeu_cau = urllib.request.Request(url, headers={"User-Agent": "naota-store"})
    return may.open(yeu_cau, timeout=_con_lai(han))


def ban_moi_nhat(repo, han):
    """(repo, tag). repo trả về có thể khác repo hỏi, vì hãng đổi tên kho thì GitHub dẫn sang tên mới."""
    url = f"https://github.com/{repo}/releases/latest"
    for _ in range(4):
        try:
            with _mo(url, han, theo_chuyen_huong=False):
                raise KhongDocDuoc("GitHub không chỉ ra bản phát hành mới nhất")
        except urllib.error.HTTPError as e:
            dich = e.headers.get("Location") if e.code in (301, 302, 303, 307, 308) else None
            e.close()
            if not dich:
                raise KhongDocDuoc(f"GitHub trả mã {e.code} khi hỏi bản phát hành mới nhất") from None
        except OSError as e:
            raise KhongDocDuoc(f"không vào được GitHub: {e}") from None
        url = urljoin(url, dich)
        noi = urlsplit(url)
        khop = re.fullmatch(r"/([^/]+/[^/]+)/releases(?:/latest|/tag/(.+))?", noi.path)
        if (noi.scheme, noi.netloc) != ("https", "github.com") or not khop or not _REPO.fullmatch(khop[1]):
            break
        if khop[2]:
            tag = unquote(khop[2])
            if not _la_chu(tag) or ".." in tag:
                break
            return khop[1], tag
        if noi.path.endswith("/releases"):
            raise KhongDocDuoc("kho của hãng chưa có bản phát hành nào")
    raise KhongDocDuoc("GitHub chỉ sang một địa chỉ lạ")


def _tai(url, han):
    try:
        with _mo(url, han) as r:
            can = r.headers.get("Content-Length")
            goi = bytearray()
            while khuc := r.read1(1 << 16):
                goi += khuc
                if len(goi) > _GOI_TO_NHAT:
                    raise KhongDocDuoc("gói mã nguồn lớn bất thường")
                _con_lai(han)
    except urllib.error.HTTPError as e:
        e.close()
        raise KhongDocDuoc(f"GitHub trả mã {e.code} khi tải mã nguồn") from None
    except KhongDocDuoc:
        raise
    except Exception as e:  # http.client có họ lỗi riêng, không phải OSError
        raise KhongDocDuoc(f"tải mã nguồn bị đứt: {e}") from None
    if can and can.isdigit() and int(can) != len(goi):
        raise KhongDocDuoc("tải mã nguồn bị đứt giữa chừng")
    return bytes(goi)


def anh_trong_goi(goi, thu_muc, han=float("inf")):
    """Nội dung các tệp .snap nằm ngay trong `thu_muc` của gói tar.gz."""
    noi_can = [p for p in thu_muc.split("/") if p and p != "."]
    cac_anh, da_bung = [], 0
    try:
        with tarfile.open(fileobj=io.BytesIO(goi), mode="r:gz") as tar:
            for muc in tar:
                da_bung += muc.size
                if da_bung > _BUNG_TO_NHAT:
                    raise KhongDocDuoc("gói mã nguồn bung ra lớn bất thường")
                _con_lai(han)
                *cha, ten = muc.name.split("/")
                if muc.isreg() and ten.endswith(".snap") and cha[1:] == noi_can:
                    cac_anh.append(json.loads(tar.extractfile(muc).read()))
    except KhongDocDuoc:
        raise
    except Exception as e:  # một ảnh hỏng mà bỏ qua thì trông như hãng vừa bỏ tool đó
        raise KhongDocDuoc(f"gói mã nguồn có tệp không đọc được: {e}") from None
    return cac_anh


def doc_ban_moi(d, han):
    """(tag, {tên: (nhãn, [schema])}) của bản phát hành mới nhất."""
    repo, tag = ban_moi_nhat(d["repo"], han)
    goi = _tai(f"https://codeload.github.com/{repo}/tar.gz/refs/tags/{quote(tag, safe='/')}", han)
    bo = gop_anh(anh_trong_goi(goi, d["snapshots"], han))
    if not bo:
        raise KhongDocDuoc(f"bản {tag} không có ảnh chụp tool nào trong {d['snapshots']}")
    return tag, bo
