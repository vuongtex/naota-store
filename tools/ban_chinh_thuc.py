"""Khuôn kết nối chạy bằng npx hoặc uvx phải lấy bản đã phát hành trên npm hoặc PyPI, và luôn theo bản mới nhất.

Vì sao: npx và uvx tải mã về mỗi lần mở. Trỏ vào git, vào một địa chỉ web hay một thư mục thì khách chạy mã chưa ai
phát hành. Ghi cứng số bản, hoặc bỏ trống đuôi, thì máy khách dùng mãi bản đã lưu và không nhận được bản sửa lỗi.
Muốn làm khác thì ghi lý do vào `ngoai_le_ban_chinh_thuc` của khuôn.

Cách đọc tham số dựa theo tài liệu của hai lệnh:
https://docs.npmjs.com/cli/commands/npx và https://docs.astral.sh/uv/reference/cli/#uvx
"""
import re

LENH = ("npx", "uvx")

# Tuỳ chọn có kèm một giá trị ở tham số kế tiếp. Tuỳ chọn lạ được coi là công tắc bật tắt: nếu đoán sai thì giá trị
# của nó bị xét như tên gói và bị chặn, tức là sai về phía an toàn.
_KEM_THAM_SO = {
    "npx": {"--package", "-p", "--call", "-c", "--workspace", "-w", "--registry", "--cache", "--userconfig",
            "--globalconfig", "--prefix", "--loglevel", "--node-options", "--script-shell", "--otp", "--tag"},
    "uvx": {"--from", "--with", "-w", "--with-editable", "--with-requirements", "--constraints", "-c", "--overrides",
            "--build-constraints", "-b", "--env-file", "--python", "-p", "--index", "--default-index", "--index-url",
            "-i", "--extra-index-url", "--find-links", "-f", "--index-strategy", "--keyring-provider",
            "--resolution", "--prerelease", "--exclude-newer", "--exclude-newer-package", "--link-mode",
            "--config-setting", "-C", "--no-binary-package", "--no-build-package", "--upgrade-package", "-P",
            "--reinstall-package", "--refresh-package", "--python-preference", "--python-platform", "--cache-dir",
            "--color", "--directory", "--project", "--config-file", "--allow-insecure-host", "--fork-strategy",
            "--torch-backend"},
}
# Tuỳ chọn nói thẳng gói nào sẽ được tải, và tuỳ chọn kéo thêm gói đi kèm.
_CHI_GOI = {"npx": {"--package", "-p"}, "uvx": {"--from"}}
_GOI_KEM = {"npx": set(), "uvx": {"--with", "-w", "--with-editable"}}

_DUOI_CHAY = (".cmd", ".exe", ".bat", ".ps1")
_O_DIA = re.compile(r"^[A-Za-z]:[\\/]")
_DAU_BAN = re.compile(r"[=<>~!; ]")


def _ten_lenh(command):
    """`C:\\node\\npx.cmd` và `NPX` đều là npx. Lệnh khác trả ''."""
    if not isinstance(command, str):
        return ""
    ten = re.split(r"[\\/]", command.strip())[-1].lower()
    for duoi in _DUOI_CHAY:
        if ten.endswith(duoi):
            ten = ten[:-len(duoi)]
            break
    return ten if ten in LENH else ""


def _doc_tham_so(lenh, args):
    """(gói chính, các gói khác cũng được tải). Gói chính là '' khi không tìm ra."""
    chi_goi, kem, tu_do = [], [], []
    cho = list(args) if isinstance(args, (list, tuple)) else []
    i = 0
    while i < len(cho):
        x = cho[i]
        i += 1
        if not isinstance(x, str):
            continue
        if x == "--":
            tu_do += [y for y in cho[i:] if isinstance(y, str)]
            break
        if not x.startswith("-") or x == "-":
            tu_do.append(x)
            # Sau tên gói (hoặc tên lệnh của gói) là tham số của chính chương trình đó, không phải của npx hay uvx.
            break
        ten, co_bang, gia_tri = x.partition("=")
        if not co_bang:
            if ten not in _KEM_THAM_SO[lenh]:
                continue
            if i >= len(cho) or not isinstance(cho[i], str):
                break
            gia_tri = cho[i]
            i += 1
        if ten in _CHI_GOI[lenh]:
            chi_goi.append(gia_tri)
        elif ten in _GOI_KEM[lenh]:
            kem.append(gia_tri)
    if chi_goi:
        return chi_goi[0], chi_goi[1:] + kem
    return (tu_do[0] if tu_do else ""), kem


def goi_tu_lenh(command, args):
    """Gói mà lệnh sẽ tải, còn nguyên phần số bản: `hoa-mcp@latest`. Trả '' khi không có gói hoặc lệnh không tải gì."""
    lenh = _ten_lenh(command)
    return _doc_tham_so(lenh, args)[0] if lenh else ""


def ten_goc(spec):
    """Bỏ phần số bản, giữ phần mở rộng: `@tiem/hoa@1.2` -> `@tiem/hoa`, `hoa[mcp]>=2` -> `hoa[mcp]`."""
    spec = str(spec or "")
    a_cong = spec.find("@", 1)
    dau = _DAU_BAN.search(spec)
    cat = min([vi_tri for vi_tri in (a_cong, dau.start() if dau else -1) if vi_tri >= 0], default=len(spec))
    return spec[:cat]


def _nguon_la(spec):
    """Vì sao `spec` không phải một bản phát hành trên npm hay PyPI. '' khi nó trông như tên gói bình thường."""
    thap = spec.lower()
    if thap.startswith(("git+", "git:", "git@", "github:", "gitlab:", "bitbucket:", "gist:")) or thap.endswith(".git"):
        return "lấy mã thẳng từ git"
    if "://" in spec:
        return "lấy mã từ một địa chỉ web"
    if thap.startswith((".", "/", "~", "file:")) or "\\" in spec or _O_DIA.match(spec):
        return "trỏ vào tệp hoặc thư mục trên máy"
    if thap.endswith((".tgz", ".tar.gz", ".whl", ".zip")):
        return "trỏ vào một tệp nén chứ không phải tên gói"
    return ""


def loi_ban(connector):
    """Các lỗi về nguồn mã của một khuôn kết nối. Danh sách rỗng là ổn."""
    if not isinstance(connector, dict):
        return []
    lenh = _ten_lenh(connector.get("command"))
    if not lenh:
        return []
    ly_do = connector.get("ngoai_le_ban_chinh_thuc")
    if isinstance(ly_do, str) and ly_do.strip():
        return []
    cach_tha = " Nếu buộc phải thế, ghi lý do vào `ngoai_le_ban_chinh_thuc`."
    chinh, kem = _doc_tham_so(lenh, connector.get("args"))
    loi = []
    if not chinh:
        loi.append(f"`args` của lệnh {lenh} không có tên gói nào. Thêm tên gói kèm đuôi @latest, ví dụ `ten-goi@latest`.")
    else:
        la = _nguon_la(chinh)
        nen_ghi = ten_goc(chinh) + "@latest"
        if la:
            loi.append(f"{lenh} đang {la} (`{chinh}`), tức là mã chưa ai phát hành. Dùng gói đã đưa lên "
                       f"{'npm' if lenh == 'npx' else 'PyPI'} và ghi `<tên gói>@latest`." + cach_tha)
        elif chinh == ten_goc(chinh):
            loi.append(f"`{chinh}` chưa có đuôi bản, máy khách sẽ dùng mãi bản đã lưu. Ghi `{nen_ghi}`." + cach_tha)
        elif chinh != nen_ghi:
            loi.append(f"`{chinh}` ghi cứng một bản, khách sẽ không nhận bản sửa lỗi. Ghi `{nen_ghi}`." + cach_tha)
    for goi in kem:
        la = _nguon_la(goi)
        if la:
            loi.append(f"gói đi kèm `{goi}` {la}. Chỉ kéo thêm gói đã phát hành, ví dụ `ten-goi<2`." + cach_tha)
    return loi
