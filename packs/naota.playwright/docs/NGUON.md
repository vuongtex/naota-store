# Gói `naota.playwright` lấy từ đâu

Gói này **không chứa mã của Playwright**. Nó chỉ có một tệp khai báo connector, nói cho Naota biết cách bật
MCP server chính chủ của Microsoft bằng lệnh sau:

    npx -y @playwright/mcp@latest

- Mã nguồn Playwright MCP: <https://github.com/microsoft/playwright-mcp> (giấy phép Apache-2.0)
- Gói trên npm: <https://www.npmjs.com/package/@playwright/mcp>
- Playwright: <https://github.com/microsoft/playwright> (giấy phép Apache-2.0)

Mỗi lần chạy, npx tải mã thẳng từ npm. Gói không chép tệp nào của Microsoft và không khoá phiên bản: `@latest`
nghĩa là mỗi lần khởi động sẽ lấy bản mới nhất.

## Mỗi tool được xếp vào mức quyền nào

Naota xét danh sách `read` trước, rồi `danger`, rồi `write`. Tool **không có tên trong danh sách nào thì Naota
đoán theo tên**, và phần lớn sẽ bị coi là `read`. Vì thế `tool_meta` phải kể đủ mọi tool. Sót một tool là nó
có thể chạy ngay ở mức Chỉ đọc mà không ai hay.

- `read`: đọc cấu trúc trang, tìm phần tử, đọc nhật ký console và danh sách yêu cầu mạng, các lệnh `verify_*`,
  tô sáng phần tử.
- `write`: mở trang, đổi cỡ cửa sổ, quản lý thẻ, chụp màn hình, lưu PDF, quay video và ghi vết. Những việc này
  đổi trạng thái trình duyệt hoặc ghi tệp, nhưng không tác động lên trang của người khác.
- `danger`: bấm, gõ, điền mẫu, kéo thả, điều khiển chuột theo toạ độ, trả lời hộp thoại. Việc đặt hàng hay xoá
  dữ liệu thật xảy ra ở đây. Thêm vào đó là `browser_evaluate` và `browser_run_code_unsafe` (chạy mã bất kỳ),
  `browser_file_upload` (đưa tệp trên máy lên web), `browser_route` và `browser_network_request` (chặn hoặc
  tự gửi yêu cầu mạng), và mọi lệnh về cookie, localStorage, sessionStorage.

Cookie và storage nằm ở `danger` **kể cả lệnh chỉ đọc**. Chúng chứa phiên đăng nhập: đọc được là đóng giả được
người dùng. Hậu quả đó nặng ngang một lệnh xoá, nên không thể để ở mức đọc.

## Cài đặt mặc định cho an toàn

Bốn ô cấu hình đã điền sẵn `isolated=true` và `headless=true`. Ô quan trọng nhất là `isolated`. Nếu để
Playwright MCP tự chọn, nó dùng hồ sơ lưu trên đĩa và giữ đăng nhập giữa các lần chạy. Gói này đổi lại: mặc
định là một hồ sơ trống, dùng xong bỏ.
