'use strict';

const { segment } = require('../pancake');

// These change how the shop's own inbox is arranged. Customers never see any of it.

const conversationId = { type: 'string', description: 'Mã cuộc trò chuyện, là trường id trong pancake_conversations_list.' };
const inConversation = (id, action) => `/conversations/${segment(id, 'Mã cuộc trò chuyện')}/${action}`;

const changes = [
  {
    name: 'pancake_conversation_tag',
    about: 'Xếp cuộc trò chuyện vào một nhóm bằng thẻ, ví dụ nhóm chờ đặt cọc, hoặc đưa ra khỏi nhóm đó. Đây là việc nội bộ, người nhắn không được báo gì.',
    fields: {
      conversation_id: conversationId,
      tag_id: { type: 'string', description: 'Mã thẻ, lấy từ pancake_tags_list. Không ghi tên thẻ.' },
      action: { type: 'string', enum: ['add', 'remove'], description: 'add để gắn, remove để gỡ.' },
    },
    change: (a) => [inConversation(a.conversation_id, 'tags'), { action: a.action, tag_id: a.tag_id.trim() }],
  },
  {
    name: 'pancake_conversation_assign',
    about: 'Mỗi khách cần có người lo, để không bị bỏ sót và không có hai người cùng trả lời. Danh sách mới THAY danh sách cũ, nên hãy ghi đủ mọi người cần giữ lại.',
    fields: {
      conversation_id: conversationId,
      assignee_ids: {
        type: 'array',
        items: { type: 'string' },
        description: 'Những người sẽ phụ trách sau lệnh này, ghi bằng mã trong pancake_staff_list. Ai đang phụ trách mà vắng mặt ở đây sẽ thôi phụ trách. Ghi [] thì cuộc trò chuyện thành chưa có người lo.',
      },
    },
    change: (a) => [inConversation(a.conversation_id, 'assign'), { assignee_ids: a.assignee_ids.map((id) => id.trim()) }],
  },
  {
    name: 'pancake_conversation_mark_read',
    about: 'Khách này để lát nữa trả lời? Cho cuộc trò chuyện nổi lại thành chưa đọc để không ai quên. Việc đã xong thì làm ngược lại, hộp thư chỉ còn những người đang chờ.',
    fields: {
      conversation_id: conversationId,
      read: { type: 'boolean', description: 'true là đã đọc, false là chưa đọc.' },
    },
    change: (a) => [inConversation(a.conversation_id, a.read ? 'read' : 'unread')],
  },
  {
    name: 'pancake_customer_add_note',
    about: 'Nhớ giúp shop một điều về khách, ví dụ hay mặc cỡ nào. Lần sau nhân viên nào mở hồ sơ khách trong Pancake cũng thấy. Không có tin nào được gửi đi.',
    fields: {
      page_customer_id: { type: 'string', description: 'Mã khách, là trường id trong pancake_customers_list. Đây không phải mã cuộc trò chuyện.' },
      message: { type: 'string', minLength: 1, description: 'Nội dung ghi chú.' },
    },
    change: (a) => [`/page_customers/${segment(a.page_customer_id, 'Mã khách')}/notes`, { message: a.message }],
  },
];

module.exports = changes.map(({ change, ...tool }) => ({
  ...tool,
  level: 'write',
  needs: Object.keys(tool.fields),
  doubt: 'Chưa rõ việc này đã được lưu hay chưa. Hãy mở Pancake xem trước, đừng làm lại ngay.',
  async run(args, { page, by }) {
    const [route, json] = change(args);
    return (await page.call('POST', route, { json, by })).text;
  },
}));
