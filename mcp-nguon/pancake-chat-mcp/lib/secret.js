'use strict';

const COVER = '[đã ẩn]';

/** Returns a function that hides the token in any text, in each spelling it can come back in. */
function hider(token) {
  if (!token) return (text) => String(text);
  const inUrl = encodeURIComponent(token);
  const inJson = JSON.stringify(token).slice(1, -1);
  const spellings = new Set([
    token,
    inJson,
    inJson.replaceAll('/', '\\/'),
    inUrl,
    inUrl.replace(/%../g, (hex) => hex.toLowerCase()),
    new URLSearchParams({ t: token }).toString().slice(2),
  ]);
  const longestFirst = [...spellings].sort((a, b) => b.length - a.length);
  return (text) => longestFirst.reduce((out, form) => out.replaceAll(form, COVER), String(text));
}

module.exports = { hider };
