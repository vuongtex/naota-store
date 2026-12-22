#!/usr/bin/env node
/*
 * nhanh-mcp (NAOTA edition)
 * =========================
 * Read-only MCP server for a shop on Nhanh.vn, written for NAOTA by Hoang Ngoc Vuong.
 *
 *   - No npm dependencies; Node 18+ (global fetch and AbortSignal.timeout).
 *   - Transport: newline-delimited JSON-RPC 2.0 on stdin/stdout.
 *   - Remote host: https://pos.open.nhanh.vn (Open API v3.0) and nothing else.
 *     Every call is a POST with `appId` and `businessId` in the query string and the access
 *     token in the `Authorization` header. The token is never logged and is masked in errors.
 *   - Configuration: NHANH_ACCESS_TOKEN, NHANH_APP_ID, NHANH_BUSINESS_ID.
 *   - Nothing here creates, edits or deletes data on Nhanh.vn.
 *
 * API facts used (Nhanh.vn Open API v3.0, https://developers.nhanh.group, also published as
 * https://apidocs.nhanh.vn):
 *   - Envelope: { code: 1 | 0, messages, errorCode, data, paginator }.
 *   - Lists page with body.paginator = { size, next }, where `next` is copied back verbatim from
 *     the previous answer's paginator.next. No `next` (or null) means the last page. Page size is
 *     capped at 100.
 *   - order/list takes filters.createdAtFrom / createdAtTo (unix seconds) and filters.statuses,
 *     and serves at most 31 days per query, so long periods are split here. Without createdAtFrom
 *     it answers with the latest 31 days. Rows come newest first (id descending).
 *   - product/list: filters.name and filters.categoryIds (array); every row carries
 *     inventory { remain, available, ..., depots: [...] }.
 *   - customer/list filters by ids, mobile, dates and type, not by name or email. A row carries
 *     totalAmount (money spent); there is no order count.
 *   - Rate limit: 150 calls per 30 seconds per app + business + URL. Exceeding it gives errorCode
 *     ERR_429 (or ERR_EXCEEDED_RATE_LIMIT) with data { lockedSeconds, unlockedAt }.
 */

"use strict";

const pkg = require("./package.json");

const NAME = "nhanh-mcp";
const VERSION = pkg.version;
const FALLBACK_PROTOCOL = "2025-06-18";

const LIVE_ORIGIN = "https://pos.open.nhanh.vn";
const API_PATH = "/v3.0";
const CALL_TIMEOUT_MS = 30000;
const MAX_WINDOW_DAYS = 31;
const PAGE_SIZE = 100;
// At most 120 calls per 30 seconds to one URL, under the documented 150.
const CALL_SPACING_MS = 250;
// NAOTA gives up on a tool call after 120 seconds. Paging stops early enough that the last call
// can still run into its own timeout and the answer (marked as partial) gets back in time.
const WALK_TIME_MS = 75000;
const REPORT_PAGES = 200;
const CUSTOMER_SEARCH_PAGES = 40;
const OUTPUT_CAP = 60000;

const SECONDS_PER_DAY = 86400;
const VIETNAM_UTC_SHIFT = 7 * 3600;

const creds = Object.freeze({
  token: String(process.env.NHANH_ACCESS_TOKEN || "").trim(),
  appId: String(process.env.NHANH_APP_ID || "").trim(),
  businessId: String(process.env.NHANH_BUSINESS_ID || "").trim(),
});

// Test hook: NHANH_API_BASE may point the server at a fake API, but only plain http on a
// loopback address is honoured. Any other value is ignored, so the token cannot be sent away.
function fakeOrigin() {
  const wanted = String(process.env.NHANH_API_BASE || "").trim().replace(/\/+$/, "");
  const isLoopback = /^http:\/\/(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?$/.test(wanted);
  return isLoopback ? wanted : "";
}

const origin = () => fakeOrigin() || LIVE_ORIGIN;

// Test hook: pacing may be shortened, but only against a fake API on loopback.
function pacing(envName, normal) {
  const wanted = process.env[envName];
  return fakeOrigin() && /^[0-9]{1,6}$/.test(wanted || "") ? Number(wanted) : normal;
}

function hideToken(text) {
  let out = text == null ? "" : String(text);
  if (creds.token) out = out.split(creds.token).join("***");
  return out;
}

function failure(message) {
  return new Error(hideToken(message));
}

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

// ---------------------------------------------------------------------------------- dates
// Shop owners type "dd/mm/yyyy"; "yyyy-mm-dd" is accepted too. A day means a Vietnam calendar
// day, so it starts at 00:00:00 and ends at 23:59:59 in UTC+7.

function dayStart(text, label) {
  const raw = String(text == null ? "" : text).trim();
  let d, m, y;
  let hit = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (hit) {
    [d, m, y] = [Number(hit[1]), Number(hit[2]), Number(hit[3])];
  } else if ((hit = raw.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/))) {
    [y, m, d] = [Number(hit[1]), Number(hit[2]), Number(hit[3])];
  } else {
    throw failure(`${label} "${raw}" chưa đúng dạng ngày. Hãy ghi kiểu 25/12/2026`);
  }
  const utcMidnight = Date.UTC(y, m - 1, d);
  const check = new Date(utcMidnight);
  if (check.getUTCDate() !== d || check.getUTCMonth() !== m - 1) {
    throw failure(`${label} "${raw}" không có trên lịch`);
  }
  return utcMidnight / 1000 - VIETNAM_UTC_SHIFT;
}

const dayEnd = (text, label) => dayStart(text, label) + SECONDS_PER_DAY - 1;

function todayStartVn() {
  const nowVn = Math.floor(Date.now() / 1000) + VIETNAM_UTC_SHIFT;
  return nowVn - (nowVn % SECONDS_PER_DAY) - VIETNAM_UTC_SHIFT;
}

function vnDayLabel(unixSeconds) {
  const t = new Date((Number(unixSeconds) + VIETNAM_UTC_SHIFT) * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(t.getUTCDate())}/${pad(t.getUTCMonth() + 1)}/${t.getUTCFullYear()}`;
}

function vnMomentLabel(unixSeconds) {
  const clock = new Date((Number(unixSeconds) + VIETNAM_UTC_SHIFT) * 1000).toISOString().slice(11, 19);
  return `${clock} ngày ${vnDayLabel(unixSeconds)}`;
}

// Split [from, to] into windows of at most 31 calendar days, both ends included, newest first.
// A full window spans 31 * 86400 - 1 seconds, so it never reaches a 32nd day.
function slices(from, to) {
  const out = [];
  let cursor = from;
  while (cursor <= to) {
    const last = Math.min(to, cursor + MAX_WINDOW_DAYS * SECONDS_PER_DAY - 1);
    out.push([cursor, last]);
    cursor = last + 1;
  }
  return out.reverse();
}

// --------------------------------------------------------------------------------- the API

function assertConfigured() {
  const missing = [];
  if (!creds.token) missing.push("NHANH_ACCESS_TOKEN");
  if (!creds.appId) missing.push("NHANH_APP_ID");
  if (!creds.businessId) missing.push("NHANH_BUSINESS_ID");
  if (missing.length) {
    throw failure(`thiếu ${missing.join(", ")}. Hãy mở kết nối Nhanh.vn và điền lại cho đủ`);
  }
}

function joinMessages(value) {
  if (Array.isArray(value)) return value.map(String).join("; ");
  if (value && typeof value === "object") return Object.values(value).map(String).join("; ");
  return value ? String(value) : "";
}

// Rate limiting shows up as HTTP 429, or as errorCode "ERR_429", "429" or "ERR_EXCEEDED_RATE_LIMIT".
function isRateLimited(reply, httpStatus) {
  const codes = [httpStatus, reply && reply.errorCode, reply && reply.code].map((c) => String(c === undefined ? "" : c));
  return codes.some((c) => /^(ERR_)?429$|RATE_LIMIT/i.test(c.trim()));
}

function explainRefusal(reply, httpStatus) {
  if (isRateLimited(reply, httpStatus)) {
    const info = (reply && reply.data) || {};
    const at = Number(info.unlockedAt);
    const seconds = Number(info.lockedSeconds);
    let until = "";
    if (at > 0) until = ` (mở lại lúc ${vnMomentLabel(at)})`;
    else if (seconds > 0) until = ` (mở lại sau ${seconds} giây)`;
    return `Nhanh.vn tạm khoá vì gọi quá nhiều lần${until}. Hãy chờ tới lúc đó rồi thử lại, gọi tiếp ngay sẽ bị khoá lâu hơn`;
  }
  const code = reply && reply.errorCode !== undefined ? String(reply.errorCode) : "";
  const said = joinMessages(reply && (reply.messages || reply.message));
  const parts = [code && `mã ${code}`, said].filter(Boolean);
  return `Nhanh.vn không nhận yêu cầu: ${parts.length ? parts.join(", ") : `HTTP ${httpStatus}`}`;
}

// Space out calls to the same URL across the whole process, because tool calls run side by side
// and the rate limit is counted per URL.
const nextSlot = new Map();
async function takeTurn(route) {
  const now = Date.now();
  const at = Math.max(now, nextSlot.get(route) || 0);
  nextSlot.set(route, at + pacing("NHANH_TEST_SPACING_MS", CALL_SPACING_MS));
  if (at > now) await pause(at - now);
}

async function nhanh(route, body) {
  assertConfigured();
  const target = new URL(origin() + API_PATH + route);
  target.searchParams.set("appId", creds.appId);
  target.searchParams.set("businessId", creds.businessId);
  await takeTurn(route);

  let res;
  try {
    res = await fetch(target, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json", Authorization: creds.token },
      body: JSON.stringify(body || {}),
      redirect: "error",
      signal: AbortSignal.timeout(CALL_TIMEOUT_MS),
    });
  } catch (err) {
    throw failure(`không gọi được Nhanh.vn: ${err && err.message ? err.message : err}`);
  }
  let text;
  try {
    text = await res.text();
  } catch (err) {
    throw failure(`không đọc hết được trả lời của Nhanh.vn: ${err && err.message ? err.message : err}`);
  }
  let reply = null;
  try {
    reply = text ? JSON.parse(text) : null;
  } catch (_) {
    reply = null;
  }
  if (res.status === 429) throw failure(explainRefusal(reply, 429));
  if (!reply || typeof reply !== "object") {
    throw failure(`Nhanh.vn trả về dữ liệu lạ (HTTP ${res.status})`);
  }
  if (!res.ok || Number(reply.code) !== 1) throw failure(explainRefusal(reply, res.status));
  return reply;
}

// `data` is normally an array; some endpoints key the rows by id instead.
function rowsOf(data) {
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== "object") return [];
  const values = Object.values(data);
  if (!values.length) return [];
  return values.every((v) => v && typeof v === "object") ? values : [data];
}

// One tool call's reading allowance, shared by every window of a split period: how many pages and
// until when. `complete` turns false as soon as anything was left unread.
const newWalk = (pages) => ({
  left: pages,
  pages: 0,
  stopAt: Date.now() + pacing("NHANH_TEST_WALK_MS", WALK_TIME_MS),
  complete: true,
});

function isLastPage(next) {
  if (next === undefined || next === null || next === "") return true;
  return typeof next === "object" && Object.keys(next).length === 0;
}

// Read the cursor pages of one list query until the last page or until the allowance runs out.
async function collect(route, base, pageSize, walk) {
  const rows = [];
  let cursor;
  for (;;) {
    if (walk.left <= 0 || (walk.pages > 0 && Date.now() >= walk.stopAt)) {
      walk.complete = false;
      return rows;
    }
    const paginator = cursor === undefined ? { size: pageSize } : { size: pageSize, next: cursor };
    const reply = await nhanh(route, { ...base, paginator });
    walk.left -= 1;
    walk.pages += 1;
    for (const row of rowsOf(reply.data)) rows.push(row);
    const next = reply.paginator && reply.paginator.next;
    if (isLastPage(next)) return rows;
    if (cursor !== undefined && JSON.stringify(next) === JSON.stringify(cursor)) {
      // The cursor does not move: asking again would repeat the same page forever.
      walk.complete = false;
      return rows;
    }
    cursor = next;
  }
}

// Orders created in the period, newest window first, so a cut-short read misses the oldest ones.
// `from` === null means no period at all: Nhanh.vn then answers with its latest 31 days.
async function fetchOrders({ from, to, statuses, pages, pageSize }) {
  const walk = newWalk(pages);
  const windows = from === null ? [{}] : slices(from, to).map(([a, b]) => ({ createdAtFrom: a, createdAtTo: b }));
  const orders = [];
  for (const window of windows) {
    const filters = statuses && statuses.length ? { ...window, statuses } : window;
    for (const order of await collect("/order/list", { filters }, pageSize, walk)) orders.push(order);
    if (!walk.complete) break;
  }
  return { orders, walk };
}

// ------------------------------------------------------------------------------ order maths

// Order status codes of Open API v3.0. These strings are the keys of statusBreakdown; saved
// workflows match on them, so they stay exactly as they are, without Vietnamese accents.
const STATUS_NAMES = new Map([
  [54, "Don moi"],
  [55, "Dang xac nhan"],
  [56, "Da xac nhan"],
  [57, "Cho khach xac nhan"],
  [40, "Da dong goi"],
  [42, "Dang dong goi"],
  [43, "Cho thu gom"],
  [73, "Doi kho xuat hang"],
  [59, "Dang chuyen"],
  [60, "Thanh cong"],
  [61, "That bai"],
  [63, "Khach huy"],
  [64, "He thong huy"],
  [58, "Hang van chuyen huy"],
  [68, "Het hang"],
  [71, "Dang chuyen hoan"],
  [72, "Da chuyen hoan"],
  [74, "Xac nhan hoan"],
]);
const DONE_STATUS = 60;

const num = (v) => {
  const n = Number.parseFloat(v);
  return Number.isFinite(n) ? n : 0;
};
const qty = (v) => {
  const n = Number.parseInt(v, 10);
  return Number.isFinite(n) ? n : 1;
};
const money = (n) => `${Math.round(n).toLocaleString("vi-VN")} VND`;

function lineItems(order) {
  const items = order && order.products;
  if (Array.isArray(items)) return items;
  return items && typeof items === "object" ? Object.values(items) : [];
}

function orderStatus(order) {
  const info = (order && order.info) || {};
  return Number(info.status !== undefined ? info.status : order && order.status) || 0;
}

function orderCreatedAt(order) {
  const info = (order && order.info) || {};
  return Number(info.createdAt !== undefined ? info.createdAt : order && order.createdAt) || 0;
}

// Goods value of an order: the sum of price x quantity over its lines before discounts,
// shipping and VAT (the API's `price` is the selling price without VAT).
function goodsValue(order) {
  return lineItems(order).reduce((sum, line) => sum + num(line && line.price) * qty(line && line.quantity), 0);
}

const REVENUE_MEANING =
  "Số tiền này là giá bán nhân số lượng của hàng trong đơn, chưa trừ chiết khấu, chưa tính phí vận chuyển và thuế VAT, " +
  "nên không phải số tiền thực thu. totalRevenue và dailyBreakdown cộng mọi đơn, kể cả đơn huỷ và đơn hoàn; " +
  "successRevenue chỉ cộng đơn thành công.";

// Total stock over all warehouses as one number, or null when the row does not say.
function totalStock(product) {
  const stock = product.inventory || product.remain;
  const asNumber = (v) => (v === undefined || v === null || v === "" || !Number.isFinite(Number(v)) ? null : Number(v));
  if (stock && typeof stock === "object") {
    if (asNumber(stock.remain) !== null) return asNumber(stock.remain);
    const depots = Array.isArray(stock.depots) ? stock.depots : Object.values(stock.depots || {});
    const parts = depots.map((d) => asNumber(d && d.remain)).filter((n) => n !== null);
    return parts.length ? parts.reduce((x, y) => x + y, 0) : null;
  }
  return asNumber(stock) !== null ? asNumber(stock) : asNumber(product.inventory);
}

// Lower case, no Vietnamese accents, đ as d, single spaces: "Nguyễn  Đức" -> "nguyen duc".
function fold(text) {
  return String(text === undefined || text === null ? "" : text)
    .normalize("NFD")
    .replace(/\p{M}+/gu, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

const digitsOf = (text) => String(text === undefined || text === null ? "" : text).replace(/\D+/g, "");

// The first truthy field among `keys`, else `fallback`.
function firstOf(row, keys, fallback) {
  for (const key of keys) if (row && row[key]) return row[key];
  return fallback;
}

function lineName(line) {
  return (line && (line.productName || line.name)) || `ID:${line && (line.productId || line.id)}`;
}

// ------------------------------------------------------------------------------ arguments

function optionalDayStart(a, key) {
  return a[key] === undefined || a[key] === null || a[key] === "" ? null : dayStart(a[key], key);
}

function optionalDayEnd(a, key) {
  return a[key] === undefined || a[key] === null || a[key] === "" ? null : dayEnd(a[key], key);
}

function pageCount(value, fallback) {
  const n = Number.parseInt(value, 10);
  return Number.isFinite(n) && n > 0 ? Math.min(n, 100) : fallback;
}

function requirePeriod(a) {
  const from = dayStart(a.fromDate, "fromDate");
  const to = dayEnd(a.toDate, "toDate");
  if (from > to) throw failure("fromDate đang sau toDate, hãy đổi lại");
  return { from, to };
}

// Lead sentence plus the first rows as JSON. Fewer rows are shown when they are bulky, so the
// JSON is never cut in the middle.
function listWithTail(lead, list, most, unit) {
  let shown = Math.min(most, list.length);
  let json = JSON.stringify(list.slice(0, shown), null, 2);
  while (shown > 1 && json.length > OUTPUT_CAP - 2000) {
    shown -= 1;
    json = JSON.stringify(list.slice(0, shown), null, 2);
  }
  const head = `${lead}\n\n${json}`;
  return list.length > shown ? `${head}\n\n(còn ${list.length - shown} ${unit} nữa chưa hiện)` : head;
}

// Why an order total is not the whole period, or "" when everything was read.
function partialOrders(walk, orders) {
  if (walk.complete) return "";
  const times = orders.map(orderCreatedAt).filter((t) => t > 0);
  const oldest = times.length ? times.reduce((x, y) => Math.min(x, y)) : 0;
  const gap = oldest ? ` Các đơn tạo từ ngày ${vnDayLabel(oldest)} trở về trước có thể còn thiếu.` : "";
  return `CHƯA ĐỦ DỮ LIỆU: mới đọc được ${orders.length} đơn mới nhất rồi dừng, trong khoảng này vẫn còn đơn chưa đọc.${gap}` +
    " Đừng coi đây là kết quả của cả khoảng ngày. Hãy chọn khoảng ngắn hơn để có đủ.";
}

const partialRows = (walk, count, unit) =>
  walk.complete ? "" : `CHƯA ĐỦ DỮ LIỆU: mới đọc ${count} ${unit} đầu tiên, vẫn còn ${unit} chưa đọc. `;

// ------------------------------------------------------------------------------ the tools

const READ_ONLY = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true };

function schema(properties, required) {
  return { type: "object", properties, required, additionalProperties: false };
}

const dateField = (what) => ({ type: "string", description: `${what}, dạng dd/mm/yyyy` });
const numberField = (description) => ({ type: "number", description });

const TOOLS = [
  {
    name: "check_token",
    description: "Kiểm tra Access Token của Nhanh.vn còn dùng được hay đã hết hạn.",
    inputSchema: schema({}, []),
    async run() {
      let refusal;
      try {
        const reply = await nhanh("/app/checkaccesstoken", {});
        return JSON.stringify(reply.data === undefined ? {} : reply.data, null, 2);
      } catch (err) {
        refusal = err;
      }
      // The docs also ask for the app's secret key here, which this server never wants to hold.
      // So a refusal does not prove the token is dead: a token that reads something is alive.
      if (/gọi quá nhiều lần/.test(refusal.message)) throw refusal; // asking more extends the lock
      for (const route of ["/product/list", "/order/list", "/customer/list"]) {
        try {
          await nhanh(route, { paginator: { size: 1 } });
          return JSON.stringify({ tokenWorks: true, checkedWith: route, note: "Token dùng được. Nhanh.vn không cho xem hạn token bằng cách này." }, null, 2);
        } catch (err) {
          if (/gọi quá nhiều lần/.test(err.message)) throw err;
        }
      }
      throw refusal;
    },
  },
  {
    name: "get_orders",
    description:
      "Danh sách đơn hàng tạo trong khoảng ngày chọn, lọc được theo trạng thái. Ngày ghi dd/mm/yyyy. " +
      "Không chọn ngày thì Nhanh.vn trả 31 ngày gần nhất.",
    inputSchema: schema(
      {
        fromDate: dateField("Từ ngày"),
        toDate: dateField("Đến ngày"),
        statuses: {
          type: "array",
          items: { type: "number" },
          description:
            "Mã trạng thái cần lọc, ví dụ [60]. 54 đơn mới, 42 đang đóng gói, 59 đang chuyển, " +
            "60 thành công, 61 thất bại, 63 khách huỷ",
        },
        maxPages: numberField("Đọc tối đa bao nhiêu trang, mỗi trang 50 đơn (mặc định 5)"),
      },
      [],
    ),
    async run(a) {
      let from = optionalDayStart(a, "fromDate");
      let to = optionalDayEnd(a, "toDate");
      if (from !== null && to === null) to = todayStartVn() + SECONDS_PER_DAY - 1;
      if (from !== null && from > to) throw failure("fromDate đang sau toDate, hãy đổi lại");
      const statuses = Array.isArray(a.statuses) ? a.statuses.map(Number).filter(Number.isFinite) : [];
      let scope = "";
      if (from === null && to === null) {
        scope = " Không chọn ngày nên đây là đơn trong 31 ngày gần nhất.";
      } else if (from === null) {
        from = to + 1 - MAX_WINDOW_DAYS * SECONDS_PER_DAY;
        scope = ` Không có ngày bắt đầu nên chỉ lấy 31 ngày, từ ${vnDayLabel(from)} đến ${vnDayLabel(to)}.`;
      }
      const { orders, walk } = await fetchOrders({ from, to, statuses, pages: pageCount(a.maxPages, 5), pageSize: 50 });
      const warning = walk.complete ? "" : `${partialOrders(walk, orders)} Hoặc tăng maxPages để đọc thêm.\n`;
      return listWithTail(`${warning}Có ${orders.length} đơn hàng.${scope}`, orders, 20, "đơn");
    },
  },
  {
    name: "get_revenue_report",
    description:
      "Báo cáo doanh thu trong khoảng ngày chọn: tổng tiền hàng, tiền của đơn thành công, số đơn theo " +
      "trạng thái và theo từng ngày. Ngày ghi dd/mm/yyyy.",
    inputSchema: schema({ fromDate: dateField("Từ ngày"), toDate: dateField("Đến ngày") }, ["fromDate", "toDate"]),
    async run(a) {
      const { from, to } = requirePeriod(a);
      const { orders, walk } = await fetchOrders({ from, to, pages: REPORT_PAGES, pageSize: PAGE_SIZE });
      const byStatus = {};
      const byDay = new Map();
      let all = 0;
      let done = 0;
      let doneCount = 0;
      for (const order of orders) {
        const status = orderStatus(order);
        const label = STATUS_NAMES.get(status) || `Status ${status}`;
        byStatus[label] = (byStatus[label] || 0) + 1;
        const value = goodsValue(order);
        all += value;
        if (status === DONE_STATUS) {
          done += value;
          doneCount += 1;
        }
        const at = orderCreatedAt(order);
        const key = at ? at + VIETNAM_UTC_SHIFT - ((at + VIETNAM_UTC_SHIFT) % SECONDS_PER_DAY) : -1;
        byDay.set(key, (byDay.get(key) || 0) + value);
      }
      const report = {
        ...(walk.complete ? {} : { note: partialOrders(walk, orders) }),
        complete: walk.complete,
        period: `${a.fromDate} - ${a.toDate}`,
        totalOrders: orders.length,
        totalRevenue: money(all),
        successOrders: doneCount,
        successRevenue: money(done),
        revenueMeaning: REVENUE_MEANING,
        statusBreakdown: byStatus,
        dailyBreakdown: [...byDay.keys()]
          .sort((x, y) => x - y)
          .map((k) => ({ date: k < 0 ? "không rõ ngày" : vnDayLabel(k - VIETNAM_UTC_SHIFT), revenue: money(byDay.get(k)) })),
      };
      return JSON.stringify(report, null, 2);
    },
  },
  {
    name: "get_top_products",
    description: "Những sản phẩm bán được nhiều nhất (theo số lượng) trong khoảng ngày chọn. Ngày ghi dd/mm/yyyy.",
    inputSchema: schema(
      {
        fromDate: dateField("Từ ngày"),
        toDate: dateField("Đến ngày"),
        top: numberField("Lấy bao nhiêu sản phẩm đứng đầu (mặc định 10)"),
      },
      ["fromDate", "toDate"],
    ),
    async run(a) {
      const { from, to } = requirePeriod(a);
      const limit = pageCount(a.top, 10);
      const { orders, walk } = await fetchOrders({ from, to, pages: REPORT_PAGES, pageSize: PAGE_SIZE });
      const tally = new Map();
      for (const order of orders) {
        for (const line of lineItems(order)) {
          const label = lineName(line);
          const row = tally.get(label) || { name: label, quantity: 0, value: 0 };
          row.quantity += qty(line && line.quantity);
          row.value += num(line && line.price) * qty(line && line.quantity);
          tally.set(label, row);
        }
      }
      const ranked = [...tally.values()]
        .sort((x, y) => y.quantity - x.quantity)
        .slice(0, limit)
        .map((row, i) => ({ rank: i + 1, name: row.name, quantity: row.quantity, revenue: money(row.value) }));
      const warning = walk.complete ? "" : `${partialOrders(walk, orders)}\n`;
      return `${warning}${limit} sản phẩm bán chạy nhất từ ${a.fromDate} đến ${a.toDate}. ` +
        "Tính trên mọi đơn, kể cả đơn huỷ và đơn hoàn; revenue là giá bán nhân số lượng, chưa trừ chiết khấu.\n\n" +
        JSON.stringify(ranked, null, 2);
    },
  },
  {
    name: "get_inventory",
    description: "Xem sản phẩm và số tồn kho hiện tại, có cả số tồn từng kho, tìm được theo tên hoặc theo danh mục.",
    inputSchema: schema(
      {
        keyword: { type: "string", description: "Tên sản phẩm cần tìm" },
        categoryId: numberField("Mã danh mục sản phẩm"),
        maxPages: numberField("Đọc tối đa bao nhiêu trang, mỗi trang 50 sản phẩm (mặc định 3)"),
      },
      [],
    ),
    async run(a) {
      const filters = {};
      if (a.keyword) filters.name = String(a.keyword);
      if (a.categoryId !== undefined && a.categoryId !== null && a.categoryId !== "") filters.categoryIds = [Number(a.categoryId)];
      const walk = newWalk(pageCount(a.maxPages, 3));
      const products = await collect("/product/list", { filters }, 50, walk);
      const rows = products.map((p) => {
        const price = p.price !== undefined ? p.price : p.prices && p.prices.retail;
        return {
          id: firstOf(p, ["idNhanh", "id"], undefined),
          name: p.name,
          code: firstOf(p, ["code"], ""),
          totalStock: totalStock(p),
          inventory: firstOf(p, ["inventory", "remain"], 0), // as sent, with per-warehouse `depots`
          price: price ? money(num(price)) : "N/A",
        };
      });
      return listWithTail(`${partialRows(walk, rows.length, "sản phẩm")}Có ${rows.length} sản phẩm.`, rows, 30, "sản phẩm");
    },
  },
  {
    name: "get_customers",
    description:
      "Tìm khách hàng trên Nhanh.vn theo tên, số điện thoại hoặc email. Gõ tên có dấu hay không dấu đều được. " +
      "Tìm bằng số điện thoại đầy đủ là nhanh và chắc nhất.",
    inputSchema: schema(
      {
        keyword: { type: "string", description: "Tên, số điện thoại hoặc email của khách" },
        maxPages: numberField("Đọc tối đa bao nhiêu trang, mỗi trang 100 khách (mặc định 40 khi tìm theo tên hoặc email, 3 khi không tìm gì)"),
      },
      [],
    ),
    async run(a) {
      const word = String(a.keyword === undefined || a.keyword === null ? "" : a.keyword).trim();
      const isNumber = /^[\d\s.+()-]+$/.test(word) && /\d/.test(word);
      // "+84 901 234 567" and "901234567" are both 0901234567, the form Nhanh.vn keeps.
      const digits = isNumber ? digitsOf(word).replace(/^(84)?(?=[1-9]\d{8}$)/, "0") : "";
      const byPhone = /^0\d{9,10}$/.test(digits);
      const filters = byPhone ? { mobile: digits } : {};
      const walk = newWalk(pageCount(a.maxPages, word && !byPhone ? CUSTOMER_SEARCH_PAGES : 3));
      const found = await collect("/customer/list", { filters }, PAGE_SIZE, walk);
      const rows = found.map((c) => {
        const spent = c.totalAmount !== undefined && c.totalAmount !== null ? c.totalAmount : c.totalMoney;
        return {
          id: firstOf(c, ["id", "idNhanh"], undefined),
          name: firstOf(c, ["name", "customerName"], undefined),
          phone: firstOf(c, ["mobile", "phone"], ""),
          email: firstOf(c, ["email"], ""),
          address: firstOf(c, ["address"], ""),
          totalOrders: firstOf(c, ["totalOrder", "totalOrders"], "N/A"),
          totalMoney: spent === undefined || spent === null || spent === "" ? "N/A" : money(num(spent)),
        };
      });
      // The API filters by full phone number only, so names, emails and partial numbers are matched here.
      const needle = fold(word);
      const matches = (r) =>
        [r.name, r.email, r.phone].some((v) => fold(v).includes(needle)) || (digits !== "" && digitsOf(r.phone).includes(digits));
      const picked = !word || byPhone ? rows : rows.filter(matches);
      let lead = partialRows(walk, rows.length, "khách");
      if (!walk.complete && word) {
        lead += "Khách không có trong danh sách dưới đây vẫn có thể có trên Nhanh.vn, đừng kết luận là chưa có. " +
          "Hãy tìm bằng số điện thoại đầy đủ, hoặc tăng maxPages.\n";
      }
      lead += `Có ${picked.length} khách hàng${word ? " khớp" : ""}.`;
      if (picked.some((r) => r.totalOrders === "N/A")) {
        lead += " Nhanh.vn không cho biết số đơn của từng khách ở đây, nên totalOrders ghi N/A, không có nghĩa là khách chưa mua.";
      }
      return listWithTail(lead, picked, 20, "khách");
    },
  },
];

// ------------------------------------------------------------------------- JSON-RPC wiring

// U+2028 and U+2029 are escaped so that a client splitting on every Unicode line break still
// sees one message per line.
function send(obj) {
  const line = JSON.stringify(obj).replace(/[\u2028\u2029]/g, (c) => `\\u${c.charCodeAt(0).toString(16)}`);
  process.stdout.write(line + "\n");
}

function clip(text) {
  if (text.length <= OUTPUT_CAP) return text;
  return `${text.slice(0, OUTPUT_CAP)}\n(đã cắt bớt ${text.length - OUTPUT_CAP} ký tự, hãy chọn khoảng ngắn hơn)`;
}

function rpcFault(code, message) {
  return Object.assign(new Error(message), { rpcCode: code });
}

async function callTool(params) {
  const tool = TOOLS.find((t) => t.name === (params && params.name));
  if (!tool) throw rpcFault(-32602, `không có tool ${params && params.name}`);
  try {
    const text = await tool.run((params && params.arguments) || {});
    return { content: [{ type: "text", text: clip(String(text)) }] };
  } catch (err) {
    return { content: [{ type: "text", text: `Lỗi: ${hideToken(err && err.message ? err.message : err)}` }], isError: true };
  }
}

const HANDLERS = {
  initialize(params) {
    return {
      protocolVersion: (params && params.protocolVersion) || FALLBACK_PROTOCOL,
      capabilities: { tools: {} },
      serverInfo: { name: NAME, version: VERSION },
    };
  },
  ping() {
    return {};
  },
  "tools/list"() {
    return {
      tools: TOOLS.map(({ name, description, inputSchema }) => ({ name, description, inputSchema, annotations: READ_ONLY })),
    };
  },
  "tools/call": callTool,
};

let running = 0;
let stdinDone = false;

function maybeExit() {
  // The empty write runs its callback once everything before it has left the pipe.
  if (stdinDone && running === 0) process.stdout.write("", () => process.exit(0));
}

async function handle(msg) {
  const wantsReply = msg.id !== undefined && msg.id !== null;
  const fn = typeof msg.method === "string" && Object.prototype.hasOwnProperty.call(HANDLERS, msg.method)
    ? HANDLERS[msg.method]
    : null;
  try {
    if (!fn) {
      if (wantsReply) throw rpcFault(-32601, `không hỗ trợ ${msg.method}`);
      return; // notifications we do not know are dropped
    }
    const result = await fn(msg.params);
    if (wantsReply) send({ jsonrpc: "2.0", id: msg.id, result });
  } catch (err) {
    if (wantsReply) {
      send({ jsonrpc: "2.0", id: msg.id, error: { code: err.rpcCode || -32603, message: hideToken(err.message) } });
    }
  }
}

function onLine(raw) {
  const line = raw.trim();
  if (!line) return;
  let msg;
  try {
    msg = JSON.parse(line);
  } catch (_) {
    send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } });
    return;
  }
  if (!msg || typeof msg !== "object") return;
  running += 1;
  handle(msg).finally(() => {
    running -= 1;
    maybeExit();
  });
}

// Messages are separated by "\n" and nothing else (Node's readline also breaks on U+2028/U+2029,
// which are legal inside JSON strings). Splitting happens on bytes, so a character spread over
// two chunks is decoded whole.
let pending = [];

function flushPending() {
  const raw = Buffer.concat(pending).toString("utf8");
  pending = [];
  onLine(raw);
}

process.stdin.on("data", (chunk) => {
  let start = 0;
  for (let end = chunk.indexOf(10); end !== -1; end = chunk.indexOf(10, start)) {
    pending.push(chunk.subarray(start, end));
    flushPending();
    start = end + 1;
  }
  if (start < chunk.length) pending.push(chunk.subarray(start));
});

function onInputEnd() {
  if (stdinDone) return;
  stdinDone = true;
  if (pending.length) flushPending(); // a last message without a newline
  maybeExit();
}

process.stdin.on("end", onInputEnd);
process.stdin.on("error", onInputEnd);

process.stderr.write(`${NAME} ${VERSION} ready (business ${creds.businessId || "?"})\n`);
