"""Tests of the Zalo extras pack: `NAOTA_OS_DIR=<NAOTA checkout> python tests/naota.zalo/test_zalo_extras.py`.

No network and no account: the one function that starts the Zalo CLI is replaced by a table of canned answers. The
plugin is loaded by plain file path, the way the oldest loaders do it.
"""

import ast
import asyncio
import importlib.util
import json
import os
import socket
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / 'packs' / 'naota.zalo' / 'plugins' / 'zalo-extras'
if not os.environ.get('NAOTA_OS_DIR'):
    sys.exit('Set NAOTA_OS_DIR to a NAOTA checkout.')
_state = tempfile.TemporaryDirectory(prefix='zalo-extras-', ignore_cleanup_errors=True)
os.environ['NAOTA_STATE_DIR'] = _state.name
sys.path.insert(0, str(Path(os.environ['NAOTA_OS_DIR']) / 'server'))
sys.dont_write_bytecode = True

import conversations  # noqa: E402
import httpx  # noqa: E402
import image_gen  # noqa: E402
import image_vision  # noqa: E402
import localefmt  # noqa: E402
import once_ledger  # noqa: E402
import yaml  # noqa: E402
import zalo_cli  # noqa: E402
import zalo_personal_channel  # noqa: E402

_real_connect, _real_lookup = socket.socket.connect, socket.getaddrinfo


def _local_only(address):
    # Windows event loops talk to themselves over 127.0.0.1; everything else would leave the machine.
    if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1', 'localhost'):
        raise AssertionError(f'a test tried to reach the network: {address}')


def _connect(self, address):
    _local_only(address)
    return _real_connect(self, address)


def _lookup(host, port, *more, **how):
    _local_only((host, port))
    return _real_lookup(host, port, *more, **how)


socket.socket.connect = socket.socket.connect_ex = _connect
socket.getaddrinfo = _lookup

_path_before = list(sys.path)
_spec = importlib.util.spec_from_file_location('any_name', PLUGIN / 'plugin.py')
plugin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plugin)
PACKAGE = plugin._INSIDE


def part(name):
    return sys.modules[f'{PACKAGE}.{name}']


# What the app's job ledger reads as "maybe done". The rule is the same in every app version, its name is not.
UNSURE = getattr(once_ledger, '_UNSURE_ERROR', None) or once_ledger._UNCERTAIN_RE


class Host:
    def __init__(self, brain):
        self.vault_root, self.tools = str(brain), {}

    def register_tool(self, name, description, handler, schema, min_mode, check_fn):
        self.tools[name] = (handler, schema, min_mode, description)


class ToolCase(unittest.TestCase):
    """Canned Zalo: `self.answers[command] = (ok, data, error)`, or `self.raw[command] = (exit code, stdout, stderr)` for
    a command that acts; `self.ran` lists what was sent."""

    def setUp(self):
        box = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(box.cleanup)
        self.brain = Path(box.name)
        self.host = Host(self.brain)
        plugin.register(self.host)
        self.answers, self.raw, self.ran, self.wrote, self.live = {}, {}, [], [], []

        async def run_cli(conn, command, positionals=None, options=None, timeout=0):
            key = ' '.join(command)
            self.ran.append((key, positionals, options, timeout))
            return self.answers.get(key, (True, {}, ''))

        async def run(argv, home, timeout=0):
            key = ' '.join(argv[0])
            self.ran.append((key, *argv[1:], timeout))
            if key in self.raw:
                return self.raw[key]
            ok, data, error = self.answers.get(key, (True, {}, ''))
            return (0, json.dumps(data), '') if ok else (0, '', f'  ✗ {error}')

        async def ask_live(conn, tool, args):
            return {'messages': self.live, 'cursor': len(self.live), 'hasMore': False}

        self.swap(zalo_cli, run_cli=run_cli, run=run, check=lambda: None, direct_command=lambda: ['node'],
                  build_argv=lambda command, words, flags: [command, words, flags], unsafe_for_cmd=lambda _argv: None,
                  connections=lambda: [{'id': 'nha-1', 'label': 'Xưởng Gốm', 'home': 'x'}])  # fmt: skip
        self.swap(conversations, group_speakers=lambda *_a: [{'uid': u, 'name': n} for u, n in self.wrote])
        self.swap(zalo_personal_channel, _goi=ask_live, ket_noi_theo_id=lambda _id: {'id': 'nha-1'})
        self.swap(image_vision, connected=lambda: False)

    def swap(self, module, **new):
        for name, value in new.items():
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)

    def call(self, tool, **args):
        return asyncio.run(self.host.tools[tool][0](args, self.host))

    def good(self, tool, **args):
        said = self.call(tool, **args)
        self.assertFalse(said.startswith('ERROR:'), said)
        return json.loads(said)

    def bad(self, tool, **args):
        said = self.call(tool, **args)
        self.assertTrue(said.startswith('ERROR:'), said)
        return said

    def group(self, **people):
        rows = [{'id': uid[1:], 'dName': name} for uid, name in people.items()]
        self.answers['group info'] = (True, {'gridInfoMap': {'5005': {'currentMems': rows}}}, '')


class Pack(ToolCase):
    def test_manifest_lists_what_is_registered(self):
        manifest = yaml.safe_load((PLUGIN / 'plugin.yaml').read_text(encoding='utf-8'))
        self.assertEqual(sorted(manifest['tools']), sorted(self.host.tools))

    def test_loading_leaves_the_import_path_alone_and_can_be_repeated(self):
        self.assertEqual(sys.path, _path_before)
        old = part('khung.phien')
        again = plugin._package = plugin._load()
        self.assertIsNot(old, part('khung.phien'))
        host = Host(self.brain)
        again.register_all(host)
        self.assertEqual(len(host.tools), len(self.host.tools))


# Everything the pack may use of the app, checked by hand against the server files of 1.0.0 and 1.1.0. The pack promises to
# run there, so a name missing from this table needs a way round it in the pack.
OLDEST_APP = {
    'conversations': {'group_speakers'},
    'image_gen': {'MAX_REF_BYTES'},
    'image_vision': {'MAX_IMAGES', 'connected', 'describe_images', 'not_connected_reason'},
    'localefmt': {'now', 'tz'},
    'zalo_cli': {'build_argv', 'check', 'connections', 'direct_command', 'interpret', 'is_timeout', 'pick_connection',
                 'run', 'run_cli', 'send_files', 'start_install', 'unsafe_for_cmd'},
    'zalo_personal_channel': {'_goi', 'ket_noi_theo_id'},
}  # fmt: skip


class OldModule:
    """An app module as the oldest app has it: other names do not exist."""

    def __init__(self, module, names):
        self._module, self._names = module, names

    def __getattr__(self, name):
        if name not in self._names:
            raise AttributeError(f'{self._module.__name__}.{name} is not in the oldest app')
        return getattr(self._module, name)


class OldestApp(ToolCase):
    def setUp(self):
        super().setUp()
        for name, module in list(sys.modules.items()):
            if name.startswith(PACKAGE + '.'):
                for core, names in OLDEST_APP.items():
                    if hasattr(module, core):
                        self.swap(module, **{core: OldModule(sys.modules[core], names)})

    def test_the_code_names_nothing_newer(self):
        for file in PLUGIN.rglob('*.py'):
            tree = ast.parse(file.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    known = OLDEST_APP.get(node.value.id)
                    self.assertTrue(known is None or node.attr in known, f'{file.name}: {node.value.id}.{node.attr}')
            taken = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            ours = {name for name in taken if (Path(os.environ['NAOTA_OS_DIR']) / 'server' / f'{name}.py').exists()}
            self.assertLessEqual(ours, set(OLDEST_APP), file.name)

    def test_times_are_written_without_the_newer_helper(self):
        zone = localefmt.tz()
        self.answers['group note-list'] = (True, {'items': [{'id': '3', 'createTime': 1790000000000}]}, '')
        item = self.good('zalo_list_notes', thread_id='5005')['items'][0]
        self.assertEqual(item['created_at'], datetime.fromtimestamp(1790000000, zone).strftime('%d/%m/%Y %H:%M'))
        self.answers['group note-edit'] = (True, {'id': '3', 'editTime': 10**30}, '')
        self.assertEqual(self.good('zalo_edit_note', group_id='5005', note_id='3', title='Lịch')['edited_at'], '')

    def test_a_photo_is_seen_and_kept(self):
        async def fetch(_link):
            return b'\xff\xd8\xff', 'jpg'

        self.swap(part('anh.xem'), fetch=fetch)
        photo = {'type': 'chat.photo', 'senderId': '7001', 'attachment': {'url': 'https://anh.lo-gom.example/a'}}
        self.live = [{'id': 'co-gio', 'timestamp': 1790000000, **photo}, {'id': 'khong-gio', **photo}]
        self.answers['group history'] = (True, {'messages': []}, '')
        images = {i['message_id']: i for i in self.good('zalo_read_images', thread_id='5005')['images']}
        stamp = datetime.fromtimestamp(1790000000, localefmt.tz())
        self.assertIn(f'/{stamp:%Y%m%d-%H%M%S}_co-gio.jpg', images['co-gio']['path'])
        self.assertEqual(images['co-gio']['time'], f'{stamp:%Y-%m-%d %H:%M}')
        self.assertEqual(images['khong-gio']['time'], '')

    def test_every_tool_runs(self):
        async def send_files(*_a, **_k):
            return True, {'success': True}, ''

        self.swap(zalo_cli, send_files=send_files)
        self.group(u7001='Kim Oanh')
        self.answers['friend find'] = (True, {'uid': '7001'}, '')
        self.answers['friend request-status'] = (True, {'is_friend': 1}, '')
        self.live = [{'id': 'm1', 'type': 'text', 'text': 'chào'}]
        for name in ('a.png', 'a.pdf'):
            (self.brain / name).write_bytes(b'x')
        group, person = {'group_id': '5005'}, {'user_id': '7001'}
        calls = [
            ('zalo_send_image', dict(thread_id='5005', paths=['a.png'])),
            ('zalo_send_image', dict(thread_id='5005', paths=['a.pdf'])),
            ('zalo_read_images', dict(thread_id='5005')),
            ('zalo_group_members', dict(thread_id='5005')),
            ('zalo_send_mention', dict(thread_id='5005', text='ơi', mentions=['Kim Oanh'])),
            ('zalo_create_note', dict(group, title='Lịch')),
            ('zalo_list_notes', dict(thread_id='5005')),
            ('zalo_edit_note', dict(group, note_id='3', title='Lịch')),
            ('zalo_create_reminder', dict(thread_id='5005', title='Dỡ lò', time='2098-01-02 08:00')),
            ('zalo_create_poll', dict(group, question='Men gì?', options=['Xanh', 'Nâu'])),
            ('zalo_find_user', dict(query='0912000111')),
            ('zalo_find_phones', dict(phones=['0912000111'])),
            ('zalo_search_friends', dict(name='Oanh')),
            ('zalo_friend_status', person),
            ('zalo_friend_requests', {}),
            ('zalo_sent_friend_requests', {}),
            ('zalo_friend_aliases', {}),
            ('zalo_set_friend_alias', dict(person, alias='Cô Vy')),
            ('zalo_remove_friend_alias', person),
            ('zalo_add_friend', person),
            ('zalo_accept_friend', person),
            ('zalo_reject_friend', person),
            ('zalo_undo_friend_request', person),
        ]
        self.assertEqual({name for name, _args in calls}, set(self.host.tools))
        for name, args in calls:
            self.good(name, **args)


class Tags(unittest.TestCase):
    def seat(self, text, *guests, others=()):
        tags = part('nhom.dat_the')
        return tags.seat(text, [tags.Guest(*guest) for guest in guests], others)

    def test_stretch_of_a_long_name_is_taken_whole(self):
        text, _ = self.seat('@Kim Oanh ra xưởng', ('91', 'Phan Kim Oanh', ['kim']))
        self.assertEqual(text, '@Phan Kim Oanh ra xưởng')

    def test_a_longer_name_of_someone_else_is_left_alone(self):
        text, tags = self.seat('@Tú Anh xem lò', ('91', 'Tú', ['Tú']), others=['tu anh'])
        self.assertEqual(text, '@Tú @Tú Anh xem lò')
        self.assertEqual([(t['pos'], t['len']) for t in tags], [(0, 3)])

    def test_email_is_not_a_tag(self):
        self.assertEqual(self.seat('gửi lo@gom.vn', ('91', 'Gom', ['gom']))[0], '@Gom gửi lo@gom.vn')

    def test_letters_built_from_separate_accents(self):
        import unicodedata

        text, _ = self.seat(unicodedata.normalize('NFD', '@Thuý ơi'), ('91', 'Thuý', ['thuy']))
        self.assertEqual(unicodedata.normalize('NFC', text), '@Thuý ơi')

    def test_two_people_with_one_name_take_one_place_each(self):
        _, tags = self.seat('@Nam, @Nam', ('91', 'Nam', ['Nam']), ('92', 'Nam', ['Nam']))
        self.assertEqual([(t['uid'], t['pos']) for t in tags], [('91', 0), ('92', 6)])


class Mentions(ToolCase):
    def test_missing_people_block_part_of_a_name(self):
        self.group(u7001='Phan Kim Oanh')
        self.answers['group info'][1]['gridInfoMap']['5005']['totalMember'] = 9
        self.bad('zalo_send_mention', thread_id='5005', text='ơi', mentions=['oanh'])
        self.assertNotIn('msg send', [run[0] for run in self.ran])

    def test_all_questions_come_at_once(self):
        self.group(u7001='Kim Oanh', u7002='Tú')
        said = self.bad('zalo_send_mention', thread_id='5005', text='ơi', mentions=['Vân', 'Hạ'])
        self.assertTrue('Vân' in said and 'Hạ' in said and '7001' in said)

    def test_uid_without_a_name_is_a_question(self):
        self.answers['group info'] = (False, None, 'rớt mạng')
        self.bad('zalo_send_mention', thread_id='5005', text='ơi', mentions=['700100'])
        done = self.good('zalo_send_mention', thread_id='5005', text='ơi', mentions={'name': 'Tú', 'uid': '700100'})
        self.assertEqual(done['text'], '@Tú ơi')

    def tag(self, *mentions):
        return dict(tool='zalo_send_mention', thread_id='5005', text='ơi', mentions=list(mentions))

    def nothing_sent(self):
        self.assertNotIn('msg send', [run[0] for run in self.ran])

    def test_a_name_that_is_not_this_uid(self):
        self.group(u7001='Kim Oanh', u7002='Tú')
        said = self.bad(**self.tag({'name': 'Tú', 'uid': '7001'}))
        self.assertTrue('Kim Oanh' in said and 'Tú' in said and '7002' in said, said)
        self.nothing_sent()
        self.good(**self.tag('7001', {'name': 'tu', 'uid': '7002'}))

    def test_someone_who_left_the_group(self):
        self.group(u7001='Kim Oanh')
        self.answers['group info'][1]['gridInfoMap']['5005']['totalMember'] = 1
        self.wrote = [('7009', 'Bá Lộc')]
        for who in ('Bá Lộc', '7009', {'name': 'Bá Lộc', 'uid': '7009'}):
            self.assertIn('Bá Lộc', self.bad(**self.tag(who)))
        self.nothing_sent()
        self.assertEqual(self.good('zalo_group_members', thread_id='5005')['count'], 1)

    def test_a_list_nothing_vouches_for(self):
        self.group(u7001='Kim Oanh')
        self.bad(**self.tag('oanh'))
        self.nothing_sent()
        self.good(**self.tag('kim oanh'))
        info = self.answers['group info'][1]['gridInfoMap']['5005']
        for proof in ({'totalMember': 1}, {'memVerList': ['7001_3']}):
            self.answers['group info'][1]['gridInfoMap']['5005'] = {**info, **proof}
            self.good(**self.tag('oanh'))

    def test_an_unreadable_list(self):
        self.answers['group info'] = (False, None, 'rớt mạng')
        self.wrote = [('7001', 'Kim Oanh')]
        self.bad(**self.tag('oanh'))
        self.nothing_sent()
        self.assertEqual(self.good(**self.tag('Kim Oanh'))['mentions'][0]['uid'], '7001')


class People(ToolCase):
    def test_near_names_are_not_passed_off_as_the_person(self):
        self.answers['friend search'] = (True, [{'userId': '7001', 'displayName': 'Loan Phạm'}], '')
        self.assertIn('hỏi chủ', self.good('zalo_search_friends', name='Lo')['note'])
        self.assertEqual(self.good('zalo_search_friends', name='loan')['note'], '')

    def test_a_username_is_not_a_name(self):
        self.answers['friend find-username'] = (True, {'uid': '7001', 'displayName': 'Bá Lộc'}, '')
        note = self.good('zalo_find_user', query='Vy')['note']
        self.assertTrue('username' in note and 'Bá Lộc' in note)

    def test_later_nickname_pages_warn_about_old_versions(self):
        self.answers['friend alias-list'] = (True, {'items': []}, '')
        self.assertIn('1.13.1', self.good('zalo_friend_aliases', page=2)['note'])
        self.assertEqual(self.good('zalo_friend_aliases')['note'], '')

    def test_note_writers_with_a_version_on_their_id(self):
        self.wrote = [('7001', 'Kim Oanh')]
        self.answers['group note-list'] = (True, {'items': [{'id': '3', 'creatorId': '7001_4'}]}, '')
        item = self.good('zalo_list_notes', thread_id='5005')['items'][0]
        self.assertEqual(item['created_by'], {'uid': '7001', 'name': 'Kim Oanh'})


class Endings(ToolCase):
    def test_silence_is_unknown_except_for_friend_actions(self):
        self.raw['poll create'] = self.raw['friend accept'] = (0, 'null', '')
        said = self.bad('zalo_create_poll', group_id='5005', question='Men gì?', options=['Xanh', 'Nâu'])
        self.assertRegex(said, UNSURE)
        self.good('zalo_accept_friend', user_id='700100')

    def test_a_crash_after_sending_does_not_read_as_nothing_happened(self):
        self.swap(part('nhom.hen_va_hoi'), brief=lambda *_a: 1 / 0)
        said = self.bad('zalo_create_poll', group_id='5005', question='Men gì?', options=['Xanh', 'Nâu'])
        self.assertIn('KHÔNG BIẾT', said)

    def test_slow_reading_is_not_told_as_maybe_done(self):
        self.answers['friend search'] = (False, None, f'quá 60 {zalo_cli.TIMEOUT_MARK}')
        self.assertNotRegex(self.bad('zalo_search_friends', name='Oanh'), UNSURE)

    def test_old_cli_asks_for_an_update(self):
        self.raw['poll create'] = (1, '', "error: unknown option '--expire'")
        self.assertIn('cập nhật NAOTA', self.bad('zalo_create_poll', group_id='5005', question='?', options=['a', 'b']))

    POLL = dict(group_id='5005', question='Men gì?', options=['Xanh', 'Nâu'])
    ACTS = (
        ('zalo_create_poll', 'poll create', POLL),
        ('zalo_add_friend', 'friend add', dict(user_id='700100')),
        ('zalo_set_friend_alias', 'friend alias', dict(user_id='700100', alias='Cô Vy')),
        ('zalo_create_note', 'group note-create', dict(group_id='5005', title='Lịch lò')),
    )

    def test_whatever_breaks_midway_is_unknown_to_the_job_ledger(self):
        broken = [(0, '', f'  ✗ {said}') for said in (
            'read ECONNRESET', 'socket hang up', 'fetch failed', 'Request timed out', 'write EPIPE',
            'Request failed with status code 502', 'Unexpected token < in JSON at position 0', 'undefined',
            "Cannot read properties of undefined (reading 'data')",
        )]  # fmt: skip
        broken += [(1, '', 'Segmentation fault'), (137, '', ''), (0, '', ''), (0, '', 'node: warning'), (None, None, 'x')]
        for tool, command, args in self.ACTS:
            for outcome in broken:
                self.raw[command], self.ran[:] = outcome, []
                said = self.bad(tool, **args)
                self.assertRegex(said, UNSURE, (tool, outcome))
                self.assertEqual(len(self.ran), 1)

    def test_a_real_refusal_is_a_plain_failure(self):
        for tool, command, args in self.ACTS:
            for reason in ('Bạn không có quyền (-166)', 'Not logged in', 'Hai người đã là bạn bè'):
                self.raw[command] = (0, '', f'  ✗ {reason}')
                said = self.bad(tool, **args)
                self.assertIn(reason, said)
                self.assertNotRegex(said, UNSURE)

    def test_a_program_that_never_started_is_a_plain_failure(self):
        async def run(*_a):
            raise FileNotFoundError(2, 'no node')

        self.swap(zalo_cli, run=run)
        self.assertNotRegex(self.bad('zalo_create_poll', **self.POLL), UNSURE)

    def test_files_lost_on_the_live_line(self):
        (self.brain / 'gia.pdf').write_bytes(b'x')
        reason = ''

        async def send_files(*_a, **_k):
            return False, None, reason

        self.swap(zalo_cli, send_files=send_files)
        for reason in ('gọi tool lỗi: TimeoutError: x', 'gọi tool lỗi: ClosedResourceError: ', 'MCP Zalo trả kết quả lạ: {}'):
            said = self.bad('zalo_send_image', thread_id='7001', paths=['gia.pdf'])
            self.assertRegex(said, UNSURE, reason)
        reason = 'không chép được file vào hộp gửi Zalo (đĩa đầy)'
        said = self.bad('zalo_send_image', thread_id='7001', paths=['gia.pdf'])
        self.assertNotRegex(said, UNSURE)


class Inputs(ToolCase):
    def test_words_for_true_and_false(self):
        for word, sent in (('false', []), ('0', []), ('có', ['--pin']), (1, ['--pin'])):
            self.good('zalo_create_note', group_id='5005', title='Lịch lò', pin=word)
            self.assertEqual(self.ran[-1][2], sent, word)
        self.bad('zalo_create_note', group_id='5005', title='Lịch lò', pin='có lẽ')

    def test_ids_never_pass_through_floating_point(self):
        self.bad('zalo_friend_status', user_id=7.1234567890123456e18)
        self.answers['friend request-status'] = (True, {'is_friend': 1}, '')
        self.assertEqual(self.good('zalo_friend_status', user_id=712345678901234567)['user_id'], '712345678901234567')

    def test_lists_written_as_text(self):
        made = self.good('zalo_create_poll', group_id='5005', question='Men gì?', options='["Xanh", "Nâu"]')
        self.assertEqual(made['options'], ['Xanh', 'Nâu'])

    def test_an_empty_answer_is_not_an_empty_board(self):
        self.answers['group note-list'] = (False, None, 'undefined')
        self.bad('zalo_list_notes', thread_id='5005')


class Photos(ToolCase):
    def photo(self, id_, **more):
        return {'id': id_, 'threadType': 'group', 'senderId': '7001', 'senderName': 'Tú', 'type': 'chat.photo',
                'timestamp': 1790000000 + len(self.live), 'attachment': {'url': f'https://anh.lo-gom.example/{id_}'},
                **more}  # fmt: skip

    def fetches(self, *lost):
        async def fetch(link):
            if link.rsplit('/', 1)[-1] in lost:
                raise ValueError('odd')
            return b'\xff\xd8\xff', 'jpg'

        self.swap(part('anh.xem'), fetch=fetch)

    def test_private_chat_never_asks_for_history(self):
        self.live = [self.photo('a1', threadType='dm')]
        self.fetches()
        seen = self.good('zalo_read_images', thread_id='7001')
        self.assertEqual((len(seen['images']), self.ran), (1, []))
        self.assertTrue(seen['history_error'])

    def test_the_same_photo_from_both_places_is_shown_once(self):
        self.live = [self.photo('a1')]
        row = {'msgId': 'other', 'msgType': 'chat.photo', 'fromUid': '7001', 'timestamp': 1790000000000,
               'content': json.dumps({'href': 'https://anh.lo-gom.example/a1', 'title': 'Bình cao'})}  # fmt: skip
        self.answers['group history'] = (True, {'messages': [row]}, '')
        self.fetches()
        images = self.good('zalo_read_images', thread_id='5005')['images']
        self.assertEqual([(i['message_id'], i['caption']) for i in images], [('a1', 'Bình cao')])

    def test_an_odd_failure_keeps_the_other_photos(self):
        self.live = [self.photo('a1'), self.photo('a2')]
        self.fetches('a1')
        seen = self.good('zalo_read_images', thread_id='5005')
        self.assertEqual((seen['images'][0]['message_id'], seen['failed'][0]['message_id']), ('a2', 'a1'))

    def test_copies_from_older_versions_are_recognised(self):
        kept = self.brain / 'attachments' / 'zalo' / '5005' / '20200101-000000_a1.png'
        kept.parent.mkdir(parents=True)
        kept.write_bytes(b'x')
        self.live = [self.photo('a1')]
        self.fetches('a1')
        self.assertTrue(self.good('zalo_read_images', thread_id='5005')['images'][0]['path'].endswith(kept.name))

    def history(self, **fields):
        rows = [{'msgId': 'h1', 'msgType': 'chat.photo', 'fromUid': '7001', 'timestamp': 1790000000,
                 'content': {'href': 'https://anh.lo-gom.example/h1'}}]  # fmt: skip
        self.answers['group history'] = (True, {'messages': rows, **fields}, '')
        self.fetches()

    LIMIT = 'từ lúc Zalo được nối'
    # What each printed answer of the two releases must become: (photo ids, source, complete), or None for an ERROR.
    PRINTED = {
        '1.11.0': {
            'zalo': (['2'], 'zalo', False), 'zalo-khong-anh': ([], 'zalo', False), 'zalo-thieu': (['3'], 'zalo', False),
            'thieu-khong-anh': ([], 'zalo', False), 'ca-hai': (['3'], 'zalo', False),
            'trong': None, '404': None, 'mang': None, 'luu-san': None,
        },
        '1.13.2': {
            'zalo': (['2'], 'zalo', True), 'zalo-khong-anh': ([], 'zalo', True), 'zalo-thieu': (['3'], 'zalo', False),
            'thieu-khong-anh': ([], 'zalo', False), 'ca-hai': (['1', '3'], 'zalo+saved', False),
            'luu-san': (['1'], 'saved', False), 'trong': None, '404': None, 'mang': None,
        },
    }  # fmt: skip

    def test_every_printed_answer_of_both_releases(self):
        printed = json.loads(Path(__file__).with_name('lich-su-nhom.json').read_text(encoding='utf-8'))
        self.fetches()
        for release, cases in self.PRINTED.items():
            self.assertEqual(set(printed[release]), set(cases))
            for case, wanted in cases.items():
                with self.subTest(release=release, case=case):
                    self.answers['group history'] = zalo_cli.interpret(*printed[release][case])
                    self.live = []
                    if wanted is None:
                        said = self.bad('zalo_read_images', thread_id='7')
                        self.assertNotIn('Không có ảnh', said)
                        self.assertTrue(self.LIMIT in said, said)
                        # Only an old release fails with a bare 404, and only there does an update help.
                        outdated = release == '1.11.0' and case in ('404', 'luu-san')
                        self.assertEqual('cập nhật NAOTA' in said, outdated)
                    else:
                        seen = self.good('zalo_read_images', thread_id='7')
                        ids = [image['message_id'] for image in seen['images']]
                        self.assertEqual((ids, seen['source'], seen['complete']), wanted)
                        self.assertEqual(seen['scanned'], len(json.loads(printed[release][case][1])['messages']))
                        self.assertEqual(self.LIMIT in seen.get('missing', ''), not seen['complete'])
                        self.assertEqual('Hãy nói rõ với chủ' in seen['note'], not seen['complete'])
                    # The same answer while the live line holds one more photo.
                    self.live = [self.photo('moi')]
                    seen = self.good('zalo_read_images', thread_id='7')
                    self.assertEqual(seen['source'], f'{wanted[1]}+mcp' if wanted else 'mcp')
                    self.assertEqual(seen['complete'], bool(wanted and wanted[2]))
                    self.assertEqual('history_error' in seen, not self.answers['group history'][0])

    def test_a_silent_old_release_that_gave_all_it_was_asked_for(self):
        self.history()
        seen = self.good('zalo_read_images', thread_id='5005', count=1)
        self.assertTrue(seen['complete'] and 'missing' not in seen)

    def test_a_live_photo_history_also_has_adds_nothing(self):
        self.history(complete=True, source='both')
        self.live = [self.photo('h1')]
        self.assertEqual(self.good('zalo_read_images', thread_id='5005')['source'], 'zalo+saved')

    def test_a_missing_message_states_the_limit(self):
        self.history(complete=False)
        self.assertIn(self.LIMIT, self.bad('zalo_read_images', thread_id='5005', message_id='zz'))

    def test_history_that_fails_states_the_limit(self):
        self.answers['group history'] = (False, None, 'status code 404')
        said = self.bad('zalo_read_images', thread_id='5005')
        self.assertTrue('từ lúc Zalo được nối' in said and '404' in said)

    def test_one_link_posted_twice_stays_two_messages(self):
        self.live = [self.photo('b2', attachment={'url': 'https://anh.lo-gom.example/x'})]
        rows = [{'msgId': id_, 'msgType': 'chat.photo', 'fromUid': '7001', 'timestamp': 1790000000 + n,
                 'content': {'href': 'https://anh.lo-gom.example/x'}} for n, id_ in enumerate(('b1', 'b2'))]  # fmt: skip
        self.answers['group history'] = (True, {'messages': rows}, '')
        self.fetches()
        images = self.good('zalo_read_images', thread_id='5005')['images']
        self.assertEqual(sorted(i['message_id'] for i in images), ['b1', 'b2'])
        self.good('zalo_read_images', thread_id='5005', message_id='b1')

    def test_content_decides_what_the_file_is(self):
        kind, no = part('anh.tai').extension_of, part('anh.tai').NoPhoto
        self.assertEqual(kind(b'\x89PNG\r\n\x1a\n' + bytes(9), 'image/jpeg'), 'png')
        self.assertEqual(kind(b'\xff\x0a' + bytes(range(40)), 'image/jxl; q=1'), 'jxl')
        for data, label in ((b'Access denied by policy', 'image/jpeg'), ('Không có quyền'.encode(), 'image/bmp'),
                            (bytes(30), 'application/zip'), (b'', 'image/png')):  # fmt: skip
            with self.assertRaises(no, msg=label):
                kind(data, label)

    def test_the_download_stops_at_the_limit_and_at_a_private_redirect(self):
        fetching, asked, sent = part('anh.tai'), [], []

        async def drip():
            for n in range(50):
                sent.append(n)
                yield b'\xff\xd8\xff' + bytes(7)

        def world(request):
            asked.append(str(request.url))
            if request.url.path == '/trap':
                return httpx.Response(302, headers={'location': 'https://10.1.1.1/x'})
            if request.url.path == '/loop':
                return httpx.Response(302, headers={'location': '/loop'})
            return httpx.Response(200, content=drip())

        real = httpx.AsyncClient
        self.swap(httpx, AsyncClient=lambda **how: real(transport=httpx.MockTransport(world), **how))
        base = 'https://anh.lo-gom.example'
        self.assertEqual(asyncio.run(fetching.fetch(base + '/a'))[1], 'jpg')
        self.swap(image_gen, MAX_REF_BYTES=100)
        sent.clear()
        for path in ('/a', '/trap', '/loop'):
            with self.assertRaises(fetching.NoPhoto, msg=path):
                asyncio.run(fetching.fetch(base + path))
        self.assertFalse([url for url in asked if '10.1.1.1' in url])
        self.assertLess(len(asked), 9)
        self.assertLess(len(sent), 15)

    def test_links_that_are_not_a_public_host(self):
        fetching = part('anh.tai')
        for link in ('https://127.0.0.1/a', 'https://127.0.0.0x1/a', 'https://a@anh.lo-gom.example/a',
                     'https://anh.lo-gom.example:8443/a', 'https://router.lan/a',
                     'https://anh.lo-gom.example./a', 'nope'):  # fmt: skip
            self.assertFalse(fetching.on_public_web(httpx.URL(link)), link)
        self.assertTrue(fetching.on_public_web(httpx.URL('https://anh.lo-gom.example/a?b=c')))


class Sending(ToolCase):
    def test_many_photos_get_more_time(self):
        for n in range(30):
            (self.brain / f'binh{n}.png').write_bytes(b'x' * 1000)
        self.good('zalo_send_image', thread_id='7001', paths=[f'binh{n}.png' for n in range(30)])
        self.assertGreater(self.ran[0][3], 120)

    def photos(self, *names, **more):
        for name in names:
            (self.brain / name).write_bytes(b'x')
        return dict(thread_id='5005', paths=list(names), **more)

    def test_photos_that_call_someone(self):
        self.group(u7001='Kim Oanh')
        for names in (['a.png'], ['a.png', 'b.JPG']):
            ask = self.photos(*names, caption='Nhờ @kim oanh xem', thread_type=1, mentions=['Kim Oanh'])
            done = self.good('zalo_send_image', **ask)
            self.assertEqual(self.ran[-1][0], 'msg send-image')
            self.assertEqual(self.ran[-1][2], ['-t', '1', '-m', 'Nhờ @Kim Oanh xem', '--mention', '4:7001:9'])
            self.assertEqual(done['caption'], 'Nhờ @Kim Oanh xem')
            self.assertEqual([tag['uid'] for tag in done['mentions']], ['7001'])
            self.assertNotIn('note', done)

    def test_photos_without_words_carry_the_name_itself(self):
        self.good('zalo_send_image', **self.photos('a.png', thread_type=1, mention_all=True))
        self.assertEqual(self.ran[-1][2], ['-t', '1', '-m', '@All ', '--mention', '0:-1:4'])

    def test_nobody_is_guessed_and_no_photo_goes(self):
        self.group(u7001='Kim Oanh', u7002='Ngọc Oanh')
        said = self.bad('zalo_send_image', **self.photos('a.png', thread_type=1, mentions=['Oanh']))
        self.assertTrue('7001' in said and '7002' in said)
        self.assertNotIn('msg send-image', [run[0] for run in self.ran])

    def test_photos_calling_nobody_go_as_before(self):
        done = self.good('zalo_send_image', **self.photos('a.png', caption='Mẫu mới', thread_type=1))
        self.assertEqual(self.ran[-1][2], ['-t', '1', '-m', 'Mẫu mới'])
        self.assertFalse({'mentions', 'note'} & set(done))

    def test_sent_but_nobody_can_be_called(self):
        async def send_files(*_a, **_k):
            return True, {'success': True}, ''

        self.swap(zalo_cli, send_files=send_files)
        done = self.good('zalo_send_image', **self.photos('a.png', caption='@Oanh', mentions=['Oanh']))
        self.assertEqual(self.ran[-1][2], ['-t', '0', '-m', '@Oanh'])
        self.assertIn('trong nhóm', done['note'])
        done = self.good('zalo_send_image', **self.photos('a.pdf', thread_type=1, mentions=['Oanh']))
        self.assertIn('khi gửi ảnh', done['note'])

    def test_a_zalo_kit_too_old_to_call_names(self):
        self.raw['msg send-image'] = (1, '', "error: unknown option '--mention'")
        said = self.bad('zalo_send_image', **self.photos('a.png', thread_type=1, mention_all=True))
        self.assertIn('1.14.0', said)
        self.assertIn('Chưa có gì thay đổi trên Zalo', said)
        self.assertNotRegex(said, UNSURE)
        self.assertEqual([run[0] for run in self.ran].count('msg send-image'), 1)

    def test_a_send_that_broke_off_tells_which_part_arrived(self):
        def halted(words, files):
            return f'Send aborted halfway. {words and f"Caption: {words}. "}Files: {files}. Check. Cause: boom'

        async def send_files(*_a, **_k):
            return False, None, reason

        self.swap(zalo_cli, send_files=send_files)
        for name in ('a.png', 'gia.pdf'):
            for words, files, expected in (
                ('delivered', 'not delivered', 'Đừng gửi lại lời'),
                ('delivered', 'unknown', 'lời gửi kèm đã tới, ảnh hoặc file không rõ'),
                ('unknown', 'not delivered', 'lời gửi kèm không rõ đã tới chưa, ảnh hoặc file chưa tới'),
                ('', 'unknown', 'chừng khi gửi '),
            ):
                reason = halted(words, files)
                self.raw['msg send-image'] = (0, '', f'  ✗ {reason}')
                said = self.bad('zalo_send_image', **self.photos(name, caption='Mẫu mới'))
                self.assertIn(expected, said)
                self.assertRegex(said, UNSURE)
                self.assertNotIn('Chưa gửi', said)
                self.assertEqual('lời gửi kèm' in said, bool(words))

    def test_files_on_a_naota_without_that_road(self):
        (self.brain / 'gia.pdf').write_bytes(b'x')
        held = zalo_cli.send_files
        del zalo_cli.send_files
        try:
            self.assertIn('cập nhật NAOTA', self.bad('zalo_send_image', thread_id='7001', paths=['gia.pdf']))
        finally:
            zalo_cli.send_files = held


if __name__ == '__main__':
    unittest.main()
