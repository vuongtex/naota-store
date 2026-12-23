# Nguồn của gói naota.playwright

Dành cho người duyệt gói. Các điểm dưới đây được đối chiếu ngày 23/12/2026.

## Của ai

| Phần | Người làm | Giấy phép |
|---|---|---|
| Chương trình `@playwright/mcp` | Microsoft, https://github.com/microsoft/playwright-mcp | Apache-2.0 |
| Bộ điều khiển trình duyệt Playwright mà chương trình trên dùng | Microsoft, https://github.com/microsoft/playwright | Apache-2.0 |
| Phần khai báo kết nối, bảng mức quyền, chữ hướng dẫn | NAOTA | Theo gói này |

Trong gói không có dòng mã nào của Microsoft. Khi kết nối khởi động, `npx` lấy chương trình thẳng từ npm. Gói cũng không kèm trình duyệt.

Lệnh dùng nhãn `latest`, nên chương trình có thể đổi mà gói không đổi. Lúc đối chiếu, npm đang phát bản 0.0.88 và bản này đòi Node.js 20 trở lên.

## Microsoft thêm một công cụ: duyệt thế nào

Công cụ chưa có tên trong `tool_meta` rơi vào dấu `*` của nhóm `write`, tức là cần mức Viết nháp. Người đang để Chỉ xem không bị ảnh hưởng. Chỗ nguy hiểm là một công cụ bấm nút hay đọc cookie kiểu mới: nó cũng rơi vào Viết nháp, trong khi đáng lẽ phải cần Được làm hết.

Vậy nên đọc mô tả công cụ mới trong README của Microsoft và trả lời lần lượt. Gặp câu nào trả lời "có" thì dừng ở đó.

| Câu hỏi | Nếu có | Ví dụ đang xếp như vậy |
|---|---|---|
| Người lạ cầm kết quả của nó có vào được tài khoản của chủ shop không? | `danger` | `browser_cookie_*`, `browser_storage_state`, `browser_network_request` |
| Nó có gửi được thao tác hay mã vào trang không? | `danger` | `browser_click`, `browser_type`, `browser_evaluate`, `browser_route` |
| Nó có đưa trình duyệt sang trang khác, đổi cách hiển thị, hoặc ghi ra file không? | `write` | `browser_navigate`, `browser_emulate_media`, `browser_pdf_save` |
| Nó chỉ cho biết điều đang có trên trang? | `read` | `browser_snapshot`, `browser_find` |

Phân vân giữa hai mức thì lấy mức chặt hơn.

## Hai thứ không được dùng làm lý do nới mức

- Nhãn "Read-only" trong README của Microsoft. Nhãn này có ở cả công cụ đọc cookie.
- Ô khoanh vùng web (`PLAYWRIGHT_MCP_ALLOWED_ORIGINS`). Microsoft ghi rõ nó không phải ranh giới bảo mật và không áp dụng khi trang chuyển hướng.
