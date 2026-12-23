"""Tests for packs/naota.pricing. Run: python tests/naota.pricing/test_bang_gia.py

With NAOTA_OS_DIR set, NAOTA's own installer inspects the pack too.
"""

import importlib.util
import io
import json
import math
import os
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
PACK = Path(__file__).resolve().parents[2] / 'packs' / 'naota.pricing'
SKILL = (PACK / 'skills/dat-gia-ban/SKILL.md').read_text(encoding='utf-8')


class Desk:
    """Stands in for the plugin host and keeps the one tool it is given."""

    def register_tool(self, **tool):
        self.tool = tool


def open_desk():
    spec = importlib.util.spec_from_file_location('pricing_under_test', PACK / 'plugins/pricing/plugin.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    desk = Desk()
    module.register(desk)
    return desk


DESK = open_desk()


def call(args):
    return DESK.tool['handler'](args, None)


def sell(cost, **rest):
    return json.loads(call({'gia_von': cost, **rest}))


class Prices(unittest.TestCase):
    def test_round_prices_stay_where_they_are(self):
        for thousands in range(10, 400, 10):
            for percent in (10, 20, 30, 70):
                price = sell(thousands * 1000, ty_le_markup=percent)['gia_niem_yet']
                self.assertEqual(price, thousands * 1000 + thousands * 10 * percent)

    def test_rounding_only_goes_up(self):
        self.assertEqual(sell(18200, ty_le_markup=0, lam_tron=100)['gia_niem_yet'], 18200)
        self.assertEqual(sell(18201, ty_le_markup=0, lam_tron=100)['gia_niem_yet'], 18300)

    def test_decimal_percent_is_not_distorted(self):
        self.assertEqual(sell(1000000, ty_le_markup=33.3, lam_tron=0)['gia_niem_yet'], 1333000)

    def test_summary_says_gain_loss_or_nothing(self):
        self.assertIn('lãi 9.000 đồng', sell(36000, ty_le_markup=25)['tom_tat'])
        self.assertIn('LỖ 9.000 đồng', sell(36000, ty_le_markup=-25)['tom_tat'])
        self.assertIn('hòa vốn', sell(36000, ty_le_markup=0)['tom_tat'])


class Texts(unittest.TestCase):
    def test_doubtful_amount_is_told_before_the_price(self):
        got = sell('36.000', ty_le_markup=25)
        self.assertEqual((got['gia_von'], got['gia_niem_yet']), (36000, 45000))
        self.assertLess(got['tom_tat'].index('"36.000"'), got['tom_tat'].index('45.000'))

    def test_summary_opens_with_every_doubtful_reading(self):
        got = sell('36.000', ty_le_markup='7,125', lam_tron='1.000')
        self.assertEqual(set(got['da_hieu']), {'gia_von', 'ty_le_markup', 'lam_tron'})
        opening, price = got['tom_tat'].split('Giá bán', 1)
        self.assertTrue(opening.startswith('Lưu ý cách đọc số'), opening)
        for note in got['da_hieu'].values():
            self.assertIn(note, opening)

    def test_doubtful_percent_offers_both_spellings(self):
        text = call({'gia_von': 36000, 'ty_le_markup': '17.250'})
        self.assertTrue(text.startswith('ERROR:') and '17,25 ' in text and '17250' in text, text)

    def test_mixed_marks(self):
        for text, value in {'1 234 567,5': 1234567.5, '12,345,678.9': 12345678.9, '640 000 Đ': 640000}.items():
            self.assertEqual(sell(text)['gia_von'], value, text)
        for text in ('1.234 567', '1,234 567.8', '12 34', '1.234.567.8', '+-5', '- 5', '٣٤', '9' * 5000, 'đ', '%'):
            answer = call({'gia_von': text})
            self.assertTrue(answer.startswith('ERROR: gia_von'), (text[:20], answer))

    def test_huge_numbers_are_answered_politely(self):
        for args in ({'gia_von': 10**5000}, {'gia_von': 1.7e308, 'ty_le_markup': 5000}, {'gia_von': 5, 'lam_tron': 10**400}):
            self.assertTrue(call(args).startswith('ERROR: '), args)


def keeps(price, cost, fee=0, vat=0):
    """What stays with the owner: VAT out, platform fee out, cost out."""
    return price / (1 + vat / 100) - price * fee / 100 - cost


def told(number):
    return f'{number:,.0f}'.replace(',', '.')


class SkillText(unittest.TestCase):
    """If the arithmetic or an example changes, one of the two tells shop owners something false."""

    def shown(self, *numbers):
        for number in numbers:
            self.assertIn(told(number), SKILL)

    def test_sample_item(self):
        self.assertAlmostEqual((80000 - 48000) / 80000, 0.40)
        new = sell(57000, bien_loi_nhuan=40)
        self.assertEqual((new['gia_niem_yet'], new['lai_moi_don_vi']), (95000, 38000))
        self.shown(48000, 80000, 32000, 57000, 95000, 38000)

    def test_platform_fee(self):
        price = sell(85000, bien_loi_nhuan=14 + 25)['gia_niem_yet']
        self.assertEqual((price, round(keeps(price, 85000, 14))), (140000, 35400))
        self.shown(price, price * 14 / 100, 35400)

    def test_supplier_rise(self):
        before = round(keeps(160000, 95000, 12))
        self.assertEqual((before, round(keeps(160000, 110000, 12))), (45800, 30800))
        same_money = sell(110000 + before, bien_loi_nhuan=12)['gia_niem_yet']
        share = before / 160000 * 100
        self.assertEqual(share, 28.625)
        same_share = sell(110000, bien_loi_nhuan=share + 12)['gia_niem_yet']
        self.assertEqual((same_money, same_share), (178000, 186000))
        for price in (160000, same_money, same_share):
            self.shown(price, price * 12 / 100, keeps(price, 110000, 12))
        self.shown(before, 110000 + before)

    def test_discount(self):
        for fee, was, now, items in ((0, 110000, 78000, 15), (12, 71600, 43440, 17)):
            self.assertEqual((round(keeps(320000, 210000, fee)), round(keeps(288000, 210000, fee))), (was, now))
            self.assertEqual(math.ceil(10 * was / now), items)
            self.shown(was, now)
            self.assertIn(f'phải bán {items} áo', SKILL)
        floor = sell(210000, bien_loi_nhuan=12, lam_tron=0)['gia_niem_yet']
        self.assertEqual(round(floor), 238636)
        self.shown(floor)

    def test_same_money_survives_fee_and_vat(self):
        """The method of 'Giữ đúng một số tiền': never less than promised, and exact without rounding."""
        for cost in (23000, 138000, 940000):
            for money in (4000, 34800, 250000):
                for fee in (0, 6.5, 14, 25):
                    for vat in (0, 8, 10):
                        ask = {'bien_loi_nhuan': fee * (1 + vat / 100), 'vat': vat}
                        exact = sell(cost + money, lam_tron=0, **ask)['gia_niem_yet']
                        self.assertAlmostEqual(keeps(exact, cost, fee, vat), money, delta=0.02)
                        rounded = sell(cost + money, **ask)['gia_niem_yet']
                        self.assertGreaterEqual(keeps(rounded, cost, fee, vat), money - 0.02)

    def test_only_real_fields_are_named(self):
        known = set(DESK.tool['schema']['properties']) | set(sell(1000)) | {'da_hieu'}
        self.assertLessEqual({w for w in re.findall(r'`([a-z_]+)`', SKILL)}, known)


class Packaging(unittest.TestCase):
    def test_store_descriptions_are_short(self):
        import yaml

        texts = yaml.safe_load((PACK / 'naota-pack.yaml').read_text(encoding='utf-8'))['description']
        for language in ('vi', 'en'):
            self.assertLessEqual(len(texts[language]), 300, language)

    @unittest.skipUnless(os.environ.get('NAOTA_OS_DIR'), 'needs NAOTA_OS_DIR')
    def test_installer_takes_it(self):
        with tempfile.TemporaryDirectory() as state:
            os.environ['NAOTA_STATE_DIR'] = state
            sys.path.insert(0, str(Path(os.environ['NAOTA_OS_DIR']) / 'server'))
            import pack_install

            packed = io.BytesIO()
            with zipfile.ZipFile(packed, 'w') as archive:
                for item in PACK.rglob('*'):
                    if item.is_file() and '__pycache__' not in item.parts:
                        archive.write(item, item.relative_to(PACK).as_posix())
            report = pack_install.soi(packed.getvalue(), 'pricing.zip')
            self.assertTrue(report.get('ok'), report)


if __name__ == '__main__':
    unittest.main()
