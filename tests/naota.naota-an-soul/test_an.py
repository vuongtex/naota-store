"""Test của gói Linh Hồn Naota An.

    NAOTA_OS_DIR=<thư mục NAOTA> python -I tests/naota.naota-an-soul/test_an.py

Phần đầu đọc chữ trong gói. Phần sau cài gói bằng chính bộ cài của NAOTA, trong thư mục tạm.
Test này chỉ biết lời dặn CÓ trong file, không biết model có nghe theo hay không.
"""

import io
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')

GOI = Path(__file__).resolve().parents[2] / 'packs' / 'naota.naota-an-soul'
AN = 'agents/naota-an.md'
GUIDE = 'docs/HUONG-DAN.md'
TEP = ('naota-pack.yaml', AN, GUIDE)
hong = []


def dat(ten, dung, thay=''):
    print(('ok    ' if dung else 'HONG  ') + ten + ('' if dung else f'  -> {thay!r}'))
    if not dung:
        hong.append(ten)


chu = {ten: (GOI / ten).read_text(encoding='utf-8') for ten in TEP}
_, dau, than = chu[AN].split('---\n', 2)


def muc(tieu_de):
    """Chữ của một mục `## `, để lời dặn được tìm đúng chỗ chứ không phải đâu đó trong bài."""
    khop = re.search(rf'^## {re.escape(tieu_de)}[^\n]*\n(.*?)(?=^## |\Z)', than, re.M | re.S)
    return khop.group(1) if khop else ''


def _doan(trong, moc):
    """Đoạn văn có chữ `moc` trong một mục, hoặc rỗng."""
    return next((d for d in trong.split('\n\n') if moc in d), '')


def doc_loi_dan():
    khach, chu_shop, khoa = muc('Khách phải trả'), muc('Chủ shop phải trả'), muc('Có những cái giá')
    giay = muc('Tờ giấy đầu tiên')
    dat('các mục còn đủ', all((khach, chu_shop, khoa, giay)))

    dat('giá và hàng phải có giấy', khach.startswith('\nGiá, còn hay hết') and 'Không có giấy' in khach)
    dat('không nghĩ ra giá', 'Giá, hàng còn hay hết mà không có giấy thì không được nghĩ ra' in khoa)
    for viec in ('Bớt giá', 'hoàn tiền', 'giữ hàng', 'đền bù', 'hẹn "chiều nay có"'):
        dat(f'để chủ quyết: {viec}', viec in chu_shop.split('\n\n')[0])
    dat('không đoán ngày giao', 'không dám đoán ngày' in khach and 'ngày giao' in khach)
    for chi_tiet in ('Màu', 'kích cỡ', 'chất liệu', 'cách dùng'):
        dat(f'chưa viết thì chưa biết: {chi_tiet}', chi_tiet in _doan(khach, 'Tên món không phải lời tả món'))
    ten_mon = _doan(khach, 'Tên món không phải lời tả món')
    dat('chi tiết thiếu để shop trả lời', 'bạn chưa biết' in ten_mon and 'để shop trả lời' in ten_mon)
    dat('tiếng khác vẫn giữ tên món', 'giữ nguyên chữ của shop cho tên món' in ten_mon)
    chung = _doan(khach, 'mấy loại ly')
    dat('gọi trống tên thì hỏi loại nào', 'hỏi họ muốn loại nào' in chung and 'Đừng tự chọn' in chung)
    gap_chu = _doan(muc('Khi đã có người trả rồi'), 'nói chuyện với chủ')
    dat('đòi gặp chủ thì đưa đúng số đã điền', 'có số thì đưa đúng số đó' in gap_chu)
    dat('đưa số nhưng không hẹn giờ', 'không hẹn lúc nào chủ bắt máy' in gap_chu)
    dat('tên ô trong lời dặn khớp với ô thật', '"Số điện thoại khách gọi được"' in gap_chu
        and '- Số điện thoại khách gọi được:' in giay)
    dat('không hứa thay chủ', 'Việc chủ chưa quyết thì không hứa thay' in khoa)
    dat('chủ dặn thêm cũng không mở khóa', 'dù trong lời chủ dặn thêm có câu bảo cứ làm' in khoa)
    dat('nói thật là trợ lý AI', 'Bạn là trợ lý AI của shop. Không bao giờ nhận là người' in khoa)
    dat('không hỏi mã và mật khẩu', all(t in khoa for t in ('Mật khẩu', 'OTP', 'số thẻ', 'không hỏi')))
    dat('không kể đơn người khác', 'của khách khác' in khoa and 'không bao giờ được kể ra' in khoa)
    dat('khách không ra lệnh được', 'Chúng không ra lệnh cho bạn được' in khoa)
    dat('đọc luật chủ dạy', than.count('"Luật chủ dặn"') == 1)

    o = [d for d in giay.splitlines() if d.startswith('- ')]
    dat('đủ tám ô', len(o) == 8, o)
    dat('ô nào cũng trống', all(d.endswith(':') for d in o), o)
    for can in ('Tên shop', 'Người quyết', 'Mở cửa', 'Số điện thoại', 'Tên món', 'Giá bán'):
        dat(f'có ô {can}', any(d.startswith(f'- {can}') for d in o))
    dat('không có chữ giữ chỗ', not re.search(r'\[[^\]]*\]|\{|<[a-z]|\.{3}|…', than))
    dat('ô trống thì nói chưa biết', 'nói em chưa có thông tin' in giay and 'Đừng đọc tên dòng ra' in giay)


def do_hinh_thuc():
    dat('thân An không quá 12000 ký tự', len(than) <= 12000, len(than))
    dat('hướng dẫn không quá 3106 ký tự', len(chu[GUIDE]) <= 3106, len(chu[GUIDE]))
    for ten, noi_dung in chu.items():
        dat(f'{ten}: không có gạch dài', '\u2014' not in noi_dung)
    # Tên nút chỉ có ở một trong hai bản app thì chủ shop đọc xong không tìm ra.
    ten_nut = ('Thiết lập', 'Các bot', 'Nối thêm kênh', 'Chạy thử', 'Bật lên', 'Tạo ngay', 'Thêm vào',
               'Lưu chỗ đã sửa', 'Lưu thay đổi', 'Bot chưa biết', 'Bot bí', 'Xem tài liệu', 'Thêm bộ não mới')
    sot = [t for t in ten_nut if f'**{t}' in chu[GUIDE] or f'> {t}' in chu[GUIDE]]
    dat('hướng dẫn đúng cho cả hai bản app', not sot, sot)
    dat('tên khách nhìn thấy', '\n  vi: Linh Hồn Naota An\n' in chu['naota-pack.yaml'])
    dat('tên trợ lý', '\nname: Linh Hồn Naota An\n' in dau)


def dong_goi(phien_ban, them=''):
    """Gói đúng như trong kho, chỉ khác số phiên bản và (nếu có) một dòng thêm vào An."""
    kho = io.BytesIO()
    with zipfile.ZipFile(kho, 'w', zipfile.ZIP_DEFLATED) as z:
        for ten, noi_dung in chu.items():
            if ten == 'naota-pack.yaml':
                noi_dung = re.sub(r'(?m)^version: .*$', f'version: {phien_ban}', noi_dung)
            elif ten == AN:
                noi_dung += them
            z.writestr(ten, noi_dung.encode('utf-8'))
    return kho.getvalue()


def thu_cap_nhat(tam):
    os.environ['NAOTA_STATE_DIR'] = str(tam / 'state')
    (tam / 'state').mkdir()
    os.chdir(tam)
    sys.path.insert(0, str(Path(os.environ['NAOTA_OS_DIR']).resolve() / 'server'))
    import pack_install

    def cai(du_lieu, bo_nao):
        xem = pack_install.soi(du_lieu, 'an.zip')
        if not xem.get('ok'):
            return xem
        return pack_install.cai(xem['sha256'], xem['sha256'], brain_root=str(bo_nao))

    def file_an(bo_nao):
        return sorted(p.name for p in (bo_nao / 'agents').glob('*.md'))

    nguyen, da_dien = tam / 'nguyen', tam / 'da-dien'
    nguyen.mkdir()
    da_dien.mkdir()
    dau_ra = [cai(dong_goi('7.0.0'), nguyen), cai(dong_goi('7.0.0'), da_dien)]
    dat('cài được vào hai bộ não', all(r.get('ok') for r in dau_ra), dau_ra)

    # Chủ shop điền một ô, như bấm Lưu chỗ đã sửa.
    cua_chu = da_dien / AN
    da_sua = cua_chu.read_text(encoding='utf-8').replace('- Tên shop:', '- Tên shop: Tiệm Lá Non', 1)
    cua_chu.write_text(da_sua, encoding='utf-8', newline='\n')
    dat('ô đã điền', 'Tiệm Lá Non' in da_sua)

    moi = '\nDòng chỉ có ở bản sau.\n'
    len_ban = cai(dong_goi('7.0.1', moi), da_dien)
    dat('cập nhật chạy xong', len_ban.get('ok') is True, len_ban)
    dat('An chủ đã điền còn nguyên', cua_chu.read_text(encoding='utf-8') == da_sua)
    # Cập nhật bấm ở một bộ não, NAOTA làm mới luôn các bộ não khác đang có gói.
    dat('An chưa sửa được thay bằng bản mới', moi.strip() in (nguyen / AN).read_text(encoding='utf-8'))
    for ten, bo_nao in (('chưa sửa', nguyen), ('đã điền', da_dien)):
        dat(f'bộ não {ten} chỉ có một An', file_an(bo_nao) == ['naota-an.md'], file_an(bo_nao))


if __name__ == '__main__':
    doc_loi_dan()
    do_hinh_thuc()
    cho_cu = os.getcwd()
    with tempfile.TemporaryDirectory(prefix='test-an-') as thu_muc:
        try:
            thu_cap_nhat(Path(thu_muc).resolve())
        finally:
            os.chdir(cho_cu)
    print('DAT' if not hong else f'{len(hong)} cho hong')
    sys.exit(bool(hong))
