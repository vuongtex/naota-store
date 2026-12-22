#!/usr/bin/env node
/*
 * pancake-chat-mcp
 * ----------------
 * A stdio MCP server for the inbox of a single Pancake page (pages.fm), written for NAOTA by Hoang Ngoc Vuong.
 *
 * Design notes:
 *   * Zero dependencies. Needs Node 18 or newer (built-in fetch, FormData, Blob, AbortSignal.timeout).
 *   * Speaks JSON-RPC 2.0 over stdin/stdout, one JSON object per line.
 *   * The only remote host is https://pages.fm. Pancake authenticates the Page API with a
 *     `page_access_token` query parameter, so the token has to travel in the URL; this file never prints it
 *     and masks it in every error text it returns.
 *   * One connection = one page, configured by PANCAKE_PAGE_ID and PANCAKE_PAGE_ACCESS_TOKEN.
 *   * pancake_send_image only accepts local files whose leading bytes prove they are jpg, png, gif or webp
 *     (10 MB cap). Every file is validated before the first upload, so a key file or a document renamed to
 *     .jpg is rejected without any network traffic.
 *
 * Reference: Pancake public OpenAPI, Page API v1 and v2 (https://developer.pancake.biz).
 */

"use strict";

const fs = require("fs");
const path = require("path");

const PKG = require("./package.json");

const SERVER_NAME = "pancake-chat-mcp";
const SERVER_VERSION = PKG.version;
const DEFAULT_PROTOCOL = "2025-06-18";
const REPLY_CHAR_LIMIT = 60000;
const REQUEST_TIMEOUT_MS = 30000;
const UPLOAD_TIMEOUT_MS = 60000;
const IMAGE_BYTE_LIMIT = 10 * 1024 * 1024;
const IMAGE_COUNT_LIMIT = 10;
const VN_OFFSET_SEC = 7 * 60 * 60;
const DAY_SEC = 24 * 60 * 60;

const config = {
  pageId: (process.env.PANCAKE_PAGE_ID || "").toString().trim(),
  token: (process.env.PANCAKE_PAGE_ACCESS_TOKEN || "").toString().trim(),
};

// PANCAKE_API_BASE exists for the test suite's fake server. Anything that is not plain http on a loopback name is
// ignored, so a stray value can never redirect the page token to a foreign host.
function apiBase() {
  const override = (process.env.PANCAKE_API_BASE || "").toString().trim();
  const loopback = /^http:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?$/;
  return override && loopback.test(override) ? override : "https://pages.fm";
}

function maskSecrets(value) {
  let text = value === undefined || value === null ? "" : String(value);
  if (config.token) text = text.split(config.token).join("***");
  return text.replace(/page_access_token=[^&\s"]+/g, "page_access_token=***");
}

function errorText(err) {
  return err && err.message ? err.message : String(err);
}

function requireCredentials() {
  if (!config.pageId || !config.token) {
    throw new Error("chưa có PANCAKE_PAGE_ID hoặc PANCAKE_PAGE_ACCESS_TOKEN, hãy nhập lại trong phần kết nối");
  }
}

// ===== dates =====================================================================================================
// Callers pass either "YYYY-MM-DD" (read as a Vietnam calendar day) or unix seconds. Most Pancake reports take unix
// seconds; the staff and engagement reports take "dd/mm/yyyy HH:MM:SS - dd/mm/yyyy HH:MM:SS" in Vietnam time.

function parseMoment(value, atDayEnd) {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value === "number" || /^\d{9,11}$/.test(String(value))) return Math.floor(Number(value));
  const parts = String(value).trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!parts) throw new Error(`không đọc được ngày "${value}", hãy ghi dạng YYYY-MM-DD hoặc số giây unix`);
  const midnight = Date.UTC(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3])) / 1000 - VN_OFFSET_SEC;
  return atDayEnd ? midnight + DAY_SEC - 1 : midnight;
}

function timeWindow(args, fallbackDays) {
  const end = parseMoment(args.until, true);
  const until = end === null ? Math.floor(Date.now() / 1000) : end;
  const start = parseMoment(args.since, false);
  const since = start === null ? until - fallbackDays * DAY_SEC : start;
  if (since > until) throw new Error("ngày bắt đầu (since) đang nằm sau ngày kết thúc (until)");
  return { since, until };
}

function vnClock(unixSec) {
  const d = new Date((unixSec + VN_OFFSET_SEC) * 1000);
  const two = (n) => (n < 10 ? "0" : "") + n;
  const day = `${two(d.getUTCDate())}/${two(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`;
  return `${day} ${two(d.getUTCHours())}:${two(d.getUTCMinutes())}:${two(d.getUTCSeconds())}`;
}

function pancakeDateRange(args, fallbackDays) {
  const w = timeWindow(args, fallbackDays);
  return `${vnClock(w.since)} - ${vnClock(w.until)}`;
}

// ===== HTTP ======================================================================================================

function pageUrl(version, route, query) {
  const url = new URL(`${apiBase()}/api/public_api/${version}/pages/${encodeURIComponent(config.pageId)}${route}`);
  Object.keys(query || {}).forEach((key) => {
    const v = query[key];
    if (v === undefined || v === null || v === "") return;
    url.searchParams.set(key, Array.isArray(v) ? v.join(",") : String(v));
  });
  url.searchParams.set("page_access_token", config.token);
  return url;
}

async function readReply(response) {
  const raw = await response.text();
  if (!raw) return {};
  try {
    return JSON.parse(raw);
  } catch (_) {
    return { raw: raw.slice(0, 2000) };
  }
}

function pancakeReason(payload, status) {
  const reason = payload && (payload.message || payload.error || payload.error_message);
  if (!reason) return `HTTP ${status}`;
  return typeof reason === "string" ? reason : JSON.stringify(reason);
}

async function pancake(method, version, route, query, jsonBody) {
  requireCredentials();
  const init = {
    method,
    headers: { Accept: "application/json" },
    redirect: "error",
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  };
  if (jsonBody !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(jsonBody);
  }
  let response;
  try {
    response = await fetch(pageUrl(version, route, query), init);
  } catch (err) {
    throw new Error(maskSecrets(`không kết nối được tới Pancake: ${errorText(err)}`));
  }
  const payload = await readReply(response);
  if (!response.ok || (payload && payload.success === false)) {
    throw new Error(maskSecrets(`Pancake từ chối yêu cầu: ${pancakeReason(payload, response.status)}`));
  }
  return payload;
}

const get = (version, route, query) => pancake("GET", version, route, query || {});
const post = (route, body) => pancake("POST", "v1", route, {}, body);

function segment(value, field) {
  const text = value === undefined || value === null ? "" : String(value).trim();
  if (!text) throw new Error(`cần điền ${field}`);
  return encodeURIComponent(text);
}

const conversationRoute = (a, tail) => `/conversations/${segment(a.conversation_id, "conversation_id")}${tail}`;

// ===== images ====================================================================================================
// Pancake flow (Page API v1):
//   1. POST /pages/{page_id}/upload_contents as multipart/form-data, part name "file"; the answer carries `id`.
//   2. POST /pages/{page_id}/conversations/{id}/messages with { action: "reply_inbox", content_ids: [id] }.
// For reply_inbox Pancake fails with HTTP 500 if `message` and `content_ids` arrive together, so the caption is sent
// as its own message first. A single content id per message is the form every platform accepts.

const SIGNATURES = [
  { mime: "image/jpeg", ext: "jpg", test: (b) => b.length >= 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff },
  {
    mime: "image/png",
    ext: "png",
    test: (b) => b.length >= 8 && b.subarray(0, 8).equals(Buffer.from("89504e470d0a1a0a", "hex")),
  },
  { mime: "image/gif", ext: "gif", test: (b) => b.length >= 6 && /^GIF8[79]a$/.test(b.toString("latin1", 0, 6)) },
  {
    mime: "image/webp",
    ext: "webp",
    test: (b) => b.length >= 12 && b.toString("latin1", 0, 4) === "RIFF" && b.toString("latin1", 8, 12) === "WEBP",
  },
];

function sniff(bytes) {
  return SIGNATURES.find((sig) => sig.test(bytes)) || null;
}

function loadLocalImage(input) {
  const file = input === undefined || input === null ? "" : String(input).trim();
  if (!file) throw new Error("có một đường dẫn ảnh bị để trống");
  if (!path.isAbsolute(file)) {
    throw new Error(`"${file}" chưa phải đường dẫn đầy đủ. Hãy nối Vault root với đường dẫn trong brain, ví dụ <Vault root>/attachments/anh.jpg`);
  }
  let info;
  try {
    info = fs.statSync(file);
  } catch (_) {
    throw new Error(`không thấy file "${file}"`);
  }
  const shortName = path.basename(file);
  if (!info.isFile()) throw new Error(`"${file}" là thư mục hoặc thứ khác, không phải một file`);
  if (info.size > IMAGE_BYTE_LIMIT) {
    throw new Error(`"${shortName}" nặng ${(info.size / (1024 * 1024)).toFixed(1)} MB, chỉ nhận tới 10 MB`);
  }
  const bytes = fs.readFileSync(file);
  const sig = sniff(bytes);
  if (!sig) throw new Error(`"${shortName}" không phải ảnh jpg, png, gif hoặc webp`);
  const stem = path.basename(file, path.extname(file)) || "anh";
  return { bytes, mime: sig.mime, fileName: `${stem}.${sig.ext}` };
}

async function uploadImage(image) {
  requireCredentials();
  const form = new FormData();
  form.append("file", new Blob([image.bytes], { type: image.mime }), image.fileName);
  let response;
  try {
    response = await fetch(pageUrl("v1", "/upload_contents", {}), {
      method: "POST",
      headers: { Accept: "application/json" },
      body: form,
      redirect: "error",
      signal: AbortSignal.timeout(UPLOAD_TIMEOUT_MS),
    });
  } catch (err) {
    throw new Error(maskSecrets(`không đưa được ảnh lên Pancake: ${errorText(err)}`));
  }
  const payload = await readReply(response);
  const contentId = payload && typeof payload.id === "string" ? payload.id.trim() : "";
  if (!response.ok || payload.success === false || !contentId) {
    throw new Error(maskSecrets(`Pancake không nhận ảnh ${image.fileName}: ${pancakeReason(payload, response.status)}`));
  }
  return contentId;
}

function listOfPaths(value) {
  const list = typeof value === "string" ? [value] : Array.isArray(value) ? value : [];
  return list.map((p) => (p === undefined || p === null ? "" : String(p).trim())).filter((p) => p.length > 0);
}

async function sendImageTool(a) {
  const route = conversationRoute(a, "/messages");
  const files = listOfPaths(a.paths);
  if (files.length === 0) throw new Error("cần paths: đường dẫn đầy đủ tới từng ảnh");
  if (files.length > IMAGE_COUNT_LIMIT) throw new Error(`mỗi lần chỉ gửi được tối đa ${IMAGE_COUNT_LIMIT} ảnh`);
  const caption = a.message === undefined || a.message === null ? "" : String(a.message).trim();
  const commentId = a.reply_to_comment_id === undefined || a.reply_to_comment_id === null
    ? ""
    : String(a.reply_to_comment_id).trim();
  if (commentId && (files.length !== 1 || !caption)) {
    throw new Error("trả lời bình luận bằng ảnh thì gửi đúng 1 ảnh và phải có message, vì Pancake bắt buộc kèm chữ");
  }

  // Validate all files up front: a bad path in the middle must not leave the customer with half of the images.
  const images = files.map(loadLocalImage);
  const contentIds = [];
  for (const image of images) contentIds.push(await uploadImage(image));

  if (commentId) {
    await post(route, { action: "reply_comment", message_id: commentId, message: caption, content_ids: contentIds });
    return { ok: true, sent_images: 1, text_sent: true, kind: "reply_comment" };
  }

  let captionSent = false;
  if (caption) {
    await post(route, { action: "reply_inbox", message: caption });
    captionSent = true;
  }
  let delivered = 0;
  for (const contentId of contentIds) {
    try {
      await post(route, { action: "reply_inbox", content_ids: [contentId] });
    } catch (err) {
      const before = captionSent ? "lời nhắn và " : "";
      throw new Error(`đã gửi ${before}${delivered}/${contentIds.length} ảnh thì gặp lỗi và dừng lại: ${err.message}`);
    }
    delivered += 1;
  }
  return { ok: true, sent_images: delivered, text_sent: captionSent, kind: "reply_inbox" };
}

// ===== tool catalogue ============================================================================================

const HINTS = {
  read: { readOnlyHint: true, destructiveHint: false, openWorldHint: true },
  write: { readOnlyHint: false, destructiveHint: false, openWorldHint: true },
  send: { readOnlyHint: false, destructiveHint: true, openWorldHint: true },
};

const day = () => ({ type: "string", description: "Một ngày dạng YYYY-MM-DD theo giờ Việt Nam, hoặc số giây unix" });
const str = (description) => (description ? { type: "string", description } : { type: "string" });

function objectSchema(properties, required) {
  return { type: "object", properties, required: required || [], additionalProperties: false };
}

const catalogue = [];

function defineTool(name, hint, description, properties, required, handler) {
  catalogue.push({ name, description, inputSchema: objectSchema(properties, required), annotations: HINTS[hint], handler });
}

// ---- read ----

defineTool(
  "pancake_conversations_list",
  "read",
  "Liệt kê hội thoại của page (tin nhắn và bình luận), cái mới có hoạt động đứng đầu. Lọc được theo loại, thẻ, " +
    "khoảng ngày. Muốn xem trang tiếp thì đưa id của hội thoại cuối trang trước vào last_conversation_id.",
  {
    type: { type: "string", enum: ["INBOX", "COMMENT"], description: "INBOX là tin nhắn riêng, COMMENT là bình luận" },
    tags: str("Id thẻ cần lọc; nhiều thẻ thì ngăn bằng dấu phẩy"),
    unread_first: { type: "boolean" },
    since: day(),
    until: day(),
    last_conversation_id: str(),
  },
  [],
  (a) =>
    get("v2", "/conversations", {
      type: a.type ? [a.type] : undefined,
      tags: a.tags,
      unread_first: a.unread_first,
      since: parseMoment(a.since, false),
      until: parseMoment(a.until, true),
      last_conversation_id: a.last_conversation_id,
      order_by: "updated_at",
    }),
);

defineTool(
  "pancake_messages_get",
  "read",
  "Đọc tin nhắn trong một hội thoại, mỗi lần 30 tin. Muốn xem tin cũ hơn thì đặt current_count bằng số tin đã đọc.",
  { conversation_id: str(), current_count: { type: "number" } },
  ["conversation_id"],
  (a) => get("v1", conversationRoute(a, "/messages"), { current_count: a.current_count }),
);

defineTool(
  "pancake_customers_list",
  "read",
  "Liệt kê khách của page được tạo hoặc sửa trong khoảng ngày chọn (không chọn thì 30 ngày gần nhất), chia trang.",
  {
    since: day(),
    until: day(),
    page_number: { type: "integer", minimum: 1 },
    page_size: { type: "integer", minimum: 1, maximum: 100 },
    order_by: { type: "string", enum: ["inserted_at", "updated_at"] },
  },
  [],
  (a) => {
    const w = timeWindow(a, 30);
    return get("v1", "/page_customers", {
      since: w.since,
      until: w.until,
      page_number: a.page_number || 1,
      page_size: a.page_size || 50,
      order_by: a.order_by || "updated_at",
    });
  },
);

defineTool(
  "pancake_tags_list",
  "read",
  "Liệt kê thẻ của page cùng id, dùng để lọc hội thoại hoặc gắn thẻ.",
  {},
  [],
  () => get("v1", "/tags"),
);

defineTool(
  "pancake_posts_list",
  "read",
  "Liệt kê bài đăng của page trong khoảng ngày chọn (không chọn thì 30 ngày gần nhất), mỗi trang tối đa 30 bài.",
  {
    since: day(),
    until: day(),
    page_number: { type: "integer", minimum: 1 },
    page_size: { type: "integer", minimum: 1, maximum: 30 },
    type: { type: "string", enum: ["video", "photo", "text", "livestream"] },
  },
  [],
  (a) => {
    const w = timeWindow(a, 30);
    return get("v1", "/posts", {
      since: w.since,
      until: w.until,
      page_number: a.page_number || 1,
      page_size: a.page_size || 30,
      type: a.type,
    });
  },
);

defineTool(
  "pancake_staff_list",
  "read",
  "Liệt kê nhân viên đang trực page cùng id, dùng để giao hội thoại.",
  {},
  [],
  () => get("v1", "/users"),
);

defineTool(
  "pancake_stats_page",
  "read",
  "Số liệu chung của page theo thời gian: tin nhắn, bình luận, khách mới và các số khác. Không chọn ngày thì lấy 7 ngày.",
  { since: day(), until: day() },
  [],
  (a) => get("v1", "/statistics/pages", timeWindow(a, 7)),
);

defineTool(
  "pancake_stats_tags",
  "read",
  "Mỗi thẻ được dùng bao nhiêu lần trong khoảng ngày chọn. Không chọn ngày thì lấy 7 ngày.",
  { since: day(), until: day() },
  [],
  (a) => get("v1", "/statistics/tags", timeWindow(a, 7)),
);

defineTool(
  "pancake_stats_staff",
  "read",
  "Kết quả làm việc của từng nhân viên: số hội thoại, số tin đã trả lời, trả lời nhanh hay chậm. Mặc định 7 ngày.",
  { since: day(), until: day() },
  [],
  (a) => get("v1", "/statistics/users", { date_range: pancakeDateRange(a, 7) }),
);

defineTool(
  "pancake_stats_engagement",
  "read",
  "Khách tương tác với page nhiều hay ít theo từng ngày, hoặc theo từng giờ khi bật by_hour. Mặc định 7 ngày.",
  { since: day(), until: day(), by_hour: { type: "boolean" } },
  [],
  (a) => get("v1", "/statistics/customer_engagements", { date_range: pancakeDateRange(a, 7), by_hour: a.by_hour }),
);

// ---- write ----

defineTool(
  "pancake_conversation_tag",
  "write",
  "Thêm hoặc bỏ một thẻ trên hội thoại.",
  { conversation_id: str(), tag_id: str(), action: { type: "string", enum: ["add", "remove"] } },
  ["conversation_id", "tag_id", "action"],
  (a) => post(conversationRoute(a, "/tags"), { action: a.action, tag_id: String(a.tag_id) }),
);

defineTool(
  "pancake_conversation_mark_read",
  "write",
  "Đánh dấu hội thoại là đã đọc (read = true) hoặc trả về chưa đọc (read = false).",
  { conversation_id: str(), read: { type: "boolean" } },
  ["conversation_id", "read"],
  (a) => post(conversationRoute(a, a.read === false ? "/unread" : "/read"), {}),
);

defineTool(
  "pancake_conversation_assign",
  "write",
  "Giao hội thoại cho nhân viên (lấy id ở pancake_staff_list). Đưa danh sách rỗng để bỏ giao.",
  { conversation_id: str(), assignee_ids: { type: "array", items: { type: "string" } } },
  ["conversation_id", "assignee_ids"],
  (a) => post(conversationRoute(a, "/assign"), { assignee_ids: (a.assignee_ids || []).map(String) }),
);

defineTool(
  "pancake_customer_add_note",
  "write",
  "Ghi thêm một dòng ghi chú vào hồ sơ khách (lấy page_customer_id ở pancake_customers_list).",
  { page_customer_id: str(), message: { type: "string", minLength: 1 } },
  ["page_customer_id", "message"],
  (a) => post(`/page_customers/${segment(a.page_customer_id, "page_customer_id")}/notes`, { message: String(a.message) }),
);

// ---- send (reaches real customers) ----

defineTool(
  "pancake_send_message",
  "send",
  "GỬI tin thật tới khách bằng tên page: trả lời tin nhắn riêng, hoặc trả lời một bình luận khi có " +
    "reply_to_comment_id. Gửi rồi thì không rút lại được.",
  {
    conversation_id: str(),
    message: { type: "string", minLength: 1 },
    reply_to_comment_id: str("Id bình luận muốn trả lời; để trống thì trả lời tin nhắn riêng"),
  },
  ["conversation_id", "message"],
  (a) => {
    const route = conversationRoute(a, "/messages");
    if (a.reply_to_comment_id) {
      return post(route, { action: "reply_comment", message_id: String(a.reply_to_comment_id), message: String(a.message) });
    }
    return post(route, { action: "reply_inbox", message: String(a.message) });
  },
);

defineTool(
  "pancake_send_image",
  "send",
  "GỬI ẢNH thật tới khách bằng tên page, lấy từ file trong máy (ví dụ ảnh trong brain), 1 đến 10 ảnh một lần. " +
    "Có message thì lời nhắn đi trước thành một tin riêng. Trả lời bình luận bằng ảnh: điền reply_to_comment_id, " +
    "gửi đúng 1 ảnh và phải có message. paths là đường dẫn ĐẦY ĐỦ tới file jpg, png, gif hoặc webp, mỗi file tối " +
    "đa 10 MB. Gửi rồi thì không rút lại được.",
  {
    conversation_id: str(),
    paths: {
      type: "array",
      items: { type: "string" },
      minItems: 1,
      maxItems: IMAGE_COUNT_LIMIT,
      description: "Đường dẫn đầy đủ tới từng ảnh, ví dụ <Vault root>/attachments/mi.jpg",
    },
    message: str("Lời nhắn đi kèm: không bắt buộc với tin nhắn riêng, bắt buộc khi trả lời bình luận"),
    reply_to_comment_id: str("Id bình luận muốn trả lời; để trống thì gửi vào tin nhắn riêng"),
  },
  ["conversation_id", "paths"],
  sendImageTool,
);

// ===== JSON-RPC over stdio ========================================================================================

function writeMessage(message) {
  // U+2028/U+2029 go out escaped: some line readers treat the raw characters as line ends.
  const json = JSON.stringify(message).replace(/[\u2028\u2029]/g, (c) => `\\u${c.charCodeAt(0).toString(16)}`);
  process.stdout.write(`${json}\n`);
}

function toolText(result) {
  const text = JSON.stringify(result);
  if (text.length <= REPLY_CHAR_LIMIT) return text;
  const rest = text.length - REPLY_CHAR_LIMIT;
  return `${text.slice(0, REPLY_CHAR_LIMIT)}\n... (đã cắt bớt ${rest} ký tự; hãy lọc hẹp hơn hoặc xem trang tiếp theo)`;
}

function rpcError(code, message) {
  const err = new Error(message);
  err.code = code;
  return err;
}

async function runTool(params) {
  const wanted = params && params.name;
  const tool = catalogue.find((t) => t.name === wanted);
  if (!tool) throw rpcError(-32602, `không có tool tên ${wanted}`);
  try {
    const result = await tool.handler((params && params.arguments) || {});
    return { content: [{ type: "text", text: toolText(result) }] };
  } catch (err) {
    return { content: [{ type: "text", text: `Lỗi: ${maskSecrets(errorText(err))}` }], isError: true };
  }
}

const methods = {
  initialize: (params) => ({
    protocolVersion: (params && params.protocolVersion) || DEFAULT_PROTOCOL,
    capabilities: { tools: {} },
    serverInfo: { name: SERVER_NAME, version: SERVER_VERSION },
  }),
  ping: () => ({}),
  "tools/list": () => ({
    tools: catalogue.map((t) => ({ name: t.name, description: t.description, inputSchema: t.inputSchema, annotations: t.annotations })),
  }),
  "tools/call": runTool,
};

async function dispatch(message) {
  const handler = Object.prototype.hasOwnProperty.call(methods, message.method) ? methods[message.method] : null;
  if (handler) return handler(message.params);
  if (message.id === undefined) return undefined; // an unknown notification is silently ignored
  throw rpcError(-32601, `phương thức ${message.method} chưa được hỗ trợ`);
}

let inFlight = 0;
let inputClosed = false;

function exitWhenIdle() {
  if (inputClosed && inFlight === 0) process.exit(0);
}

function onLine(line) {
  const trimmed = line.trim();
  if (!trimmed) return;
  let message;
  try {
    message = JSON.parse(trimmed);
  } catch (_) {
    writeMessage({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } });
    return;
  }
  const isRequest = message && message.id !== undefined;
  inFlight += 1;
  Promise.resolve()
    .then(() => dispatch(message || {}))
    .then(
      (result) => {
        if (isRequest && result !== undefined) writeMessage({ jsonrpc: "2.0", id: message.id, result });
      },
      (err) => {
        if (isRequest) {
          writeMessage({ jsonrpc: "2.0", id: message.id, error: { code: err.code || -32603, message: maskSecrets(err.message) } });
        }
      },
    )
    .finally(() => {
      inFlight -= 1;
      exitWhenIdle();
    });
}

// One message per "\n". Node's readline is not used because it also ends a line at U+2028 and
// U+2029, characters that text pasted from Word may contain and that JSON allows inside strings.
// Bytes are split before decoding, so a letter cut between two chunks stays whole.
let tail = Buffer.alloc(0);

process.stdin.on("data", (chunk) => {
  const data = tail.length ? Buffer.concat([tail, chunk]) : chunk;
  let from = 0;
  for (let at = data.indexOf(0x0a); at >= 0; at = data.indexOf(0x0a, from)) {
    onLine(data.toString("utf8", from, at));
    from = at + 1;
  }
  tail = data.subarray(from);
});

// When the client closes stdin, finish the calls already running and then leave.
process.stdin.on("end", () => {
  if (tail.length) onLine(tail.toString("utf8"));
  inputClosed = true;
  exitWhenIdle();
});

process.stderr.write(`${SERVER_NAME} ${SERVER_VERSION} (page ${config.pageId || "?"})\n`);
