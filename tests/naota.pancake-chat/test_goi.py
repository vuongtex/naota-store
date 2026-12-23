"""Checks the Pancake pack the way NAOTA sees it, then runs the server checks in may_chu.test.js.

NAOTA_OS_DIR=<NAOTA source> python test_goi.py
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = HERE.parents[1]
PACK_ID = 'naota.pancake-chat'
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

naota = os.environ.get('NAOTA_OS_DIR') or sys.exit('Set NAOTA_OS_DIR to the NAOTA source folder')
state = Path(tempfile.mkdtemp(prefix='naota-pancake-'))
os.environ['NAOTA_STATE_DIR'] = str(state)  # before any NAOTA import: config reads it once
sys.path.insert(0, str(Path(naota) / 'server'))
problems = 0


def expect(what, ok, detail=''):
    global problems
    problems += not ok
    print('ok  ' if ok else 'SAI ', what, '' if ok else detail)


try:
    import mcp_catalog, mcp_store, packs

    shutil.copytree(STORE / 'packs' / PACK_ID, packs.PACKS_DIR / PACK_ID)
    packs.invalidate()
    record = next((p for p in packs.installed() if p['id'] == PACK_ID), {})
    expect('NAOTA loads the pack', record.get('ok') is True and not record.get('error'), record)

    card = mcp_catalog.load().get('pancake-chat') or {}
    expect('the card is in the catalog', bool(card))
    icon = packs.asset_path(PACK_ID, 'pancake-chat.png')
    expect('the icon can be served', icon is not None and icon.is_file())

    current = (card.get('command'), card.get('args'))
    listed = [' '.join(old['args']) for old in card.get('lenh_cu') or []]
    for version in ('1.1.0', '1.1.1', '1.1.2'):
        address = f'/mcp/pancake-chat-mcp-{version}.tgz '
        expect(f'customers of {version} are listed', sum(address in line for line in listed) == 1, listed)
    for old in card.get('lenh_cu') or []:
        moved = mcp_store._launch_command(dict(old), card)
        expect(f'old address moves to the new one: {old["args"][1][-9:]}', moved == current, moved)
    edited = {'command': 'npx', 'args': ['-y', 'pancake-chat-mcp@rieng']}
    kept = mcp_store._launch_command(edited, card)
    expect('a command the owner edited is left alone', kept == (edited['command'], edited['args']), kept)

    for tool, level in {
        'pancake_posts_list': 'read',
        'pancake_stats_staff': 'read',
        'pancake_customer_add_note': 'write',
        'pancake_conversation_assign': 'write',
        'pancake_send_image': 'danger',
        'pancake_reply_later': 'danger',
        'pancake_delete_tag': 'danger',
        'pancake_chua_biet': 'write',
    }.items():
        seen = mcp_catalog.classify(card, tool, {})
        expect(f'{tool} is {level}', seen == level, seen)
finally:
    shutil.rmtree(state, ignore_errors=True)

node = shutil.which('node')
expect('node is installed', node is not None)
if node:
    run = subprocess.run([node, '--test', str(HERE / 'may_chu.test.js')], capture_output=True, text=True, encoding='utf-8')
    expect('server checks (may_chu.test.js)', run.returncode == 0, (run.stdout + run.stderr)[-4000:])
sys.exit(1 if problems else 0)
