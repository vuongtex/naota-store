"""Tests of the naota.crm pack against the real inbox store of a NAOTA checkout.

    NAOTA_OS_DIR=<NAOTA checkout> python tests/naota.crm/test_so_khach.py

State goes to a temporary folder. Nothing touches the network or a real account. The shop in here
sells curtains and does not exist.
"""

import asyncio
import csv
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
from datetime import timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
if not os.environ.get('NAOTA_OS_DIR'):
    sys.exit('set NAOTA_OS_DIR to a NAOTA checkout')
GOI = Path(__file__).resolve().parents[2] / 'packs' / 'naota.crm'
_tam = tempfile.TemporaryDirectory(prefix='so-khach-', ignore_cleanup_errors=True)
os.environ['NAOTA_STATE_DIR'] = str(Path(_tam.name) / 'state')
sys.path.insert(0, str(Path(os.environ['NAOTA_OS_DIR']).resolve() / 'server'))

import conversations as kho  # noqa: E402
import localefmt  # noqa: E402
import plugins_host  # noqa: E402
import yaml  # noqa: E402

GIO = 3600


class CoShop(unittest.TestCase):
    """A fresh inbox and a fresh brain for every test, with the plugin on the app's own context."""

    def setUp(self):
        self.cho = Path(tempfile.mkdtemp(dir=_tam.name))
        self.brain = self.cho / 'brain'
        self.brain.mkdir()
        kho.close()
        kho.DB_PATH = self.cho / 'hop-thu.sqlite3'
        thu_muc = GOI / 'plugins' / 'crm'
        spec = importlib.util.spec_from_file_location('goi_crm', thu_muc / 'plugin.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.ctx = plugins_host.PluginContext('crm', 'pack', thu_muc, str(self.brain))
        mod.register(self.ctx)
        self.tool = {t['name']: t for t in self.ctx._tools}
        self.stt = 0

    def tearDown(self):
        kho.close()

    def nhan_tin(self, chat, chu, truoc=0.0, ai='customer', ten='', kenh='messenger', **them):
        self.stt += 1
        su_kien = {
            'channel': kenh, 'account_id': 'rem-xinh', 'account_name': 'Rèm Xinh', 'external_chat_id': chat,
            'sender_type': ai, 'sender_id': chat if ai == 'customer' else '', 'sender_name': ten or chat,
            'text': chu, 'external_message_id': f'm{self.stt}', 'created_at': time.time() - truoc, **them,
        }  # fmt: skip
        return kho.ghi_su_kien(su_kien)

    def goi(self, ten, **args):
        return asyncio.run(self.tool[ten]['handler'](args, self.ctx))

    def lay(self, ten, **args):
        ra = self.goi(ten, **args)
        self.assertFalse(ra.startswith('ERROR:'), ra)
        return json.loads(ra)


class HopThu(CoShop):
    def test_cuoc_ghim_cu_khong_chen_len_dau(self):
        cu = self.nhan_tin('khach-ghim', 'hỏi từ tuần trước', 7 * 24 * GIO)['conversation_id']
        moi = self.nhan_tin('khach-moi', 'vừa hỏi xong')['conversation_id']
        kho.dat_ghim(cu, True)
        self.assertEqual([c['id'] for c in self.lay('crm_hoi_thoai')['hoi_thoai']], [moi, cu])
        mot = self.lay('crm_hoi_thoai', limit=1)
        self.assertEqual([c['id'] for c in mot['hoi_thoai']], [moi])
        self.assertTrue(mot['con_nua'])

    def test_doc_xong_van_con_dau_chua_doc(self):
        ma = self.nhan_tin('a', 'rèm vải bố giá sao')['conversation_id']
        self.lay('crm_hoi_thoai', hoi_thoai_id=ma)
        self.lay('crm_ho_so_khach', q='a')
        self.lay('crm_cho_tra_loi', gio=0)
        self.assertEqual(self.lay('crm_hoi_thoai', chua_doc=True)['so_hoi_thoai'], 1)

    def test_o_bo_trong_kieu_model(self):
        self.nhan_tin('a', 'chào shop', ten='Cô Lụa')
        self.assertEqual(self.lay('crm_ho_so_khach', khach_id=0, q='Lụa')['khach']['ten'], 'Cô Lụa')
        self.assertEqual(self.lay('crm_hoi_thoai', hoi_thoai_id=0, q='', kenh='')['so_hoi_thoai'], 1)

    def test_dem_nguoi_cho_qua_mot_trang(self):
        for i in range(205):
            self.nhan_tin(f'k{i}', 'còn mẫu này không', 5 * GIO)
        self.nhan_tin('t1', 'hỏi bên này', kenh='telegram')
        self.nhan_tin('k0', 'dạ còn ạ', ai='human')
        xong = self.nhan_tin('k1', 'thôi khỏi', GIO)['conversation_id']
        kho.dat_che_do(xong, 'closed')
        self.assertEqual(self.lay('crm_thong_ke', kenh='messenger')['cho_tra_loi'], 203)
        self.assertEqual(self.lay('crm_thong_ke')['cho_tra_loi'], 204)

    def test_tran_cao_nhat(self):
        for i in range(210):
            self.nhan_tin(f'k{i}', 'ừ', 5 * GIO + i)
        for i in range(300):
            self.nhan_tin('k0', 'ừ', 5 * GIO)
        # Rows are counted as handed over by the store; the page budget may still trim what is shown.
        hoi = []
        for ten in ('cho_tra_loi', 'tim_tin'):
            that = getattr(kho, ten)
            self.addCleanup(setattr, kho, ten, that)
            setattr(kho, ten, lambda *a, _that=that, **k: hoi.append(len(ra := _that(*a, **k))) or ra)
        self.assertTrue(self.lay('crm_cho_tra_loi', limit=999)['con_nua'])
        self.assertTrue(self.lay('crm_tim_tin', q='ừ', limit=999)['con_nua'])
        self.assertEqual(hoi, [200, 500])

    def test_ho_so_dai_van_co_tin_moi_cua_moi_cuoc(self):
        for i in range(40):
            self.nhan_tin('lua', f'riêng {i} ' + 'x' * 1500, 100 - i, ten='Lụa')
            self.nhan_tin('nhom', f'nhóm {i} ' + 'y' * 1500, 100 - i, ten='Lụa', sender_id='lua',
                          chat_type='group', chat_title='Thợ treo rèm')  # fmt: skip
        ra = self.goi('crm_ho_so_khach', q='Lụa', so_tin=40)
        self.assertLessEqual(len(ra), 40_000)
        hs = json.loads(ra)
        self.assertIn('rut_gon', hs)
        self.assertEqual(len(hs['hoi_thoai']), 2)
        for c in hs['hoi_thoai']:
            so = [int(m['text'].split()[1]) for m in c['tin_gan_nhat']]
            self.assertEqual(so, list(range(40 - len(so), 40)))
            self.assertGreater(len(so), 5)

    def test_tin_toan_ky_tu_la_van_doc_duoc(self):
        ma = self.nhan_tin('a', 'đầu tin ' + '\x01' * 7900)['conversation_id']
        ra = self.goi('crm_hoi_thoai', hoi_thoai_id=ma)
        self.assertLessEqual(len(ra), 40_000)
        self.assertTrue(json.loads(ra)['tin'][0]['text'].startswith('đầu tin'))

    def test_danh_sach_nhan_dai_khong_tran(self):
        for i in range(60):
            k = self.nhan_tin(f'k{i}', 'chào')['customer_id']
            kho.dat_tag_khach(k, [f'nhãn số {i}-{j} ' + 'z' * 25 for j in range(30)])
        for ten in ('crm_thong_ke', 'crm_khach_hang'):
            ra = self.goi(ten)
            self.assertLessEqual(len(ra), 40_000)
            self.assertIn('rut_gon', json.loads(ra))

    def test_gio_theo_chu_shop(self):
        goc, localefmt.tz = localefmt.tz, lambda: timezone(timedelta(hours=12, minutes=45))
        try:
            self.nhan_tin('a', 'chào', created_at=1_800_000_000)
            self.assertEqual(self.lay('crm_hoi_thoai')['hoi_thoai'][0]['luc'], '2027-01-15 20:45')
        finally:
            localefmt.tz = goc


class NhanVaGhiChu(CoShop):
    def test_nhan_co_ky_tu_dai_dien(self):
        a = self.nhan_tin('a', 'x')['customer_id']
        b = self.nhan_tin('b', 'x')['customer_id']
        c = self.nhan_tin('c', 'x')['customer_id']
        self.lay('crm_gan_tag', khach_id=a, them=['giảm 5%'])
        self.lay('crm_gan_tag', khach_id=b, them=['giảm 50 nghìn'])
        self.lay('crm_gan_tag', khach_id=c, them=['rèm "cuốn"'])
        self.assertEqual([k['id'] for k in self.lay('crm_khach_hang', tag='giảm 5%')['khach']], [a])
        self.assertEqual([k['id'] for k in self.lay('crm_khach_hang', tag='rèm "cuốn"')['khach']], [c])

    def test_mang_gui_dang_chu(self):
        a = self.nhan_tin('a', 'x')['customer_id']
        ra = self.lay('crm_gan_tag', khach_id=a, them='["chờ báo giá", "ở Huế"]')
        self.assertEqual(ra['khach']['tags'], ['chờ báo giá', 'ở Huế'])

    def test_o_trong_khong_xoa_nhan(self):
        a = self.nhan_tin('a', 'x')['customer_id']
        self.lay('crm_gan_tag', khach_id=a, them=['ở Huế'])
        for trong in ('', '  ', ',,', [''], None):
            self.assertEqual(self.lay('crm_gan_tag', khach_id=a, tags=trong)['khach']['tags'], ['ở Huế'], trong)
        self.assertEqual(self.lay('crm_gan_tag', khach_id=a, tags=[])['khach']['tags'], [])

    def test_qua_30_nhan_thi_noi_ra(self):
        a = self.nhan_tin('a', 'x')['customer_id']
        ra = self.lay('crm_gan_tag', khach_id=a, tags=[f'n{i}' for i in range(33)])
        self.assertEqual(len(ra['khach']['tags']), 30)
        self.assertTrue(ra['luu_y'])

    def test_goi_sai_thi_chua_ghi_gi(self):
        a = self.nhan_tin('a', 'x')['customer_id']
        self.assertTrue(self.goi('crm_gan_tag', khach_id=a, ghi_chu='mới', them={'k': 1}).startswith('ERROR:'))
        self.assertEqual(kho.khach(a)['note'], '')


class FileExcel(CoShop):
    def doc(self, **loc):
        ra = self.lay('crm_xuat_csv', **loc)
        return ra, (self.brain / ra['file']).read_bytes().decode('utf-8-sig')

    def test_khong_o_nao_chay_cong_thuc_ke_ca_may_tach_bang_cham_phay(self):
        bay = [
            '=1+1', '＝1+1', '  @x', '\n-2', 'tên;=1+1', 'dòng một\n+cmd', 'x;\t@y', '"=1+1"', '\r=1',
            'x;"=1+1&"', 'x\n"=1+1&"', 'x; ""\t"-3','+84 912 345 678', '+12345', '+1234567890123456', '+84912345678;=1',
        ]  # fmt: skip
        for i, chu in enumerate(bay):
            k = self.nhan_tin(f'b{i}', 'x')['customer_id']
            kho.dat_ghi_chu_khach(k, chu)
            kho.dat_tag_khach(k, [chu])
        _, chu = self.doc()
        for dau in ',;':
            for dong in csv.reader(io.StringIO(chu, newline=''), delimiter=dau):
                for o in dong:
                    self.assertNotRegex(o, r'^\s*[=+\-@＝＋－＠]')
        self.assertEqual(len(list(csv.reader(io.StringIO(chu, newline='')))), len(bay) + 1)

    def test_so_dien_thoai_giu_nguyen(self):
        for so in ('+841234', '+84912345678', '+123456789012345'):
            k = self.nhan_tin(so, 'x', kenh='whatsapp')['customer_id']
            kho.dat_ghi_chu_khach(k, so)
        _, chu = self.doc()
        for hang in list(csv.reader(io.StringIO(chu, newline='')))[1:]:
            self.assertEqual(hang[4], hang[6])
            self.assertEqual(hang[4], hang[1])
            self.assertRegex(hang[4], r'^\+\d+$')

    def test_nhieu_lan_xuat_cung_luc(self):
        self.nhan_tin('a', 'x', ten='Bác Gấm')
        cac_file = {self.doc()[0]['file'] for _ in range(4)}
        self.assertEqual(len(cac_file), 4)
        self.assertEqual(len(list((self.brain / 'exports').iterdir())), 4)

    def test_khong_ai_khop(self):
        ra, chu = self.doc(q='không có người này')
        self.assertEqual((ra['so_khach'], len(chu.splitlines())), (0, 1))


class GoiVaChu(unittest.TestCase):
    def chu(self):
        return {p: p.read_text(encoding='utf-8') for p in GOI.rglob('*') if p.suffix in ('.md', '.yaml', '.py')}

    def test_cong_cu_nhac_trong_bai_deu_co_that(self):
        khai = yaml.safe_load((GOI / 'plugins/crm/plugin.yaml').read_text(encoding='utf-8'))['tools']
        for tep, chu in self.chu().items():
            if tep.suffix == '.md':
                self.assertLessEqual(set(re.findall(r'\bcrm_[a-z_]*[a-z]', chu)), set(khai), tep.name)

    def test_ban_naota_toi_thieu_noi_giong_nhau(self):
        ban = yaml.safe_load((GOI / 'naota-pack.yaml').read_text(encoding='utf-8'))['compat']['app'].lstrip('>=')
        self.assertIn(ban, (GOI / 'docs/HUONG-DAN.md').read_text(encoding='utf-8'))
        self.assertIn(f"CAN_APP = '{ban}'", (GOI / 'plugins/crm/plugin.py').read_text(encoding='utf-8'))

    def test_khong_gach_dai_va_mo_ta_vua_cho(self):
        for tep, chu in self.chu().items():
            self.assertNotIn(chr(0x2014), chu, tep.name)
        mo_ta = yaml.safe_load((GOI / 'naota-pack.yaml').read_text(encoding='utf-8'))['description']
        self.assertTrue(all(len(v) <= 300 for v in mo_ta.values()))


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        kho.close()
