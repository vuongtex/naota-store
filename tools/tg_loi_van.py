"""Every sentence the tool writes into a pack. Plain data in, text out; no other module holds wording.

The two functions below are the whole surface. Their callers add the machine parts, so the text can
be rewritten freely: wording never counts as a new release (tg_xet.py).
"""
import re


def ma(text: str) -> str:
    """Markdown code span, also for text that has backticks in it."""
    rao = "`" * (max((len(x) for x in re.findall("`+", text)), default=0) + 1)
    dem = " " if "`" in text else ""
    return f"{rao}{dem}{text}{dem}{rao}"


def trang_nguon(d: dict) -> str:
    """docs/NGUON.md, read by the customer. `d` always has all of these keys:

    tac_gia, giay_phep      str
    repo, url, ref          "owner/name", its web address, branch or commit taken
    ghim                    True when `ref` is one fixed commit, so the author's news never arrive
    tep_giay_phep           list of paths in the pack: byte copies of the author's licence (may be empty)
    ghi_chu_giay_phep       path in the pack of the store's note about the licence, or None
    goi_lon                 id of the bundle this one-agent pack was split from, or None
    co_skill, co_agent      bool: what the pack holds
    dong_bang               list of ready table rows "| `name` | `upstream path` |". Put them in, unchanged
                            and first of all tables, under a two-column header of your own
    chep_them               list of {nguon, skill, cho}: `nguon` elsewhere in the repo was put into `skill` at `cho`
    viet_lai                list of {cu, moi}: text replaced in the .md files; `moi` may be ""
    kem                     list of paths "<skill>/<file>" the store supplied because the repo has none
    giay_phep_trong_skill   list of paths in the pack: licence files the author keeps inside the skills
    agent_da_dich, agent_chua_dich   how many agents have, and lack, a Vietnamese name and description of ours
    dong_dau_agent          the front matter keys of an agent file that the store writes
    kho_index, muc_index    web address of the store catalogue, and the id of the entry whose `upstream.commit`
                            is the commit this pack was taken from
    doi_ten                 list of {goc, moi}: `goc` upstream is called `moi` in the pack
    khong_lay               list of {skill, duong}: paths (list) of that skill left out on purpose
    """
    loai = " và ".join(ten for ten, co in (("skill", d["co_skill"]), ("agent", d["co_agent"])) if co) or "tệp"
    khoi = [f"# Gói này là của ai?\n\nNgười làm ra nội dung gốc là **{d['tac_gia']}**. NAOTA không phải tác giả. "
            "NAOTA chỉ chép về và đóng thành gói để bạn cài cho dễ.",
            _quyen_dung(d), _ban_goc(d, loai), _phan_cua_naota(d), _khi_goc_doi(d), _may_cua_ban()]
    return "\n\n".join(khoi) + "\n"


def _quyen_dung(d: dict) -> str:
    y = [f"## Tôi có được dùng không?\n\nTác giả cho dùng theo giấy phép **{d['giay_phep']}**. "
         "Bạn làm đúng điều ghi trong giấy phép đó. NAOTA không cho thêm hay bớt quyền nào."]
    trong = d["giay_phep_trong_skill"]
    if d["tep_giay_phep"]:
        y.append("Bản chép nguyên văn giấy phép của tác giả nằm trong gói, ở " + _ke(d["tep_giay_phep"]) + ".")
    if trong:
        con = len(trong) - len(trong[:3])
        y.append(("Tác giả còn để" if d["tep_giay_phep"] else "Tác giả để") + " giấy phép ngay trong thư mục skill. "
                 "Gói mang theo các tệp đó" + (", ví dụ " if con else ": ") + _ke(trong[:3])
                 + (f" và {con} tệp nữa nằm trong các skill khác." if con else "."))
    if not (d["tep_giay_phep"] or trong):
        y.append("Trong gói không có bản chép giấy phép của tác giả. Bạn xem ở trang gốc bên dưới.")
    if d["ghi_chu_giay_phep"]:
        y.append(f"NAOTA có ghi thêm về giấy phép ở {ma(d['ghi_chu_giay_phep'])}. Tệp đó là lời của NAOTA, "
                 "không phải của tác giả.")
    return "\n\n".join(y)


def _ban_goc(d: dict, loai: str) -> str:
    # GitHub opens a branch and a commit through the same /tree/ address.
    y = [f"## Bản gốc ở đâu?\n\nTrên GitHub, tại [{d['repo']}]({d['url']})."]
    xem = f"[mở đúng chỗ này]({d['url'].rstrip('/')}/tree/{d['ref']})"
    if d["ghim"]:
        y.append(f"Gói lấy đúng bản có mã {ma(d['ref'])}: {xem}. Bản này không đổi nữa, "
                 "nên bạn so lúc nào cũng được.")
    else:
        y.append(f"Gói lấy từ nhánh {ma(d['ref'])}: {xem}. Nhánh là nơi tác giả còn sửa tiếp, "
                 "nên trang đó có lúc mới hơn gói bạn đang có.")
        y.append(f"Muốn biết bản mới nhất trong Kho lấy đúng bản nào của tác giả: mở [danh mục của Kho]({d['kho_index']}), "
                 f"tìm mục {ma(d['muc_index'])}" + (" (gói lớn của gói này)" if d["goi_lon"] else "")
                 + f", xem ô {ma('upstream.commit')}. Dãy chữ và số ở đó là mã của đúng bản đã lấy.")
    if d["goi_lon"]:
        y.append(f"NAOTA tách gói này ra từ gói lớn {ma(d['goi_lon'])}.")
    if d["dong_bang"]:
        y.append(f"Từng {loai} được lấy từ chỗ sau:")
        y.append("\n".join([f"| Trong gói ({loai}) | Trong bản gốc |", "| --- | --- |", *d["dong_bang"]]))
    return "\n\n".join(y)


def _phan_cua_naota(d: dict) -> str:
    y = ["## NAOTA đã làm gì thêm?\n\n" + _ai_viet_ten(d)]
    if not (d["chep_them"] or d["viet_lai"] or d["kem"] or d["co_agent"] or d["doi_ten"] or d["khong_lay"]):
        y.append("Phần lấy của tác giả được giữ nguyên, NAOTA không sửa chữ nào.")
        return "\n\n".join(y)
    y.append("Phần lấy của tác giả có những chỗ khác bản gốc như sau. Những chỗ này do NAOTA làm, "
             "có lỗi là lỗi của NAOTA.")
    if d["co_agent"]:
        y.append("**Đầu tệp agent.** Ở phần khai báo đầu mỗi tệp agent, NAOTA thêm hoặc thay các dòng "
                 + _ke(d["dong_dau_agent"]) + " để phần mềm đọc được agent đó. Mọi dòng khác ở phần đầu, "
                 "và cả phần thân, vẫn là chữ của tác giả.")
    if d["doi_ten"]:
        y.append("**Tên đã đổi.** Trong gói, " + ", ".join(
            f"{ma(x['moi'])} là mục mà bản gốc gọi là {ma(x['goc'])}" for x in d["doi_ten"]) + ".")
    if d["khong_lay"]:
        y.append("**Phần cố ý không lấy.** " + " ".join(
            f"Trong skill {ma(x['skill'])}, NAOTA không lấy {_ke(x['duong'])}." for x in d["khong_lay"]))
    if d["viet_lai"]:
        y.append("**Chữ đã thay** trong các tệp " + ma(".md") + ":\n\n" + "\n".join(
            f"- {_mot_dong(x['cu'])} " + (f"thay bằng {_mot_dong(x['moi'])}" if x["moi"] else "đã bỏ đi")
            for x in d["viet_lai"]))
        if any("\n" in x["cu"] + x["moi"] for x in d["viet_lai"]):
            y.append("Dấu ⏎ ở trên là chỗ xuống dòng.")
    if d["chep_them"]:
        y.append("**Tệp đã chép sang chỗ khác.** Đây vẫn là tệp của tác giả, nằm ở nơi khác trong bản gốc. "
                 "NAOTA chép vào skill để skill có đủ đồ dùng:\n\n" + "\n".join(
                     f"- {ma(x['nguon'])} chép vào {ma(x['skill'] + '/' + x['cho'])}" for x in d["chep_them"]))
    if d["kem"]:
        y.append("**Tệp NAOTA bỏ thêm vào.** Bản gốc không có những tệp này:\n\n"
                 + "\n".join(f"- {ma(p)}" for p in d["kem"]))
    return "\n\n".join(y)


def _ai_viet_ten(d: dict) -> str:
    """Who worded the names and introductions a customer sees."""
    if not d["co_agent"]:
        return "Tên gói, lời giới thiệu gói trong Kho và trang bạn đang đọc là do NAOTA viết."
    if not d["agent_chua_dich"]:
        viet = "Bản tiếng Việt do NAOTA dịch."
    elif d["agent_da_dich"]:
        viet = "Bản tiếng Việt do NAOTA dịch. Agent nào chưa có bản dịch thì bản tiếng Việt cũng là chữ của tác giả."
    else:
        viet = "Bản tiếng Việt cũng là chữ của tác giả, vì NAOTA chưa dịch."
    if d["goi_lon"]:
        dau = "Trang bạn đang đọc là do NAOTA viết. Tên và lời giới thiệu của gói thì lấy từ agent trong gói."
    else:
        dau = ("Tên gói, lời giới thiệu gói trong Kho và trang bạn đang đọc là do NAOTA viết. "
               "Tên và lời giới thiệu của từng agent thì khác.")
    return f"{dau} Bản tiếng Anh là chữ của tác giả. {viet} Câu nào dài quá thì NAOTA cắt bớt cho vừa chỗ hiện trong Kho."


def _khi_goc_doi(d: dict) -> str:
    if d["ghim"]:
        cach = ("Gói đứng yên ở bản ghi trên. Tác giả ra bản mới thì gói không tự đổi theo. "
                "Chỉ khi có người ở NAOTA đọc các thay đổi rồi chọn sang bản khác thì gói mới đổi.")
    else:
        cach = "NAOTA theo dõi bản gốc. Tác giả sửa gì thì có người đọc từng chỗ sửa, đồng ý rồi mới đưa vào gói."
        if d["co_skill"]:
            cach += ("\n\nChỉ có một việc không cần người đọc: ảnh trong skill mà gói đã có. Tác giả thay ảnh cũ "
                     "hoặc thêm ảnh mới, và tệp đó đúng là ảnh, thì ảnh được đưa vào gói luôn.")
    return "## Khi tác giả sửa bản gốc thì sao?\n\n" + cach


def _may_cua_ban() -> str:
    return ("## Máy tôi có tự đổi không? Tôi phải làm gì?\n\nMáy bạn không tự đổi. Khi gói có bản mới, Kho trong NAOTA "
            "báo cho bạn. Bạn bấm cập nhật thì máy bạn mới nhận bản mới. Chưa bấm thì máy vẫn giữ bản đang có.\n\n"
            "Tệp nào trong gói mà bạn đã tự sửa thì được giữ lại, không bị ghi đè.")


def _ke(tep: list) -> str:
    return ", ".join(ma(p) for p in tep)


def _mot_dong(chu: str) -> str:
    """A blank line inside a code span would end the list item, so line breaks are shown as a sign."""
    return ma(chu.replace("\r\n", "\n").replace("\n", "⏎"))


def dau_manifest(d: dict) -> list:
    """Comment lines for the top of naota-pack.yaml, without the "#". Read by whoever opens the file.

    id            pack id
    goi_lon       id of its bundle, or None
    tep_cau_hinh  "theo-goc/<id>.json": where name, description and content are decided
    tep_dich      "theo-goc/dich/<id>.json" when agent names and descriptions come from there, else None
    """
    loi = ["Tệp này do máy ghi ra. Đừng sửa ở đây: lần chạy sau sẽ ghi đè lên.",
           f"Muốn đổi tên, lời giới thiệu hay nội dung gói {d['id']} thì sửa {d['tep_cau_hinh']}"]
    if d["tep_dich"]:
        loi.append(f"Muốn đổi tên hay lời giới thiệu của agent thì sửa {d['tep_dich']}")
    if d["goi_lon"]:
        loi.append(f"Gói này tách ra từ gói lớn {d['goi_lon']}")
    loi.append("Sửa xong thì chạy lại công cụ để ghi tệp mới.")
    return loi
