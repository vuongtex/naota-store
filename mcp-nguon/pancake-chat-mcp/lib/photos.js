'use strict';

const fs = require('node:fs/promises');
const path = require('node:path');
const { Trouble } = require('./trouble');

const MB = 1024 * 1024;
const MAX_BYTES = 10 * MB;

// Renaming a contract or a key file to .jpg must not be enough to get it sent to a customer.
function kindOf(bytes) {
  const ascii = bytes.toString('latin1', 0, 12);
  if (ascii.startsWith('\x89PNG\r\n\x1a\n')) return { mime: 'image/png', ext: 'png' };
  if (ascii.startsWith('\xff\xd8\xff')) return { mime: 'image/jpeg', ext: 'jpg' };
  if (/^GIF8[79]a/.test(ascii)) return { mime: 'image/gif', ext: 'gif' };
  if (/^RIFF[^]{4}WEBP/.test(ascii)) return { mime: 'image/webp', ext: 'webp' };
  return null;
}

async function open(where, number) {
  const refuse = (why) => new Trouble(`Ảnh thứ ${number} (${where}) ${why}. Chưa có ảnh nào được gửi đi.`);

  if (!path.isAbsolute(where)) throw refuse('cần đường dẫn đầy đủ, ví dụ D:\\Anh\\mau-moi.jpg');
  // On Windows, only looking at a network path already signs in to that other machine.
  if (process.platform === 'win32' && /^[\\/]{2}/.test(where)) throw refuse('nằm trên máy khác, chỉ nhận ảnh có sẵn trên máy này');

  let bytes;
  try {
    // Look before opening: opening a pipe would wait forever.
    const about = await fs.stat(where);
    if (!about.isFile()) throw refuse('không phải là một tệp ảnh');
    if (about.size > MAX_BYTES) throw refuse(`nặng ${(about.size / MB).toFixed(1)} MB, mức tối đa là 10 MB`);
    bytes = await fs.readFile(where);
  } catch (error) {
    if (error instanceof Trouble) throw error;
    throw refuse(error.code === 'ENOENT' ? 'không tìm thấy trên máy' : `không mở được (${error.code || 'lỗi đọc tệp'})`);
  }
  if (!bytes.length) throw refuse('là tệp rỗng');
  if (bytes.length > MAX_BYTES) throw refuse('nặng hơn mức tối đa 10 MB');

  const kind = kindOf(bytes);
  if (!kind) throw refuse('có nội dung không phải ảnh JPEG, PNG, GIF hay WebP, dù tên tệp ghi gì');
  // The name on disk can hold a customer's name or phone number, so it stays home.
  return { bytes, mime: kind.mime, name: `anh-${number}.${kind.ext}` };
}

/** Every photo is opened, checked and held in memory before the first one is uploaded. */
async function openAll(paths) {
  const photos = [];
  for (const where of paths) photos.push(await open(where, photos.length + 1));
  return photos;
}

module.exports = { openAll };
