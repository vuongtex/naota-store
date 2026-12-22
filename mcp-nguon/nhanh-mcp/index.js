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
 * API facts used (Nhanh.vn Open API v3.0, https://apidocs.nhanh.vn/v3):
 *   - Envelope: { code: 1 | 0, messages, errorCode, data, paginator }.
 *   - Lists page with body.paginator = { size, next }, where `next` is copied back verbatim from
 *     the previous answer's paginator.next. Page size is capped at 100.
 *   - order/list takes filters.createdAtFrom / createdAtTo (unix seconds) and filters.statuses,
 *     and refuses a creation window longer than 45 days, so long periods are split here.
 *   - Rate limit: 150 calls per 30 seconds per app; errorCode 429 when exceeded.
 */

"use strict";

const readline = require("readline");
const pkg = require("./package.json");

const NAME = "nhanh-mcp";
const VERSION = pkg.version;
const FALLBACK_PROTOCOL = "2025-06-18";

const LIVE_ORIGIN = "https://pos.open.nhanh.vn";
const API_PATH = "/v3.0";
const CALL_TIMEOUT_MS = 30000;
const PAUSE_BETWEEN_PAGES_MS = 250;
const MAX_WINDOW_DAYS = 45;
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
function origin() {
  const wanted = String(process.env.NHANH_API_BASE || "").trim().replace(/\/+$/, "");
  const isLoopback = /^http:\/\/(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?$/.test(wanted);
  return isLoopback ? wanted : LIVE_ORIGIN;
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

// Split [from, to] into slices Nhanh accepts (at most 45 calendar days each).
function slices(from, to) {
  const out = [];
  let cursor = from;
  while (cursor <= to) {
    const last = Math.min(to, cursor + MAX_WINDOW_DAYS * SECONDS_PER_DAY - 1);
    out.push([cursor, last]);
    cursor = last + 1;
  }
  return out;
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

function explainRefusal(reply, httpStatus) {
  const code = reply && reply.errorCode !== undefined ? String(reply.errorCode) : "";
  const said = joinMessages(reply && reply.messages);
  if (code === "429") {
    const until = reply && reply.data && reply.data.unlockedAt ? ` (mở lại lúc ${reply.data.unlockedAt})` : "";
    return `Nhanh.vn tạm khoá vì gọi quá nhiều lần${until}. Chờ một lúc rồi thử lại`;
  }
  const parts = [code && `mã ${code}`, said].filter(Boolean);
  return `Nhanh.vn không nhận yêu cầu: ${parts.length ? parts.join(", ") : `HTTP ${httpStatus}`}`;
}

async function nhanh(route, body) {
  assertConfigured();
  const target = new URL(origin() + API_PATH + route);
  target.searchParams.set("appId", creds.appId);
  target.searchParams.set("businessId", creds.businessId);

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
  const text = await res.text();
  let reply = null;
  try {
    reply = text ? JSON.parse(text) : null;
  } catch (_) {
    reply = null;
  }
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
  return values.length && values.every((v) => v && typeof v === "object") ? values : [data];
}

// Walk the cursor pages of one list call. `budget.left` counts pages still allowed, shared by
// every slice of a split period.
async function collect(route, base, pageSize, budget) {
  const rows = [];
  let cursor;
  while (budget.left > 0) {
    const paginator = cursor === undefined ? { size: pageSize } : { size: pageSize, next: cursor };
    const reply = await nhanh(route, { ...base, paginator });
    budget.left -= 1;
    rows.push(...rowsOf(reply.data));
    const next = reply.paginator && reply.paginator.next;
    const hasNext = next !== undefined && next !== null && next !== "" && !(Array.isArray(next) && !next.length);
    if (!hasNext) {
      budget.complete = budget.complete !== false;
      return rows;
    }
    cursor = next;
    if (budget.left > 0) await pause(PAUSE_BETWEEN_PAGES_MS);
  }
  budget.complete = false;
  return rows;
}

// Orders created in the period, respecting the 45 day limit of order/list.
async function fetchOrders({ from, to, statuses, pages, pageSize }) {
  const budget = { left: pages };
  const withStatus = (filters) => (statuses && statuses.length ? { ...filters, statuses } : filters);
  if (from === null && to === null) {
    return { orders: await collect("/order/list", { filters: withStatus({}) }, pageSize, budget), budget };
  }
  if (from === null) {
    return {
      orders: await collect("/order/list", { filters: withStatus({ createdAtTo: to }) }, pageSize, budget),
      budget,
    };
  }
  const orders = [];
  for (const [a, b] of slices(from, to)) {
    if (budget.left <= 0) {
      budget.complete = false;
      break;
    }
    const part = await collect("/order/list", { filters: withStatus({ createdAtFrom: a, createdAtTo: b }) }, pageSize, budget);
    orders.push(...part);
  }
  return { orders, budget };
}

// ------------------------------------------------------------------------------ order maths

// Order status codes of Open API v3.0, with a short Vietnamese name for reports.
const STATUS_NAMES = new Map([
  [54, "Đơn mới"],
  [55, "Đang xác nhận"],
  [56, "Đã xác nhận"],
  [57, "Chờ khách xác nhận"],
  [40, "Đã đóng gói"],
  [42, "Đang đóng gói"],
  [43, "Chờ thu gom"],
  [73, "Đổi kho xuất hàng"],
  [59, "Đang chuyển"],
  [60, "Thành công"],
  [61, "Thất bại"],
  [63, "Khách huỷ"],
  [64, "Hệ thống huỷ"],
  [58, "Hãng vận chuyển huỷ"],
  [68, "Hết hàng"],
  [71, "Đang chuyển hoàn"],
  [72, "Đã chuyển hoàn"],
  [74, "Xác nhận hoàn"],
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

// Goods value of an order: the sum of price x quantity over its lines (no shipping, no discount).
function goodsValue(order) {
  return lineItems(order).reduce((sum, line) => sum + num(line && line.price) * qty(line && line.quantity), 0);
}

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

function listWithTail(lead, list, shown, unit) {
  const head = `${lead}\n\n${JSON.stringify(list.slice(0, shown), null, 2)}`;
  return list.length > shown ? `${head}\n\n(còn ${list.length - shown} ${unit} nữa chưa hiện)` : head;
}

const partialNote = (budget) =>
  budget.complete === false ? " Mới đọc tới số trang tối đa, có thể còn dữ liệu chưa lấy." : "";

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
      const reply = await nhanh("/app/checkaccesstoken", {});
      return JSON.stringify(reply.data === undefined ? {} : reply.data, null, 2);
    },
  },
  {
    name: "get_orders",
    description:
      "Danh sách đơn hàng tạo trong khoảng ngày chọn, lọc được theo trạng thái. Ngày ghi dd/mm/yyyy. " +
      "Không chọn ngày thì Nhanh.vn trả 45 ngày gần nhất.",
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
      const { orders, budget } = await fetchOrders({ from, to, statuses, pages: pageCount(a.maxPages, 5), pageSize: 50 });
      return listWithTail(`Có ${orders.length} đơn hàng.${partialNote(budget)}`, orders, 20, "đơn");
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
      const { orders, budget } = await fetchOrders({ from, to, pages: 20, pageSize: 100 });
      const byStatus = {};
      const byDay = new Map();
      let all = 0;
      let done = 0;
      let doneCount = 0;
      for (const order of orders) {
        const status = orderStatus(order);
        const label = STATUS_NAMES.get(status) || `Trạng thái ${status}`;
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
        period: `${a.fromDate} - ${a.toDate}`,
        totalOrders: orders.length,
        totalRevenue: money(all),
        successOrders: doneCount,
        successRevenue: money(done),
        statusBreakdown: byStatus,
        dailyBreakdown: [...byDay.keys()]
          .sort((x, y) => x - y)
          .map((k) => ({ date: k < 0 ? "không rõ ngày" : vnDayLabel(k - VIETNAM_UTC_SHIFT), revenue: money(byDay.get(k)) })),
      };
      if (budget.complete === false) report.note = partialNote(budget).trim();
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
      const { orders, budget } = await fetchOrders({ from, to, pages: 20, pageSize: 100 });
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
      return `${limit} sản phẩm bán chạy nhất từ ${a.fromDate} đến ${a.toDate}.${partialNote(budget)}\n\n` +
        JSON.stringify(ranked, null, 2);
    },
  },
  {
    name: "get_inventory",
    description: "Xem sản phẩm và số tồn kho hiện tại, tìm được theo tên hoặc theo danh mục.",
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
      if (a.categoryId !== undefined && a.categoryId !== null && a.categoryId !== "") filters.categoryId = Number(a.categoryId);
      const budget = { left: pageCount(a.maxPages, 3) };
      const products = await collect("/product/list", { filters }, 50, budget);
      const rows = products.map((p) => {
        let stock = p.inventory !== undefined ? p.inventory : p.remain;
        if (stock && typeof stock === "object") {
          stock = stock.remain !== undefined ? stock.remain : stock.available !== undefined ? stock.available : stock;
        }
        const price = p.price !== undefined ? p.price : p.prices && p.prices.retail;
        return {
          id: firstOf(p, ["idNhanh", "id"], undefined),
          name: p.name,
          code: firstOf(p, ["code"], ""),
          inventory: stock === undefined || stock === null ? 0 : stock,
          price: price ? money(num(price)) : "N/A",
        };
      });
      return listWithTail(`Có ${rows.length} sản phẩm.${partialNote(budget)}`, rows, 30, "sản phẩm");
    },
  },
  {
    name: "get_customers",
    description: "Tìm khách hàng trên Nhanh.vn theo tên, số điện thoại hoặc email.",
    inputSchema: schema(
      {
        keyword: { type: "string", description: "Tên, số điện thoại hoặc email của khách" },
        maxPages: numberField("Đọc tối đa bao nhiêu trang, mỗi trang 50 khách (mặc định 3)"),
      },
      [],
    ),
    async run(a) {
      const word = String(a.keyword || "").trim();
      const digits = word.replace(/[\s.+-]/g, "");
      const byPhone = /^\d{8,12}$/.test(digits);
      const filters = byPhone ? { mobile: digits } : {};
      const budget = { left: pageCount(a.maxPages, 3) };
      const found = await collect("/customer/list", { filters }, 50, budget);
      const rows = found.map((c) => {
        const spent = firstOf(c, ["totalMoney"], null);
        return {
          id: firstOf(c, ["id", "idNhanh"], undefined),
          name: firstOf(c, ["name", "customerName"], undefined),
          phone: firstOf(c, ["mobile", "phone"], ""),
          email: firstOf(c, ["email"], ""),
          address: firstOf(c, ["address"], ""),
          totalOrders: firstOf(c, ["totalOrder", "totalOrders"], 0),
          totalMoney: spent === null ? "N/A" : money(num(spent)),
        };
      });
      // The list endpoint filters by phone only, so names and emails are matched here.
      const needle = word.toLowerCase();
      const picked = !word || byPhone
        ? rows
        : rows.filter((r) => [r.name, r.email, r.phone].some((v) => String(v || "").toLowerCase().includes(needle)));
      return listWithTail(`Có ${picked.length} khách hàng.${partialNote(budget)}`, picked, 20, "khách");
    },
  },
];

// ------------------------------------------------------------------------- JSON-RPC wiring

function send(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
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
  if (stdinDone && running === 0) process.exit(0);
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

const lines = readline.createInterface({ input: process.stdin, terminal: false, crlfDelay: Infinity });

lines.on("line", (line) => {
  if (!line.trim()) return;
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
});

lines.on("close", () => {
  stdinDone = true;
  maybeExit();
});

process.stderr.write(`${NAME} ${VERSION} ready (business ${creds.businessId || "?"})\n`);
