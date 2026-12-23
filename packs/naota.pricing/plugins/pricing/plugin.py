"""Selling price calculator: one read-only tool, standard library only.

A misread number costs the shop real money, so a text is read only when its marks allow it, a text with
two readings is reported back, and everything else is refused. Sums use exact fractions: with floats a
price of 110.000 can land a hair above itself and be rounded up to 111.000.
"""

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from fractions import Fraction

TOOL = 'naota_tinh_gia_ban'
CURRENCY = {'đ', '₫', 'đồng', 'vnd', 'vnđ'}
LONGEST_TEXT = 60


class Refusal(Exception):
    """Carries the Vietnamese sentence shown to the user."""


@dataclass(frozen=True)
class Field:
    about: str
    money: bool = False
    default: int | None = None
    allowed: str = ''
    accepts: object = None


FIELDS = {
    'gia_von': Field(
        'Tiền bỏ ra cho một món, tính bằng đồng, ghi đủ số (85 nghìn là 85000). Phải lớn hơn 0.',
        money=True,
        allowed='phải lớn hơn 0',
        accepts=lambda n: n > 0,
    ),
    'ty_le_markup': Field(
        'Phần trăm cộng thêm trên giá vốn: 25 là vốn 100 bán 125. Có số này thì bỏ qua bien_loi_nhuan. '
        'Từ -100 trở lên.',
        allowed='phải từ -100 trở lên',
        accepts=lambda n: n >= -100,
    ),
    'bien_loi_nhuan': Field(
        'Phần trăm lãi giữ lại trong giá bán chưa VAT: 25 là bán 100 thì lãi 25. Nhỏ hơn 100. Bỏ trống là 30.',
        default=30,
        allowed='phải nhỏ hơn 100, vì lãi không thể chiếm hết giá bán. Muốn cộng theo giá vốn thì dùng ty_le_markup',
        accepts=lambda n: n < 100,
    ),
    'vat': Field(
        'Phần trăm VAT, từ 0 đến 100. Bỏ trống là 0. Không gộp phí sàn hay tiền ship vào đây.',
        default=0,
        allowed='phải nằm trong khoảng 0 đến 100',
        accepts=lambda n: 0 <= n <= 100,
    ),
    'lam_tron': Field(
        'Giá cuối được đẩy lên cho chẵn theo số tiền này, ví dụ 500. Ghi 0 là để nguyên. Bỏ trống là 1000.',
        money=True,
        default=1000,
        allowed='không được là số âm',
        accepts=lambda n: n >= 0,
    ),
}


def vn(number, places=2):
    """2350000.5 -> '2.350.000,5'"""
    text = f'{abs(round(Fraction(number) * 10**places)):0{places + 1}d}'
    whole, tail = text[:-places], text[-places:].rstrip('0')
    sign = '-' if number < 0 and (whole.strip('0') or tail) else ''
    return sign + f'{int(whole):,}'.replace(',', '.') + (f',{tail}' if tail else '')


# ---- reading

def read_text(raw, money):
    """Returns (number, doubtful). Raises Refusal with the reason only; the caller adds the field name."""
    text = ' '.join(unicodedata.normalize('NFC', raw).split())
    if len(text) > LONGEST_TEXT:
        raise Refusal('dài quá, không giống một con số')
    shape = re.fullmatch(r'([+-]?)([0-9]+(?:[., ][0-9]+)*) ?([^0-9., ]*)', text)
    if not shape:
        raise Refusal('không đọc được thành số. Hãy ghi đủ số, ví dụ 85000')
    sign, body, unit = shape.groups()
    unit = unit.casefold()
    if unit and unit not in CURRENCY | {'%'}:
        raise Refusal('có chữ đi kèm nên không chắc là bao nhiêu. Hãy ghi đủ số, ví dụ 85000')
    if unit and money == (unit == '%'):
        raise Refusal(f'sai đơn vị, chỗ này cần {"số tiền" if money else "số phần trăm"}')

    groups, marks = re.split('[., ]', body), re.findall('[., ]', body)
    decimal, doubtful = '', False
    if len(marks) == 1 and marks != [' ']:
        front, behind = groups
        doubtful = len(front) <= 3 and front[0] != '0' and len(behind) == 3
        if doubtful and not money and marks == ['.']:
            small = f'{front},{behind}'.rstrip('0').rstrip(',')
            raise Refusal(f'có thể là {small} hoặc {front}{behind}. Hãy ghi lại theo một trong hai cách')
        if not (doubtful and money):
            decimal = groups.pop()
    elif len(marks) > 1 and marks[-1] != ' ' and marks[-1] not in marks[:-1]:
        decimal = groups.pop()
        marks.pop()
    # What is left must be thousands: one kind of mark, a short first group, then threes.
    if len(groups) > 1 and (
        len(set(marks)) > 1
        or len(groups[0]) > 3
        or groups[0][0] == '0'
        or any(len(group) != 3 for group in groups[1:])
    ):
        raise Refusal('có dấu chấm, dấu phẩy không đúng chỗ. Hãy ghi số liền, ví dụ 85000')
    return Fraction(f'{sign}{"".join(groups)}.{decimal or 0}'), doubtful


def read_field(name, raw):
    """Returns (number or None, note about a doubtful reading or None)."""
    field = FIELDS[name]
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if name == 'gia_von':
            raise Refusal('Thiếu gia_von: cần biết một món tốn bao nhiêu tiền thì mới tính được giá.')
        return (None if field.default is None else Fraction(field.default)), None

    note = None
    if isinstance(raw, str):
        got = raw.strip()
        shown = got if len(got) <= LONGEST_TEXT else got[:LONGEST_TEXT] + '...'
        try:
            number, doubtful = read_text(got, field.money)
        except Refusal as reason:
            raise Refusal(f'{name} nhận được "{shown}": {reason}.') from None
        if doubtful:
            note = f'"{got}" được hiểu là {vn(number, 3)}{" đồng" if field.money else "%"}'
    elif isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise Refusal(f'{name} phải là một con số.')
    else:
        try:
            finite = math.isfinite(raw)
        except OverflowError:  # an int too long for a float
            finite = False
        if not finite:
            raise Refusal(f'{name} không phải một con số dùng được.')
        # repr keeps 33.3 as 33.3 instead of its binary neighbour.
        number = Fraction(repr(raw))
    if not field.accepts(number):
        raise Refusal(f'{name} {field.allowed}.')
    return number, note


# ---- pricing

def price_tag(numbers):
    """Exact amounts for one item, from the numbers read for every name in FIELDS."""
    cost, vat, step = numbers['gia_von'], numbers['vat'], numbers['lam_tron']
    if numbers['ty_le_markup'] is None:
        net = cost / (1 - numbers['bien_loi_nhuan'] / 100)
    else:
        net = cost * (1 + numbers['ty_le_markup'] / 100)
    with_vat = 1 + vat / 100
    sticker = net * with_vat
    if step:
        sticker = math.ceil(sticker / step) * step
    before_vat = sticker / with_vat
    gain = before_vat - cost
    return {
        'gia_von': cost,
        'gia_niem_yet': sticker,
        'gia_truoc_vat': before_vat,
        'lai_moi_don_vi': gain,
        'markup_tuong_duong': gain / cost * 100,
        'bien_loi_nhuan_thuc': gain / before_vat * 100 if before_vat else Fraction(0),
        'vat': vat,
        'lam_tron_theo': step,
    }


def sentence(row, notes):
    parts = [f'Lưu ý cách đọc số: {name} {note}.' for name, note in notes.items()]
    price = f'Giá bán {vn(row["gia_niem_yet"])} đồng'
    if row['vat']:
        price += f', đã gồm VAT {vn(row["vat"])}% (chưa VAT là {vn(row["gia_truoc_vat"])} đồng)'
    parts.append(price + '.')
    gain, cost = row['lai_moi_don_vi'], vn(row['gia_von'])
    if gain > 0:
        parts.append(
            f'Vốn {cost} đồng, mỗi món lãi {vn(gain)} đồng, bằng {vn(row["bien_loi_nhuan_thuc"])}% giá bán'
            f'{" chưa VAT" if row["vat"] else ""}.'
        )
    elif gain < 0:
        parts.append(f'Vốn {cost} đồng, bán giá này mỗi món LỖ {vn(-gain)} đồng.')
    else:
        parts.append(f'Vốn {cost} đồng, giá này chỉ hòa vốn, không có lãi.')
    return ' '.join(parts)


def handle(args, _ctx=None):
    given = args if isinstance(args, dict) else {}
    try:
        numbers, notes = {}, {}
        for name in FIELDS:
            numbers[name], note = read_field(name, given.get(name))
            if note:
                notes[name] = note
        exact = price_tag(numbers)
        try:
            rounded = {key: float(round(value, 2)) for key, value in exact.items()}
        except OverflowError:
            raise Refusal('Kết quả lớn quá mức tính được. Hãy kiểm tra lại gia_von và các số đi kèm.') from None
    except Refusal as reason:
        return f'ERROR: {reason}'
    answer = {'tom_tat': sentence({key: round(value, 2) for key, value in exact.items()}, notes)}
    if notes:
        answer['da_hieu'] = notes
    answer['dat_theo'] = 'bien_loi_nhuan' if numbers['ty_le_markup'] is None else 'markup'
    answer.update({key: int(n) if n.is_integer() and abs(n) < 2**53 else n for key, n in rounded.items()})
    return json.dumps(answer, ensure_ascii=False)


def register(ctx):
    ctx.register_tool(
        name=TOOL,
        description=(
            'Tính giá bán một món từ giá vốn. Chọn mức lãi theo giá bán (bien_loi_nhuan) hoặc theo giá vốn '
            '(ty_le_markup), thêm VAT và làm tròn lên nếu cần. Kết quả có giá niêm yết và tiền lãi hoặc lỗ thật '
            'của giá đó. Có da_hieu nghĩa là một số có hai cách đọc: báo người dùng trước khi nói giá. '
            'Tool chỉ tính, không đổi giá ở đâu cả.'
        ),
        handler=handle,
        schema={
            'type': 'object',
            'properties': {name: {'type': 'number', 'description': field.about} for name, field in FIELDS.items()},
            'required': ['gia_von'],
        },
        min_mode='readonly',
        emoji='🪙',
    )
