'use strict';

const http = require('node:http');
const https = require('node:https');
const { randomUUID } = require('node:crypto');
const { Trouble } = require('./trouble');
const { Pace } = require('./pace');
const { hider } = require('./secret');

const REAL_HOST = 'https://pages.fm';
const ANSWER_WITHIN = 30_000;
const LARGEST_ANSWER = 32 * 1024 * 1024;
const TRIES_WHEN_BUSY = 4;

/** Only a plain address on this very machine may stand in for Pancake, or a stray setting could leak the token. */
function chooseHost(wanted) {
  const local = /^http:\/\/(127\.0\.0\.1|localhost)(:(\d{1,5}))?$/.exec(wanted || '');
  return new URL(local && Number(local[3] || 80) <= 65535 ? wanted : REAL_HOST);
}

/** One id as one piece of a path. "." and ".." survive encoding and would point to another route. */
function segment(value, what) {
  const text = String(value).trim();
  // Half an emoji cannot be encoded: the second test catches it before encodeURIComponent throws.
  if (['', '.', '..'].includes(text) || /\p{Cs}/u.test(text)) {
    throw new Trouble(`${what} không hợp lệ. Hãy lấy lại mã này từ công cụ danh sách.`);
  }
  return encodeURIComponent(text);
}

function queryString(values) {
  return Object.entries(values)
    .filter(([, value]) => value !== undefined)
    .map(([key, value]) => `${key}=${encodeURIComponent(value)}`)
    .join('&');
}

function photoForm(photo) {
  const edge = `----naota${randomUUID()}`;
  const head =
    `--${edge}\r\nContent-Disposition: form-data; name="file"; filename="${photo.name}"\r\n` +
    `Content-Type: ${photo.mime}\r\n\r\n`;
  return {
    type: `multipart/form-data; boundary=${edge}`,
    bytes: Buffer.concat([Buffer.from(head), photo.bytes, Buffer.from(`\r\n--${edge}--\r\n`)]),
  };
}

/** One HTTP exchange. Settles exactly once, and never later than `patience` milliseconds. */
function exchange(host, method, path, body, patience) {
  return new Promise((resolve, reject) => {
    const secure = host.protocol === 'https:';
    let connected = false;

    const request = (secure ? https : http).request({
      host: host.hostname,
      port: host.port || undefined,
      method,
      path,
      // A kept-alive socket can be closed by the other side just as we send, which would leave
      // the owner wondering whether the customer got the message.
      agent: false,
      headers: {
        Accept: 'application/json',
        ...(body && { 'Content-Type': body.type }),
        ...(method === 'POST' && { 'Content-Length': body ? body.bytes.length : 0 }),
      },
    });

    const fail = (message) => {
      clearTimeout(clock);
      reject(new Trouble(message, { fate: connected ? 'unknown' : 'untouched' }));
      request.destroy();
    };
    const clock = setTimeout(
      () => fail(`Pancake không trả lời sau ${Math.round(patience / 1000)} giây.`),
      patience,
    );
    const dropped = (error) =>
      fail(connected ? `Mất kết nối với Pancake giữa chừng (${error.code || 'đứt mạng'}).`
        : `Không nối được tới Pancake (${error.code || 'lỗi mạng'}). Hãy kiểm tra mạng của máy.`);

    request.on('socket', (socket) => {
      socket.once(secure ? 'secureConnect' : 'connect', () => { connected = true; });
    });
    request.on('error', dropped);
    request.on('response', (response) => {
      const pieces = [];
      let size = 0;
      response.on('error', dropped);
      response.on('data', (piece) => {
        pieces.push(piece);
        size += piece.length;
        if (size > LARGEST_ANSWER) fail('Pancake trả về quá nhiều dữ liệu một lần.');
      });
      response.on('end', () => {
        clearTimeout(clock);
        resolve({
          status: response.statusCode,
          retryAfter: Number(response.headers['retry-after']),
          text: Buffer.concat(pieces).toString('utf8'),
        });
      });
    });
    request.end(body && body.bytes);
  });
}

function parsed(text) {
  try {
    const value = JSON.parse(text);
    return value !== null && typeof value === 'object' ? value : null;
  } catch {
    return null;
  }
}

/** Pancake puts its reason in any of several fields, sometimes in two of them. */
function reasonIn(data) {
  const said = ['message', 'message_code', 'error_code', 'error', 'errors']
    .map((field) => data?.[field])
    .filter((value) => value !== undefined && value !== null && value !== '')
    .map((value) => (typeof value === 'object' ? JSON.stringify(value) : String(value)));
  return [...new Set(said)].join(', ').slice(0, 400);
}

const ADVICE = {
  401: 'Page Access Token sai hoặc đã bị thay. Hãy lấy lại token trong Pancake rồi sửa kết nối.',
  403: 'Token này chưa được phép làm việc đó.',
  404: 'Không thấy thứ cần tìm. Hãy kiểm tra Page ID và mã vừa dùng.',
  429: 'Trang đang bị gọi quá nhiều. Hãy đợi một phút rồi thử lại.',
};

/** Decides what an answer means. HTTP 200 alone proves nothing here. */
function judge({ status, text }) {
  const data = parsed(text);
  const okStatus = status >= 200 && status < 300;
  if (okStatus && data && data.success !== false) return data;

  const reason = reasonIn(data);
  const said = reason ? ` Lý do Pancake đưa ra: ${reason}.` : '';
  const refused = data?.success === false || !okStatus;
  if (refused && status < 500) {
    const advice = ADVICE[status] ? ` ${ADVICE[status]}` : '';
    const code = okStatus ? '' : ` (mã ${status})`;
    throw new Trouble(`Pancake từ chối${code}.${said || (okStatus ? ' Pancake không nói lý do.' : '')}${advice}`, { status });
  }
  if (refused) {
    throw new Trouble(`Máy chủ Pancake đang gặp sự cố (mã ${status}).${said}`, { fate: 'unknown', status });
  }
  const odd = text.trim() === ''
    ? 'Pancake có trả lời nhưng câu trả lời trống trơn.'
    : 'Pancake trả về một trang web thay vì dữ liệu, có thể họ đang bảo trì.';
  throw new Trouble(odd, { fate: 'unknown', status });
}

/** The one page this connection serves. */
class Pancake {
  constructor({ pageId, token, testBase }) {
    this.pageId = (pageId || '').trim();
    this.token = (token || '').trim();
    this.host = chooseHost(testBase);
    this.pace = new Pace();
    this.hide = hider(this.token);
  }

  /**
   * Resolves to { text, data } once Pancake has really agreed.
   * @param route path after the page id, its ids already passed through segment()
   * @param by    moment (ms) after which nothing may still be running
   */
  async call(method, route, { version = 'v1', query = {}, json, photo, by }) {
    if (!this.pageId || !this.token) {
      const what = this.pageId ? 'Page Access Token' : 'Page ID';
      throw new Trouble(`Kết nối này chưa có ${what}. Hãy mở phần Kết nối trong NAOTA và điền vào.`);
    }
    const page = segment(this.pageId, 'Page ID');
    const path = `/api/public_api/${version}/pages/${page}${route}?` +
      queryString({ ...query, page_access_token: this.token });
    const body = photo ? photoForm(photo)
      : json && { type: 'application/json; charset=utf-8', bytes: Buffer.from(JSON.stringify(json)) };

    for (let attempt = 1; ; attempt += 1) {
      const leave = await this.pace.enter(by);
      let answer;
      try {
        // An upload may be slow on a shop's line, so it gets all the time that is left.
        const left = Math.max(1, by - Date.now());
        answer = await exchange(this.host, method, path, body, photo ? left : Math.min(left, ANSWER_WITHIN));
      } finally {
        leave();
      }
      // 429 is a promise that nothing was done, so asking again cannot double anything.
      if (answer.status !== 429 || attempt === TRIES_WHEN_BUSY) return { text: answer.text, data: judge(answer) };
      const asked = answer.retryAfter > 0 ? answer.retryAfter * 1000 : 1500 * attempt;
      this.pace.pause(Math.min(asked, 10_000));
    }
  }
}

module.exports = { Pancake, segment };
