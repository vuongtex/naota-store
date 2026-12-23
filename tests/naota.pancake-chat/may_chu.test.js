'use strict';
// Run: node --test may_chu.test.js
// A pretend Pancake on this machine answers the real server process, so nothing leaves the computer.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const readline = require('node:readline');

const START = path.join(__dirname, '../../mcp-nguon/pancake-chat-mcp/bin/pancake-chat-mcp.js');
const TOKEN = 'khoa/rieng+cua=shop';
const CHAT = { conversation_id: 'tc_88' };

/** Starts both sides. `behave(request, count)` returns {status, headers, body, after (ms)} or 'cut' to drop the line. */
async function shop(t, behave = () => ({}), env = {}) {
  const seen = [];
  const pancake = http.createServer((req, res) => {
    const parts = [];
    const at = Date.now();
    req.on('data', (p) => parts.push(p)).on('end', () => {
      const raw = Buffer.concat(parts);
      const url = new URL(req.url, 'http://x');
      const isJson = (req.headers['content-type'] || '').includes('json');
      const got = { at, where: url.pathname.split('/').slice(6).join('/'), query: url.searchParams, raw, json: isJson ? JSON.parse(raw) : null };
      seen.push(got);
      const answer = behave(got, seen.length);
      if (answer === 'cut') { req.socket.destroy(); return; }
      const body = answer.body ?? { success: true, id: `m${seen.length}` };
      setTimeout(() => {
        res.writeHead(answer.status || 200, answer.headers);
        res.end(typeof body === 'string' ? body : JSON.stringify(body));
      }, answer.after || 0);
    });
  });
  await new Promise((ok) => { pancake.listen(0, '127.0.0.1', ok); });
  const child = spawn(process.execPath, [START], {
    env: {
      ...process.env, PANCAKE_PAGE_ID: '5150', PANCAKE_PAGE_ACCESS_TOKEN: TOKEN,
      PANCAKE_API_BASE: `http://127.0.0.1:${pancake.address().port}`, ...env,
    },
    stdio: ['pipe', 'pipe', 'inherit'],
  });
  const waiting = new Map();
  const heard = [];
  readline.createInterface({ input: child.stdout }).on('line', (line) => {
    assert.ok(!line.includes(TOKEN), 'token leaked');
    heard.push(line);
    const m = JSON.parse(line);
    waiting.get(m.id)?.(m);
  });
  t.after(() => { child.kill(); pancake.closeAllConnections?.(); pancake.close(); });
  let id = 0;
  const write = (m) => child.stdin.write(`${JSON.stringify({ jsonrpc: '2.0', ...m })}\n`);
  const ask = (method, params) => new Promise((ok) => {
    id += 1;
    waiting.set(id, ok);
    write({ id, method, params });
  });
  const use = async (tool, args = {}) => {
    const { result } = await ask('tools/call', { name: `pancake_${tool}`, arguments: args });
    return { failed: result.isError === true, text: result.content[0].text };
  };
  return { seen, heard, write, ask, use, pancake };
}

const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'shop-'));
test.after(() => fs.rmSync(folder, { recursive: true, force: true }));
function photo(name, size = 50) {
  const file = path.join(folder, name);
  fs.writeFileSync(file, Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xdb]), Buffer.alloc(size)]));
  return file;
}

test('a line cut while sending: one try, and the owner is told to look first', async (t) => {
  const { use, seen } = await shop(t, () => 'cut');
  for (const [tool, args] of [
    ['send_message', { ...CHAT, message: 'Đơn đã đóng gói ạ' }],
    ['customer_add_note', { page_customer_id: 'k2', message: 'Hẹn thứ Bảy' }],
  ]) {
    const before = seen.length;
    const { failed, text } = await use(tool, args);
    assert.ok(failed);
    assert.match(text, /Chưa rõ/);
    assert.equal(seen.length, before + 1);
  }
});

test('Pancake cannot be reached: surely not sent, so no false alarm', async (t) => {
  const { use, pancake } = await shop(t);
  await new Promise((ok) => { pancake.close(ok); });
  const { failed, text } = await use('send_message', { ...CHAT, message: 'Shop chào bạn' });
  assert.ok(failed);
  assert.match(text, /Không nối được/);
  assert.doesNotMatch(text, /Chưa rõ/);
});

test('a clear refusal is not called unknown, a server fault is', async (t) => {
  let answer;
  const { use } = await shop(t, () => answer);
  answer = { body: { success: false, message_code: 'ngoai_khung_gio' } };
  let r = await use('send_message', { ...CHAT, message: 'Alo' });
  assert.match(r.text, /ngoai_khung_gio/);
  assert.doesNotMatch(r.text, /Chưa rõ/);
  answer = { status: 502, body: '<h1>Bad gateway</h1>' };
  r = await use('send_message', { ...CHAT, message: 'Alo' });
  assert.match(r.text, /502/);
  assert.match(r.text, /Chưa rõ/);
});

test('"too many calls" is tried again and the customer gets the message once', async (t) => {
  const { use, seen } = await shop(t, (_, n) => (n === 1 ? { status: 429, headers: { 'Retry-After': '1' }, body: {} } : {}));
  const { failed } = await use('send_message', { ...CHAT, message: 'Còn hàng ạ' });
  assert.equal(failed, false);
  assert.equal(seen.length, 2);
  assert.ok(seen[1].at - seen[0].at >= 990);
});

test('many questions at once never pass five calls in a second', async (t) => {
  const { use, seen } = await shop(t);
  await Promise.all(Array.from({ length: 13 }, () => use('tags_list')));
  assert.equal(seen.length, 13);
  const times = seen.map((s) => s.at).sort((a, b) => a - b);
  for (let i = 5; i < times.length; i += 1) assert.ok(times[i] - times[i - 5] >= 1000, `gap ${times[i] - times[i - 5]}`);
});

test('photos: the report after a break matches what the customer has', async (t) => {
  let sent = 0;
  let breakAt = 1;
  const { use } = await shop(t, ({ where }) => {
    if (!where.endsWith('messages')) return {};
    sent += 1;
    return sent === breakAt ? { body: { success: false, message: 'bi chan' } } : {};
  });
  const args = { ...CHAT, paths: [photo('a.jpg'), photo('b.jpg'), photo('c.jpg')], message: 'Ba mẫu mới' };
  let r = await use('send_image', args);
  assert.match(r.text, /chữ chưa gửi/);
  assert.match(r.text, /0 trên 3 ảnh/);
  sent = 0;
  breakAt = 4;
  r = await use('send_image', args);
  assert.match(r.text, /chữ đã gửi/);
  assert.match(r.text, /2 trên 3 ảnh/);
});

test('a heavy photo refused by Pancake: the 500 KB limit is explained, the file name stays home', async (t) => {
  const { use, seen } = await shop(t, () => ({ status: 413, body: 'too large' }));
  const { text } = await use('send_image', { ...CHAT, paths: [photo('chi Lan 0900.jpg', 700 * 1024)] });
  assert.match(text, /500 KB/);
  assert.match(text, /Khách chưa nhận được gì/);
  assert.ok(!seen[0].raw.includes('chi Lan'));
  assert.equal(seen.length, 1);
});

test('dates: moments accepted, look-alikes refused', async (t) => {
  const { use, seen } = await shop(t);
  assert.equal((await use('stats_tags', { since: 1790000000, until: '1790003600' })).failed, false);
  assert.equal(seen[0].query.get('since'), '1790000000');
  for (const since of ['20261105', '1790000000000', '2025-02-29', '2026-13-01', 'hôm qua']) {
    assert.equal((await use('stats_tags', { since })).failed, true, since);
  }
  assert.equal(seen.length, 1);
  assert.equal((await use('stats_tags', { since: '2024-02-29', until: '2024-02-29' })).failed, false);
  assert.equal((await use('conversations_list', { until: '2026-11-05' })).failed, false);
  assert.equal(seen[2].query.has('since'), false);
});

test('arguments: harmless slips pass, doubtful ones stop before Pancake', async (t) => {
  const { use, seen } = await shop(t);
  assert.equal((await use('customers_list', { page_size: '20', since: null, until: '' })).failed, false);
  assert.equal(seen[0].query.get('page_size'), '20');
  assert.equal((await use('conversation_tag', { ...CHAT, tag_id: 7, action: 'add' })).failed, false);
  assert.equal(seen[1].json.tag_id, '7');
  const calls = seen.length;
  for (const [tool, args] of [
    ['send_message', { ...CHAT, message: 'x', reply_to_comment_id: '' }],
    ['send_message', { ...CHAT, message: '\u200b \n' }],
    ['send_message', { ...CHAT, message: 'x', gui_ngay: true }],
    ['send_message', { conversation_id: 12345678901234567890, message: 'x' }],
    ['conversation_assign', { ...CHAT, assignee_ids: 'nv1' }],
    ['conversation_assign', { ...CHAT, assignee_ids: [''] }],
    ['customers_list', { page_size: 101 }],
    ['posts_list', { page_number: 0 }],
    ['messages_get', { conversation_id: 'a\ud800' }],
  ]) assert.equal((await use(tool, args)).failed, true, JSON.stringify([tool, args]));
  assert.equal(seen.length, calls);
});

test('long numbers and the token: answer kept digit for digit, token hidden even at the cut', async (t) => {
  let body = '{"success":true,"id":98765432109876543210}';
  const { use } = await shop(t, () => ({ body }));
  assert.ok((await use('tags_list')).text.includes('98765432109876543210'));
  body = JSON.stringify({ success: true, a: encodeURIComponent(TOKEN), b: TOKEN });
  let { text } = await use('tags_list');
  assert.ok(!text.includes(encodeURIComponent(TOKEN)) && !text.includes(TOKEN));
  body = JSON.stringify({ success: true, a: TOKEN.repeat(9000) });
  ({ text } = await use('tags_list'));
  assert.ok(!text.includes(TOKEN.slice(0, 8)));
  assert.match(text, /cắt/);
});

test('a notification can never send, and odd frames do not stop the server', async (t) => {
  const { ask, write, seen } = await shop(t);
  write({ method: 'tools/call', params: { name: 'pancake_send_message', arguments: { ...CHAT, message: 'x' } } });
  write({ id: 900, result: {} });
  assert.deepEqual((await ask('ping')).result, {});
  assert.equal((await ask('tools/call', { name: 'constructor' })).error.code, -32602);
  assert.equal((await ask('toString')).error.code, -32601);
  assert.equal(seen.length, 0);
});

test('line-like characters leave escaped and arrive unchanged', async (t) => {
  const said = 'trên\u2028dưới\u2029hết';
  const { use, heard } = await shop(t, () => ({ body: { success: true, said } }));
  const { text } = await use('tags_list');
  assert.equal(JSON.parse(text).said, said);
  assert.ok(!/[\u2028\u2029]/.test(heard.join('')));
  assert.ok(heard.join('').includes('\\u2028'));
});

test('photos: a line cut at any step names what arrived, what is in doubt and what stayed', async (t) => {
  let cutAt;
  let sent = 0;
  const { use } = await shop(t, ({ where }) => {
    if (!where.endsWith('messages')) return {};
    sent += 1;
    return sent === cutAt ? 'cut' : {};
  });
  const three = { ...CHAT, paths: [photo('d.jpg'), photo('e.jpg'), photo('f.jpg')], message: 'Hàng vừa về' };
  const comment = { ...CHAT, paths: [photo('g.jpg')], message: 'Mẫu bạn hỏi', reply_to_comment_id: 'bl_4' };
  for (const [step, args, arrived, doubtful, stayed] of [
    [1, three, 'không có', 'phần chữ', 'ảnh thứ 1, ảnh thứ 2, ảnh thứ 3'],
    [3, three, 'phần chữ, ảnh thứ 1', 'ảnh thứ 2', 'ảnh thứ 3'],
    [4, three, 'phần chữ, ảnh thứ 1, ảnh thứ 2', 'ảnh thứ 3', 'không có'],
    [1, comment, 'không có', 'phần chữ và ảnh thứ 1', 'không có'],
  ]) {
    sent = 0;
    cutAt = step;
    const { failed, text } = await use('send_image', args);
    assert.ok(failed);
    assert.ok(text.includes(`đã tới khách: ${arrived}. `), text);
    assert.ok(text.includes(`đã tới hay chưa: ${doubtful}. `), text);
    assert.ok(text.includes(`chưa gửi: ${stayed}. `), text);
    assert.doesNotMatch(text, /gửi tiếp|đừng gửi|trên \d+ ảnh/);
    assert.equal(sent, step);
  }
});

test('a pause asked by Pancake holds while other calls finish inside it', async (t) => {
  const { use, seen } = await shop(t, (_, n) => (n === 3 ? { status: 429, headers: { 'Retry-After': '4' }, body: {} } : { after: 400 }));
  await Promise.all(Array.from({ length: 9 }, () => use('tags_list')));
  assert.equal(seen.length, 10);
  const late = seen.slice(5).map((s) => s.at - seen[2].at);
  assert.ok(Math.min(...late) >= 3950, late.join());
});

test('an empty answer is in doubt but is not called a web page', async (t) => {
  const { use } = await shop(t, () => ({ body: '' }));
  const { failed, text } = await use('send_message', { ...CHAT, message: 'Shop đây ạ' });
  assert.ok(failed);
  assert.match(text, /Chưa rõ/);
  assert.doesNotMatch(text, /trang web/);
});

test('an empty optional argument: the error says to leave it out', async (t) => {
  const { use, seen } = await shop(t);
  for (const [tool, args, name] of [
    ['send_message', { ...CHAT, message: 'x', reply_to_comment_id: '' }, 'reply_to_comment_id'],
    ['send_image', { ...CHAT, paths: [photo('h.jpg')], message: ' ' }, 'message'],
  ]) {
    const { failed, text } = await use(tool, args);
    assert.ok(failed);
    assert.ok(text.includes(`bỏ hẳn "${name}"`), text);
  }
  assert.equal(seen.length, 0);
});
