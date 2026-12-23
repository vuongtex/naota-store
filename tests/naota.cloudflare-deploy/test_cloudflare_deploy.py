"""Tests for the Cloudflare deploy pack.

    NAOTA_OS_DIR=<naota checkout> python tests/naota.cloudflare-deploy/test_cloudflare_deploy.py

Wrangler, npm and node never run: `subprocess.Popen` is replaced by a stand-in that starts a tiny
Python script instead, so process handling is real and nothing leaves the machine.
"""

import ast
import asyncio
import contextlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(os.environ['NAOTA_OS_DIR']) / 'server'))
PACK = Path(__file__).resolve().parents[2] / 'packs' / 'naota.cloudflare-deploy'
_spec = importlib.util.spec_from_file_location(
    'cloudflare_deploy_plugin', PACK / 'plugins' / 'cloudflare-deploy' / 'plugin.py'
)
plugin = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = plugin
_spec.loader.exec_module(plugin)

TOKEN = 'tok-may-may-0099'
REAL_POPEN = subprocess.Popen


class Shop(unittest.TestCase):
    """A brain with one Pages folder and one Worker folder, owned by a sewing shop."""

    def setUp(self):
        base = tempfile.TemporaryDirectory(prefix='may do ', ignore_cleanup_errors=True)
        self.addCleanup(base.cleanup)
        self.base = Path(base.name).resolve()
        self.brain = self.base / 'brain'
        self.page = self.brain / 'site' / 'ao-dai'
        self.worker = self.brain / 'dat-lich'
        self.page.mkdir(parents=True)
        self.worker.mkdir()
        (self.page / 'index.html').write_text('<h1>Áo dài</h1>', encoding='utf-8')
        self.configure({'name': 'dat-lich'})

        self.rows = [{'id': 'c1', 'connector_id': 'cloudflare', 'label': 'May An', 'slug': 'may-an'}]
        store = types.ModuleType('mcp_store')
        store.list_connections = lambda: self.rows
        store.connection_secrets = lambda cid: {'api_token': TOKEN}
        coding = types.ModuleType('coding_store')
        coding.danh_sach_thu_muc = mock.Mock(side_effect=RuntimeError('no database'))
        self.started, self.scripts = [], []
        for patch in (
            mock.patch.dict(sys.modules, mcp_store=store, coding_store=coding),
            mock.patch.object(plugin, '_program', lambda name: name),
            mock.patch.object(plugin.subprocess, 'Popen', self.popen),
        ):
            patch.start()
            self.addCleanup(patch.stop)

        self.tools = {}
        ctx = types.SimpleNamespace(
            vault_root=str(self.brain),
            register_tool=lambda name, text, handler, **more: self.tools.update({name: handler}),
        )
        plugin.register(ctx)
        self.ctx = ctx

    def popen(self, command, **options):
        if command[0] == 'taskkill':
            return REAL_POPEN(command, **options)
        self.started.append((command, options))
        script = self.scripts.pop(0) if self.scripts else 'print("v24.0.0")'
        return REAL_POPEN([sys.executable, '-I', '-c', script], **options)

    def configure(self, settings, name='wrangler.json'):
        (self.worker / name).write_text(json.dumps(settings), encoding='utf-8')

    def call(self, tool, **args):
        return json.loads(asyncio.run(self.tools[tool](args, self.ctx)))

    def publish(self, **args):
        return self.call('cf_pages_deploy', path='site/ao-dai', project_name='ao-dai', **args)

    def assertStopped(self, result, *words):
        self.assertIs(result['ok'], False)
        self.assertEqual(self.started, [])
        for word in words:
            self.assertIn(word, result['error'])


class PublicFolders(Shop):
    def test_folder_holding_the_brain_is_refused(self):
        row = {'duong_dan': str(self.base)}
        sys.modules['coding_store'].danh_sach_thu_muc = lambda: [row, {'duong_dan': 'relative'}, None]
        result = self.call('cf_pages_deploy', path=str(self.base), project_name='ao-dai')
        self.assertStopped(result, 'bộ não', 'Trước đây', 'thư mục con', 'tên dự án cũ', 'xóa các lần đăng cũ')

    def test_secret_file_message_says_what_to_do(self):
        (self.page / '.git').mkdir()
        (self.page / '.git' / '.env').write_text('not uploaded')
        self.assertTrue(self.publish()['ok'])
        self.started.clear()
        (self.page / 'anh').mkdir()
        (self.page / 'anh' / '.env.local').write_text('A=1')
        self.assertStopped(self.publish(), 'anh/.env.local', 'Trước đây', '1. Chuyển tệp đó', '2. ', 'thư mục con', 'đổi mọi mật khẩu')

    def test_worker_public_folder_follows_the_same_rules(self):
        public = self.worker / 'public'
        public.mkdir()
        (public / '.env').write_text('A=1')
        self.configure({'name': 'dat-lich', 'assets': {'directory': 'public'}})
        refusal = self.call('cf_worker_deploy', path='dat-lich')
        self.assertStopped(refusal, 'Trước đây', '1. Chuyển', '.assetsignore', 'mục assets', 'đổi mọi mật khẩu')
        # Doing exactly what the message says must work.
        lines = re.search(r'ghi hai dòng (\S+) và (\S+) ', refusal['error']).groups()
        (public / '.assetsignore').write_text('# riêng\n' + '\n'.join(lines), encoding='utf-8')
        self.assertTrue(self.call('cf_worker_deploy', path='dat-lich')['ok'])
        self.started.clear()
        (public / '.assetsignore').write_text('.env*\n!.env\n')
        self.assertStopped(self.call('cf_worker_deploy', path='dat-lich'), '.env')

    def test_assetsignore_is_read_like_gitignore(self):
        standard = '.dev.vars*\n!.dev.vars.example\n.env*\n!.env.example\n'
        cases = [  # rules, secret file, may the deploy go on
            (standard, '.env', True),
            (standard, 'a/b/.env.production', True),
            (standard, '.dev.vars', True),
            ('!.env\n.env*', '.env', True),
            ('.env*\n!.ENV', '.env', False),
            ('/.env', '.env', True),
            ('/.env', 'a/.env', False),
            ('**/.env', '.env', True),
            ('**/.env', 'a/b/.env', True),
            ('a/**/.env', 'a/.env', True),
            ('a/**/.env', 'b/.env', False),
            ('a/**', 'a/b/.env', True),
            ('a/*', 'a/b/.env', True),
            ('a/*.local', 'x/a/.env.local', False),
            ('rieng/', 'x/rieng/.env', True),
            ('rieng/\n!.env', 'rieng/.env', False),
            ('rieng/*\n!rieng/.env', 'rieng/.env', False),
            ('.env/', '.env', False),
            ('.env.?', '.env.a', True),
            ('.env.?', '.env.ab', False),
            ('.en[v]', '.env', False),
            ('.env*\n![.]env', '.env', False),
            ('# .env\n\n/\n!', '.env', False),
            ('.env\r\n', '.env', True),
            ('.env  \r\n', '.env', False),
            ('/**\n!anh', 'anh/.env.local', False),
            ('/**\n!anh/', 'anh/.env.local', False),
            ('/**\n!anh/', 'khac/.env.local', True),
            ('/**\n!anh\n.env*', 'anh/.env.local', True),
            ('*\n!*/', 'anh/.env', False),
            ('//.env', '.env', False),
            ('.env*\n!//.env', '.env', False),
            ('.env*\n!', '.env', False),
            ('.env*\n !.env', '.env', False),
            ('b/ ', 'b/.env', False),
            ('b/\n!b/ ', 'b/.env', False),
            ('.env*\n!a**/.env', 'ab/.env', False),
            ('*.py[co]\n.env*', '.env', True),
        ]
        for rules, secret, goes_on in cases:
            with self.subTest(rules=rules, secret=secret), tempfile.TemporaryDirectory() as public:
                (Path(public) / '.assetsignore').write_bytes(rules.encode())
                self.assertIs(plugin._left_out_by_owner(Path(public))(secret), goes_on)

    def test_outside_public_folder_can_be_registered(self):
        self.configure({'assets': {'directory': '../../web'}})
        self.assertStopped(self.call('cf_worker_deploy', path='dat-lich'), 'Trước đây', 'trang Coding', 'thư mục cha', './public')

    def test_home_shortcut_passes_the_same_checks(self):
        homes = {'HOME': str(self.base), 'USERPROFILE': str(self.base)}
        with mock.patch.dict(os.environ, homes):
            page = self.call('cf_pages_deploy', path='~/brain/site/ao-dai', project_name='ao-dai')
            self.assertEqual((page['ok'], Path(page['dir'])), (True, self.page))
            worker = self.call('cf_worker_deploy', path='~/brain/dat-lich')
            self.assertEqual((worker['ok'], Path(worker['dir'])), (True, self.worker))
            (self.base / 'khac').mkdir()
            self.started.clear()
            for path in ('~', '~/khac', '~/brain/../khac', '~/brain'):
                refusal = self.call('cf_pages_deploy', path=path, project_name='ao-dai')
                self.assertStopped(refusal, 'bộ não')
                self.assertStopped(self.call('cf_worker_deploy', path=path))
            self.page.rename(self.brain / '~nhap')
            self.assertTrue(self.call('cf_pages_deploy', path='~nhap', project_name='ao-dai')['ok'])

    def test_template_files_may_be_published(self):
        (self.page / '.env.dist').write_text('A=')
        self.assertTrue(self.publish()['ok'])

    def test_worker_config_cannot_reach_outside_or_cover_the_brain(self):
        self.configure({'assets': {'directory': '../..'}})
        self.assertStopped(self.call('cf_worker_deploy', path='dat-lich'), 'nằm ngoài bộ não')
        self.configure({'assets': {'directory': 'ok'}, 'env': {'thu': {'assets': {'directory': '..'}}}})
        self.assertStopped(self.call('cf_worker_deploy', path='dat-lich', env='thu'), 'ghi chú riêng')

    def test_missing_index_page_is_mentioned(self):
        self.assertNotIn('warning', self.publish())
        (self.page / 'index.html').rename(self.page / 'trang.html')
        self.assertIn('index.html', self.publish()['warning'])


class Accounts(Shop):
    def test_two_matches_are_not_guessed(self):
        self.rows.append({'id': 'c2', 'connector_id': 'cloudflare', 'label': 'may an', 'slug': 'may-an-2'})
        self.assertStopped(self.publish(account='May An'), 'may-an-2')

    def test_every_offered_name_selects_one_connection(self):
        self.rows[:] = [
            {'id': 'k-1', 'connector_id': 'cloudflare', 'label': 'Cloudflare', 'slug': 'cloudflare'},
            {'id': 'k-2', 'connector_id': 'cloudflare', 'label': 'Cloudflare', 'slug': 'cloudflare-2'},
            {'id': 'k-3', 'connector_id': 'cloudflare', 'label': 'Kho vải', 'slug': 'kho-vai'},
        ]
        for wanted in ('cloudflare', 'không có'):
            refusal = self.publish(account=wanted)
            self.assertStopped(refusal)
            offered = re.findall(r'ghi "([^"]+)"', refusal['error'])
            self.assertEqual(len(offered), 3)
            picked = [plugin._matching(self.rows, name) for name in offered]
            self.assertEqual(picked, [[row] for row in self.rows])
        self.assertTrue(self.publish(account=offered[0])['ok'])

    def test_rehearsal_gets_no_token(self):
        result = self.call('cf_worker_deploy', path='dat-lich', dry_run='true')
        self.assertTrue(result['ok'] and result['dry_run'])
        [(command, options)] = self.started
        self.assertIn('--dry-run', command)
        self.assertNotIn(TOKEN, json.dumps(options['env']))

    def test_check_lists_every_problem_and_notes_a_low_level(self):
        self.rows[0]['perm'] = 'safe'
        ready = self.call('cf_deploy_check')
        self.assertTrue(ready['ok'])
        self.assertIn('Được làm hết', ready['note'])
        self.rows.clear()
        self.scripts = ['print("v22.18.9")']
        broken = self.call('cf_deploy_check')
        self.assertFalse(broken['ok'])
        self.assertIn('Node.js', broken['error'])
        self.assertIn('Kết nối dữ liệu', broken['error'])

    def test_whoami_that_is_not_signed_in_is_not_ready(self):
        self.scripts = ['print("v24.0.0")', 'print("You are not authenticated.")']
        self.assertFalse(self.call('cf_deploy_check')['ok'])


class FirstPublish(Shop):
    def said(self, text):
        self.started.clear()
        self.scripts = [f'print({text!r}); raise SystemExit(1)']
        return self.publish()

    def test_current_and_older_wrangler_wording(self):
        for text in (
            'X [ERROR] The Pages project "ao-dai" does not exist.',
            'Project not found',
            'A request failed. [code: 8000007]',
        ):
            result = self.said(text)
            self.assertTrue(result['ok'] and result['project_created'], text)
            self.assertEqual(len(self.started), 3)

    def test_other_missing_things_create_nothing(self):
        for text in (
            'The Pages project "khac" does not exist.',
            'The directory "ao-dai" does not exist.',
            'The account does not exist or you have no access.',
        ):
            result = self.said(text)
            self.assertFalse(result['ok'] or result['project_created'], text)
            self.assertEqual(len(self.started), 1)


class Results(Shop):
    def test_only_real_addresses_are_returned(self):
        self.scripts = [
            'print("docs https://developers.cloudflare.com/x\\n  datlich.example.com (custom domain)\\n'
            '  https://dat-lich.may.workers.dev\\n  https://dat-lich.may.workers.dev")'
        ]
        result = self.call('cf_worker_deploy', path='dat-lich')
        self.assertEqual(
            result['urls'], ['https://dat-lich.may.workers.dev', 'https://datlich.example.com']
        )

    def test_failed_publish_has_no_address(self):
        self.scripts = ['print("https://a.ao-dai.pages.dev"); raise SystemExit(3)']
        result = self.publish()
        self.assertEqual((result['ok'], result['exit_code']), (False, 3))
        self.assertNotIn('urls', result)

    def test_token_is_hidden_even_when_coloured_or_in_the_config(self):
        self.configure({'name': f'x-{TOKEN}'})
        self.scripts = [f'print("{TOKEN[:5]}\\x1b[1m{TOKEN[5:]}")']
        result = self.call('cf_worker_deploy', path='dat-lich')
        self.assertTrue(result['ok'])
        self.assertNotIn(TOKEN, json.dumps(result))

    def test_huge_output_keeps_both_ends(self):
        self.scripts = ['print("FIRST"); print("x" * 5_000_000); print("LAST")']
        shown = self.publish()['output']
        self.assertLess(len(shown), 10_000)
        self.assertTrue(shown.startswith('FIRST') and shown.endswith('LAST'))

    def test_giving_up_stops_the_program(self):
        beat = self.base / 'beat'
        self.scripts = [
            'import time\nwhile True:\n open(%r, "w").write(str(time.time()))\n time.sleep(0.05)' % str(beat)
        ]

        async def impatient():
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(
                    self.tools['cf_pages_deploy']({'path': 'site/ao-dai', 'project_name': 'ao-dai'}, self.ctx), 2
                )

        asyncio.run(impatient())
        time.sleep(2)
        last = beat.read_text()
        time.sleep(0.5)
        self.assertEqual(beat.read_text(), last)


class AppSurface(unittest.TestCase):
    # Each of these was found in the server files of app 1.0.0, the oldest one the pack accepts.
    IN_APP_1_0_0 = {
        'winproc': {'kill_tree', 'no_window'},
        'mcp_store': {'list_connections', 'connection_secrets'},
        'coding_store': {'danh_sach_thu_muc'},
        'ctx': {'register_tool', 'vault_root'},
    }

    def test_only_functions_known_to_the_oldest_app_are_used(self):
        folder = PACK / 'plugins' / 'cloudflare-deploy'
        tree = ast.parse((folder / 'plugin.py').read_text(encoding='utf-8'))
        used, imported = {}, set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {name.name for name in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module)
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id in self.IN_APP_1_0_0:
                    used.setdefault(node.value.id, set()).add(node.attr)
        self.assertEqual(used, self.IN_APP_1_0_0)
        self.assertEqual(
            {name for name in imported if name.split('.')[0] not in sys.stdlib_module_names},
            {'winproc', 'mcp_store', 'coding_store'},
        )
        manifest = (PACK / 'naota-pack.yaml').read_text(encoding='utf-8')
        self.assertIn('app: ">=1.0.0"', manifest)

    def test_the_app_under_test_still_has_them(self):
        server = Path(os.environ['NAOTA_OS_DIR']) / 'server'
        for module, names in self.IN_APP_1_0_0.items():
            if module != 'ctx':
                tree = ast.parse((server / f'{module}.py').read_text(encoding='utf-8'))
                defined = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
                self.assertLessEqual(names, defined, module)


class ConfigFiles(unittest.TestCase):
    TOML = (
        "name = 'may-do' # shop\nmain = \"a#b.js\"\ncompatibility_date = \"2026-02-03\"\n"
        'assets = { directory = "./out", binding = "A" }\n[[routes]]\nname = "no"\n'
        "[env.thu.assets]\ndirectory = './thu'\n"
    )

    def read(self, name, text):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / name).write_text(text, encoding='utf-8')
            return plugin.describe_project(Path(folder))

    def test_toml_with_and_without_the_standard_reader(self):
        for modules in ({}, {'tomllib': None}):
            with mock.patch.dict(sys.modules, modules):
                report, settings = self.read('wrangler.toml', self.TOML)
            self.assertEqual(
                (report['name'], report['main'], report['compatibility_date'], report['assets']),
                ('may-do', 'a#b.js', '2026-02-03', './out'),
            )
            self.assertEqual(settings['env']['thu']['assets']['directory'], './thu')

    def test_json_with_comments_keeps_strings_whole(self):
        text = '\ufeff{"name": "a /* b */ ,]", /* , */ "main": "\\"//x.js", // c\n "assets": {"directory": "d",} }'
        report, _ = self.read('wrangler.jsonc', text)
        self.assertEqual((report['name'], report['main'], report['assets']), ('a /* b */ ,]', '"//x.js', 'd'))


class Skill(unittest.TestCase):
    TEXT = (PACK / 'skills' / 'deploy-cloudflare' / 'SKILL.md').read_text(encoding='utf-8')

    def test_smallest_worker_in_the_skill_is_accepted(self):
        config = next(b for b in re.findall(r'```\n(.*?)```', self.TEXT, re.DOTALL) if '"main"' in b)
        self.assertIn('ngày hôm qua', self.TEXT)
        self.assertEqual(set(json.loads(config)), {'name', 'main', 'compatibility_date'})
        self.assertIn(f'`{json.loads(config)["main"]}`', self.TEXT)

    def test_preview_and_live_addresses_are_told_apart(self):
        answer = self.TEXT.split('## Trả kết quả')[1].split('\n## ')[0]
        self.assertIn('bản xem trước', answer)
        self.assertIn('bản chính', answer)


if __name__ == '__main__':
    unittest.main()
