'use strict';

const { Trouble } = require('./trouble');

const DAY = 86400;
const VIETNAM = 7 * 3600;

const nowSeconds = () => Math.floor(Date.now() / 1000);

/** `edge` is 'since' (first second of the day) or 'until' (last second). */
function toSeconds(value, edge) {
  const text = String(value).trim();
  // Eight bare digits are far more likely a date without dashes than a moment in 1970.
  if (/^(0|\d{9,10})$/.test(text)) return Number(text);

  const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (parts) {
    const midnightUtc = Date.parse(`${text}T00:00:00Z`);
    // Some engines roll 30 February into March, so the day has to survive a round trip.
    if (!Number.isNaN(midnightUtc) && new Date(midnightUtc).toISOString().startsWith(text)) {
      const start = midnightUtc / 1000 - VIETNAM;
      return edge === 'until' ? start + DAY - 1 : start;
    }
    throw new Trouble(`Không có ngày ${text} trên lịch. Hãy kiểm tra lại "${edge}".`);
  }
  throw new Trouble(`"${edge}" phải viết theo kiểu năm-tháng-ngày, ví dụ 2026-11-05. Giá trị nhận được: ${text.slice(0, 40)}`);
}

function inOrder(since, until) {
  if (since > until) throw new Trouble('Khoảng ngày đang bị ngược: until phải trùng với since hoặc muộn hơn.');
  return { since, until };
}

/** Always gives both ends. With no dates it covers the last `days` days. */
function window(args, days) {
  const until = args.until === undefined ? nowSeconds() : toSeconds(args.until, 'until');
  const since = args.since === undefined ? until - days * DAY : toSeconds(args.since, 'since');
  return inOrder(since, until);
}

/** Gives only what the caller asked for, because no date here means "no date filter". */
function filter(args) {
  if (args.since !== undefined) return window(args, 0);
  return args.until === undefined ? {} : { until: toSeconds(args.until, 'until') };
}

function vietnamClock(seconds) {
  const [date, time] = new Date((seconds + VIETNAM) * 1000).toISOString().split('T');
  return `${date.split('-').reverse().join('/')} ${time.slice(0, 8)}`;
}

const spoken = ({ since, until }) => `${vietnamClock(since)} - ${vietnamClock(until)}`;

module.exports = { window, filter, spoken };
