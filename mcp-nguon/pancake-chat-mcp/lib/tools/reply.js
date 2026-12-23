'use strict';

const { segment } = require('../pancake');
const { openAll } = require('../photos');
const { Trouble } = require('../trouble');

// Everything here lands in front of a real customer and cannot be taken back.

const doubt = 'Chưa rõ khách đã nhận được hay chưa. Hãy mở cuộc trò chuyện xem trước, đừng gửi lại ngay.';
// Kept free for the sending itself, so a slow upload cannot leave the customer with half the photos.
const SENDING_TIME = 40_000;
const PANCAKE_PHOTO_LIMIT = 500 * 1024;

const target = {
  conversation_id: {
    type: 'string',
    description: 'Mã cuộc trò chuyện của đúng khách cần trả lời, là trường id trong pancake_conversations_list.',
  },
  reply_to_comment_id: {
    type: 'string',
    description: 'Chỉ nhập khi trả lời một bình luận: mã của bình luận đó, lấy từ pancake_messages_get. ' +
      'Câu trả lời sẽ hiện dưới bài đăng, ai cũng đọc được. Bỏ hẳn tham số này nếu nhắn tin riêng.',
  },
};

/** Fixes where to send once, then hands back a function that delivers one message there. */
function addressee(args, { page, by }) {
  const route = `/conversations/${segment(args.conversation_id, 'Mã cuộc trò chuyện')}/messages`;
  const comment = args.reply_to_comment_id;
  const kind = comment === undefined ? 'reply_inbox' : 'reply_comment';
  const heading = comment === undefined ? { action: kind } : { action: kind, message_id: comment.trim() };
  return { kind, deliver: (content) => page.call('POST', route, { json: { ...heading, ...content }, by }) };
}

const sendText = {
  name: 'pancake_send_message',
  about: 'Khi chủ shop đã chốt câu trả lời, dùng công cụ này để chuyển câu đó đi. ' +
    'Người đọc là người mua ngoài đời: gọi xong là họ thấy, shop hết đường rút lại. ' +
    'Có reply_to_comment_id thì câu trả lời nằm dưới bài đăng cho mọi người xem.',
  fields: {
    ...target,
    message: { type: 'string', minLength: 1, description: 'Nội dung gửi cho khách, giữ nguyên từng chữ.' },
  },
  needs: ['conversation_id', 'message'],
  run: async (args, context) => (await addressee(args, context).deliver({ message: args.message })).text,
};

async function upload(photo, number, { page, by }) {
  try {
    const { data } = await page.call('POST', '/upload_contents', { photo, by: by - SENDING_TIME });
    if (typeof data.id !== 'string' && typeof data.id !== 'number') {
      throw new Trouble('Pancake nhận ảnh nhưng không cấp mã ảnh.');
    }
    return data.id;
  } catch (error) {
    const kb = Math.ceil(photo.bytes.length / 1024);
    const heavy = photo.bytes.length > PANCAKE_PHOTO_LIMIT
      ? ` Ảnh này nặng ${kb} KB, trong khi Pancake ghi giới hạn mỗi ảnh là 500 KB. Hãy thu nhỏ ảnh rồi thử lại.` : '';
    // Even if the upload did arrive, an uploaded photo is not yet a message to anyone.
    throw new Trouble(`Khách chưa nhận được gì: lượt gửi dừng ở ảnh thứ ${number}, lúc còn đang chuyển ảnh sang Pancake. ${error.message}${heavy}`);
  }
}

/** The step was refused, so everything is certain. */
function progress(steps, broken) {
  const photosArrived = steps.slice(0, broken).filter((step) => step.content_ids).length;
  const photosWanted = steps.filter((step) => step.content_ids).length;
  const words = [];
  if (steps[0].message) words.push(broken > 0 ? 'Phần chữ đã gửi rồi.' : 'Phần chữ chưa gửi được.');
  words.push(`Khách đã nhận ${photosArrived} trên ${photosWanted} ảnh.`);
  if (broken > 0) words.push('Nếu gửi tiếp, chỉ gửi phần còn thiếu.');
  return words.join(' ');
}

/** The line died during one step. That step belongs neither with the sent nor with the unsent ones. */
function progressInDoubt(steps, broken) {
  let photos = 0;
  const parts = steps.map((step) => {
    const names = [];
    if (step.message) names.push('phần chữ');
    if (step.content_ids) names.push(`ảnh thứ ${photos += 1}`);
    return names.join(' và ');
  });
  const say = (some) => some.join(', ') || 'không có';
  return `Chắc chắn đã tới khách: ${say(parts.slice(0, broken))}. ` +
    `Không rõ đã tới hay chưa: ${parts[broken]}. ` +
    `Chắc chắn chưa gửi: ${say(parts.slice(broken + 1))}. ` +
    'Hãy mở cuộc trò chuyện xem phần không rõ trước khi làm gì tiếp.';
}

const sendPhotos = {
  name: 'pancake_send_image',
  about: 'Cho người mua xem hình lấy từ ổ đĩa của máy này (JPEG, PNG, GIF, WebP). ' +
    'Hình hiện ngay trong khung chat của họ và ở lại đó, nên chỉ gọi khi chủ shop đã chọn hình. ' +
    'Muốn có lời dẫn thì điền message, lời dẫn đến trước hình. ' +
    'Dưới một bình luận, Pancake cần đủ cặp: một hình và một lời dẫn.',
  fields: {
    ...target,
    paths: {
      type: 'array',
      items: { type: 'string' },
      minItems: 1,
      maxItems: 10,
      description: 'Đường dẫn đầy đủ của từng ảnh trên máy, theo thứ tự muốn gửi. Không nhận link web. ' +
        'Mỗi ảnh tối đa 10 MB, nhưng Pancake có thể từ chối ảnh trên 500 KB, nên ảnh nhẹ là chắc nhất.',
    },
    message: { type: 'string', description: 'Tin chữ đi cùng ảnh. Bỏ hẳn tham số này nếu chỉ gửi ảnh.' },
  },
  needs: ['conversation_id', 'paths'],
  async run(args, context) {
    const { kind, deliver } = addressee(args, context);
    const { paths, message } = args;
    const asComment = kind === 'reply_comment';
    if (asComment && (paths.length !== 1 || message === undefined)) {
      throw new Trouble('Dưới bài đăng, mỗi lần chỉ đăng được một hình có lời đi kèm. Hãy chọn lại 1 hình trong paths, viết lời vào message, rồi gọi lại. Lần này chưa có gì được đăng.');
    }

    const ids = [];
    for (const photo of await openAll(paths)) ids.push(await upload(photo, ids.length + 1, context));

    // One photo per message: many sales channels behind Pancake refuse two at a time.
    const steps = ids.map((id) => ({ content_ids: [id] }));
    if (asComment) steps[0].message = message;
    else if (message !== undefined) steps.unshift({ message });

    for (const [i, step] of steps.entries()) {
      try {
        await deliver(step);
      } catch (error) {
        const inDoubt = error.fate !== 'untouched';
        const report = inDoubt ? progressInDoubt(steps, i) : progress(steps, i);
        throw new Trouble(`Việc gửi bị dừng giữa chừng. ${error.message} ${report}`, { fate: error.fate, advised: inDoubt });
      }
    }
    return JSON.stringify({ ok: true, sent_images: ids.length, text_sent: message !== undefined, kind });
  },
};

module.exports = [sendText, sendPhotos].map((tool) => ({ ...tool, level: 'danger', doubt }));
