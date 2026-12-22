---
name: Deploy lên Cloudflare
description: "Đưa Worker hoặc trang web tĩnh lên Cloudflare bằng Wrangler: viết cấu hình, chạy thử, deploy thật rồi gửi lại link đang chạy."
description_en: "Ship a Worker or static site to Cloudflare with Wrangler: write config, dry run, deploy for real, return the live link."
group: Lập trình
---

# Deploy lên Cloudflare

## Khi nào dùng

Dùng khi người dùng muốn đưa một thứ gì đó lên mạng qua Cloudflare. Ví dụ:

- "Đưa trang này lên Cloudflare giúp anh."
- "Up cái landing page này lên mạng."
- "Làm một Worker để nhận webhook."
- "Cập nhật lại Worker api-don-hang."
- "Đẩy thư mục web này lên Pages."

Không dùng skill này để quản lý tài khoản: DNS, tường lửa, SSL, cache, xem lưu lượng, xoá
Worker, đặt biến bí mật. Các việc đó làm bằng công cụ `execute` của kết nối Cloudflare (MCP).

## Công cụ có sẵn

| Công cụ | Làm gì |
| --- | --- |
| `cf_deploy_check` | Soát Node, kết nối và token. Lần đầu deploy luôn gọi cái này trước. |
| `cf_worker_deploy` | Deploy dự án có `wrangler.jsonc`. Thêm `dry_run=true` để đóng gói thử. |
| `cf_pages_deploy` | Đưa một thư mục web tĩnh đã dựng xong lên Pages. |

Cả ba lấy token từ kết nối Cloudflare. Muốn deploy thật thì kết nối đó phải ở mức
**Toàn quyền**. Công cụ báo thiếu quyền thì nói lại đúng như thế, và chỉ người dùng vào trang
Kết nối để nâng quyền. Đừng tìm cách khác để deploy cho bằng được.

## Chọn cách nào

1. **Trang tĩnh làm mới** (chỉ có HTML, CSS, ảnh): nên dùng Worker kèm static assets, tức
   `cf_worker_deploy`. Cloudflare đang dồn tính năng mới vào cách này.
2. **Đã có sẵn dự án Pages**, hoặc người dùng nói rõ muốn dùng Pages: `cf_pages_deploy`.
3. **Cần chạy code phía máy chủ** (API, webhook, nhận form, chuyển hướng): dùng Worker.

## Các bước làm

1. Chưa có **tên** dự án thì hỏi lại. Tên chỉ gồm chữ thường, số và gạch nối, ví dụ
   `tiem-banh-mi`. Tên này thành địa chỉ `<ten>.<tai-khoan>.workers.dev`. Đổi tên về sau là
   ra địa chỉ khác.
2. Để dự án trong bộ não, mặc định ở `projects/<ten>/`. Thư mục nằm ngoài bộ não, hoặc ngoài
   các thư mục làm việc đã thêm ở trang Coding, sẽ bị công cụ từ chối.
3. Viết tệp `wrangler.jsonc` theo một trong các mẫu bên dưới.
4. Gọi `cf_deploy_check` kèm `path`. Đọc kỹ kết quả: thiếu Node, token sai hay token thấy
   nhiều tài khoản đều hiện ra ở bước này.
5. Gọi `cf_worker_deploy` với `dry_run=true`. Lỗi cú pháp hay thiếu tệp sẽ lộ ra ở đây, bản
   đang chạy chưa bị đụng tới.
6. Deploy thật. Bản mới **thay ngay** bản cũ. Nếu dự án đã có khách thật đang dùng, báo trước
   cho người dùng là sẽ ghi đè rồi mới gọi.
7. Gửi lại link nằm trong `urls` của kết quả, kèm một câu nói rõ vừa đưa cái gì lên.

## Mẫu cấu hình

Trang tĩnh, có thư mục `public/` chứa `index.html`:

```jsonc
{
  // trang tĩnh, không có code chạy phía máy chủ
  "name": "tiem-banh-mi",
  "assets": { "directory": "./public" },
  "compatibility_date": "2026-09-01"
}
```

Worker có code, tệp chính là `src/index.js`:

```jsonc
{
  "name": "webhook-don-hang",
  "compatibility_date": "2026-09-01",
  "main": "src/index.js"
}
```

```js
// Trả về một câu chào cho mọi yêu cầu gửi tới.
export default {
  async fetch(request, env) {
    return new Response("Chào bạn, đây là Worker trên Cloudflare");
  },
};
```

Cần D1, KV hay R2 thì thêm khối `d1_databases`, `kv_namespaces` hoặc `r2_buckets` vào cấu
hình. Tạo cơ sở dữ liệu hay bucket trước bằng MCP Cloudflare, rồi chép `id` của nó vào.

## Lỗi thường gặp và cách xử lý

- **"More than one account"**: token nhìn thấy nhiều tài khoản. Nhờ người dùng điền Account ID
  vào ô tuỳ chọn của kết nối Cloudflare, hoặc thêm `"account_id"` vào `wrangler.jsonc`.
- **Mã lỗi 10000, hoặc "Authentication error"**: token thiếu quyền. Worker cần
  Workers Scripts : Edit, Pages cần Cloudflare Pages : Edit. Tạo lại token có quyền đó.
- **Lần chạy đầu rất lâu**: máy đang tải Wrangler về. Trên VPS yếu có thể mất tới 10 phút.
- **Biến bí mật** (ví dụ khoá API của dịch vụ khác): KHÔNG ghi vào `wrangler.jsonc` hay bất kỳ
  tệp nào trong bộ não. Đặt bằng MCP Cloudflare hoặc trên bảng điều khiển của Cloudflare.
