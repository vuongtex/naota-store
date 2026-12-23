'use strict';

const { segment } = require('../pancake');
const period = require('../period');

// Everything here only reads. `less` tells the caller how to get a smaller answer.

const day = (what) => ({ type: 'string', description: `${what}, viết kiểu 2026-11-05, tính theo giờ Việt Nam.` });
const days = { since: day('Từ đầu ngày này'), until: day('Đến hết ngày này') };
const paging = (most) => ({
  page_number: { type: 'integer', minimum: 1, description: 'Trang kết quả thứ mấy, bắt đầu từ 1.' },
  page_size: { type: 'integer', minimum: 1, maximum: most, description: `Số dòng mỗi trang, nhiều nhất ${most}.` },
});

const conversations = {
  name: 'pancake_conversations_list',
  about: 'Mở hàng ra, muốn biết hộp thư có gì mới thì bắt đầu ở đây: 60 cuộc trò chuyện một lượt, ai vừa có động tĩnh nằm trên cùng. ' +
    'Dùng khi cần biết ai vừa nhắn, ai chưa được đọc, hoặc cần conversation_id cho công cụ khác. ' +
    'Không nhập ngày thì không lọc theo ngày.',
  fields: {
    ...days,
    type: { type: 'string', enum: ['INBOX', 'COMMENT'], description: 'Chỉ quan tâm khung chat thì ghi INBOX, chỉ quan tâm phần dưới bài đăng thì ghi COMMENT. Không ghi thì lấy hết.' },
    tags: { type: 'string', description: 'Chỉ lấy cuộc trò chuyện có các thẻ này. Ghi mã thẻ, cách nhau bằng dấu phẩy. Mã lấy từ pancake_tags_list.' },
    unread_first: { type: 'boolean', description: 'true để đưa cuộc chưa đọc lên trước.' },
    last_conversation_id: { type: 'string', description: 'Để xem 60 cuộc cũ hơn: đưa vào mã của cuộc cuối cùng trong lần xem trước.' },
  },
  less: 'chọn khoảng ngày ngắn hơn, hoặc lọc theo type và tags',
  ask: ({ since, until, ...rest }) => ({
    version: 'v2',
    route: '/conversations',
    query: { ...rest, ...period.filter({ since, until }), order_by: 'updated_at' },
  }),
};

const messages = {
  name: 'pancake_messages_get',
  about: 'Người này hỏi gì, shop đã hứa gì với họ: 30 tin một lượt, có cả hồ sơ của họ đi kèm. ' +
    'Nên đọc trước khi soạn câu trả lời.',
  fields: {
    conversation_id: { type: 'string', description: 'Mã cuộc trò chuyện, là trường id trong pancake_conversations_list.' },
    current_count: { type: 'number', description: 'Mốc để lùi về trước: Pancake đưa 30 tin nằm trước mốc này. Lượt đầu không cần ghi, lượt hai ghi 30, lượt ba ghi 60.' },
  },
  needs: ['conversation_id'],
  less: 'xem từng đoạn 30 tin bằng current_count và chỉ hỏi phần cần',
  ask: ({ conversation_id: id, ...query }) => ({
    route: `/conversations/${segment(id, 'Mã cuộc trò chuyện')}/messages`,
    query,
  }),
};

const customers = {
  name: 'pancake_customers_list',
  about: 'Xem danh sách khách của trang: tên, số điện thoại, ghi chú, đơn gần đây. Trường id ở đây là page_customer_id. Không nhập ngày thì lấy 30 ngày qua.',
  fields: {
    ...days,
    ...paging(100),
    order_by: { type: 'string', enum: ['updated_at', 'inserted_at'], description: 'updated_at xếp theo lần thay đổi gần nhất (mặc định), inserted_at xếp theo ngày khách xuất hiện.' },
  },
  less: 'giảm page_size, hoặc chọn khoảng ngày ngắn hơn',
  ask: ({ since, until, ...rest }) => ({
    route: '/page_customers',
    query: { page_number: 1, page_size: 50, order_by: 'updated_at', ...rest, ...period.window({ since, until }, 30) },
  }),
};

const posts = {
  name: 'pancake_posts_list',
  about: 'Xem các bài đã đăng trên trang, kèm số bình luận, lượt thả cảm xúc và số điện thoại thu được. Chỉ xem, không đăng bài. Không nhập ngày thì lấy 30 ngày qua.',
  fields: {
    ...days,
    ...paging(30),
    type: { type: 'string', enum: ['photo', 'video', 'livestream', 'text'], description: 'Chỉ lấy một loại bài: ảnh, video, phát trực tiếp hoặc chữ.' },
  },
  less: 'giảm page_size, hoặc chọn khoảng ngày ngắn hơn',
  ask: ({ since, until, ...rest }) => ({
    route: '/posts',
    query: { page_number: 1, page_size: 30, ...rest, ...period.window({ since, until }, 30) },
  }),
};

const tags = {
  name: 'pancake_tags_list',
  about: 'Chủ shop gọi nhóm khách bằng tên, như "khách sỉ", còn Pancake chỉ hiểu mã số. Tra ở đây để đổi tên nhóm thành tag_id trước khi lọc hộp thư hay xếp nhóm.',
  less: 'xóa bớt thẻ không dùng trong Pancake',
  ask: () => ({ route: '/tags' }),
};

const staff = {
  name: 'pancake_staff_list',
  about: 'Khi chủ shop nói "để bạn Hoa lo khách này", tra ở đây xem Hoa là ai trong Pancake và lấy id của Hoa. Cũng cho biết ai đang trực tuyến.',
  less: 'gỡ bớt nhân viên đã nghỉ khỏi trang trong Pancake',
  ask: () => ({ route: '/users' }),
};

/** The reports differ in what they count, in their route, and in how that route wants its dates. */
function report({ name, about, route, dates, fields = {} }) {
  return {
    name,
    about: `${about} Không nhập ngày thì lấy 7 ngày qua.`,
    fields: { ...days, ...fields },
    less: 'chọn khoảng ngày ngắn hơn',
    ask: ({ since, until, ...rest }) => ({
      route: `/statistics/${route}`,
      query: { ...dates(period.window({ since, until }, 7)), ...rest },
    }),
  };
}
const asSeconds = (span) => span;
const asText = (span) => ({ date_range: period.spoken(span) });

const reports = [
  report({
    name: 'pancake_stats_page',
    about: 'Trả lời câu "trang dạo này đông hay vắng": có bao nhiêu người mới tìm đến, hai bên nhắn và bình luận bao nhiêu, xin được mấy số điện thoại.',
    route: 'pages',
    dates: asSeconds,
  }),
  report({
    name: 'pancake_stats_engagement',
    about: 'So các ngày với nhau, hoặc các giờ với nhau, để chọn lúc cần thêm người trực. Có cả bảng từng nhân viên: tiếp bao nhiêu lượt, lên bao nhiêu đơn.',
    route: 'customer_engagements',
    dates: asText,
    fields: { by_hour: { type: 'boolean', description: 'true để chia số liệu theo từng giờ.' } },
  }),
  report({
    name: 'pancake_stats_staff',
    about: 'Việc từng nhân viên đã làm: số tin và bình luận đã trả lời, số điện thoại xin được, thời gian trả lời trung bình (tính bằng phần nghìn giây).',
    route: 'users',
    dates: asText,
  }),
  report({
    name: 'pancake_stats_tags',
    about: 'Dạo này khách hỏi mua nhiều hơn hay khách phàn nàn nhiều hơn? Nếu shop có xếp khách theo thẻ, các con số đếm ở đây trả lời được, kèm riêng số của hôm nay.',
    route: 'tags',
    dates: asSeconds,
  }),
];

module.exports = [conversations, messages, customers, posts, tags, staff, ...reports].map(({ ask, ...tool }) => ({
  ...tool,
  level: 'read',
  async run(args, { page, by }) {
    const { route, ...options } = ask(args);
    return (await page.call('GET', route, { ...options, by })).text;
  },
}));
