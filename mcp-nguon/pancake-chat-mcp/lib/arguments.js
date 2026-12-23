'use strict';

const { Trouble } = require('./trouble');

// A letter, digit, sign or emoji. Spaces, line breaks and zero-width characters do not count.
const VISIBLE = /[^\p{Z}\p{Cc}\p{Cf}]/u;

const hasInk = (text) => VISIBLE.test(text);

/**
 * Checks one value against its published schema and returns it in the declared type.
 * Harmless slips by a model ("3" for 3, 12 for "12") are accepted; a changed meaning never is.
 */
function read(name, rule, value) {
  const wrong = (need) => new Trouble(`Tham số "${name}" ${need}.`);

  switch (rule.type) {
    case 'boolean':
      if (typeof value === 'boolean') return value;
      if (value === 'true') return true;
      if (value === 'false') return false;
      throw wrong('chỉ nhận true hoặc false');

    case 'integer':
    case 'number': {
      const number = typeof value === 'string' && hasInk(value) ? Number(value) : value;
      const whole = rule.type === 'number' || Number.isInteger(number);
      if (typeof number !== 'number' || !Number.isFinite(number) || !whole) {
        throw wrong(rule.type === 'integer' ? 'phải là số nguyên' : 'phải là số');
      }
      if (number < rule.minimum) throw wrong(`nhỏ nhất là ${rule.minimum}`);
      if (number > rule.maximum) throw wrong(`lớn nhất là ${rule.maximum}`);
      return number;
    }

    case 'array':
      if (!Array.isArray(value)) throw wrong('phải là một danh sách');
      if (value.length < rule.minItems) throw wrong(`cần ít nhất ${rule.minItems} mục`);
      if (value.length > rule.maxItems) throw wrong(`chỉ nhận tối đa ${rule.maxItems} mục một lần`);
      return value.map((item, i) => read(`${name}[${i + 1}]`, rule.items, item));

    default: {
      if (typeof value === 'number' && !Number.isSafeInteger(value)) {
        throw wrong('là số quá dài nên đã bị làm tròn, hãy để trong dấu ngoặc kép');
      }
      const text = typeof value === 'number' ? String(value) : value;
      if (typeof text !== 'string') throw wrong('phải là chữ');
      if (!hasInk(text)) throw wrong('đang để trống');
      if (rule.enum && !rule.enum.includes(text)) throw wrong(`chỉ nhận: ${rule.enum.join(', ')}`);
      return text;
    }
  }
}

/**
 * @param lenient an empty optional text counts as "not given". Only for tools that read: when
 *   sending, an empty comment id might mean the caller lost it, and guessing would misdirect a reply.
 */
function readArguments(schema, given, { lenient }) {
  if (given === undefined || given === null) given = {};
  if (typeof given !== 'object' || Array.isArray(given)) throw new Trouble('Tham số phải là một đối tượng JSON.');

  const extra = Object.keys(given).find((key) => !Object.hasOwn(schema.properties, key));
  if (extra !== undefined) {
    const known = Object.keys(schema.properties).join(', ') || 'không có tham số nào';
    throw new Trouble(`Công cụ này không có tham số "${extra.slice(0, 40)}". Tham số dùng được: ${known}.`);
  }

  const clean = {};
  for (const [name, rule] of Object.entries(schema.properties)) {
    const value = given[name];
    const required = schema.required.includes(name);
    const missing = value === undefined || value === null || (lenient && !required && value === '');
    if (!missing) {
      if (!required && typeof value === 'string' && !hasInk(value)) {
        throw new Trouble(`Tham số "${name}" đang để trống. Nếu không cần dùng, hãy bỏ hẳn "${name}" ra khỏi lệnh rồi gọi lại.`);
      }
      clean[name] = read(name, rule, value);
    } else if (required) throw new Trouble(`Thiếu tham số bắt buộc "${name}".`);
  }
  return clean;
}

module.exports = { readArguments };
