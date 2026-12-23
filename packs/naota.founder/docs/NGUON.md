# Nguồn của gói naota.founder

Các skill trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Jake Schincariol. Dự án: founder-skill.
- Giấy phép: MIT.
- Giấy phép MIT cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ dòng bản quyền và nội dung giấy phép đi kèm.
- Dòng bản quyền của tác giả: Copyright (c) 2026 Jake Schincariol
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/Jakeschincariol/founder-skill
- Gói lấy đúng một bản, mã bản (commit) là `fd9385b0cfe1b96bebce3898fbd506d73eff5a9d`, ngày 06/10/2026.
- Xem bản đó: https://github.com/Jakeschincariol/founder-skill/tree/fd9385b0cfe1b96bebce3898fbd506d73eff5a9d
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `founder-board`: ở `skills/founder-board`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm một đoạn chỉ thư mục ngay dưới tiêu đề; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: Task/Agent tool.
- `founder-competitors`: ở `skills/founder-competitors`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `founder-consumer`: ở `skills/founder-consumer`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm một đoạn chỉ thư mục ngay dưới tiêu đề; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: Task/Agent tool.
- `founder-pricing`: ở `skills/founder-pricing`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm một đoạn chỉ thư mục ngay dưới tiêu đề; thêm khối ghi nguồn ở cuối tệp.
- `founder-offer`: ở `skills/founder-offer`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `founder-cfo`: ở `skills/founder-cfo`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm một đoạn chỉ thư mục ngay dưới tiêu đề; thêm khối ghi nguồn ở cuối tệp.
- `founder-marketing`: ở `skills/founder-marketing`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: hook.
- `founder-brand`: ở `skills/founder-brand`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `founder-ops`: ở `skills/founder-ops`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `founder-launch`: ở `skills/founder-launch`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `founder-plan`: ở `skills/founder-plan`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm một đoạn chỉ thư mục ngay dưới tiêu đề; thêm khối ghi nguồn ở cuối tệp.

"Tác giả có nhắc tới" là những thứ lời dặn gọi tên. Thiếu chúng chưa chắc mục đó không chạy được.

## NAOTA đã làm gì với gói

- Chọn mục nào vào gói và xếp nhóm cho chúng.
- Ở từng tệp lời dặn: những thay đổi ghi theo từng mục ở trên. Chữ trong phần thân vẫn là của tác giả.
- Đổi dấu xuống dòng kiểu Windows thành kiểu Unix cho mọi tệp chữ.
- Không lấy `.claude-plugin/`, `README.md`, `.gitignore` và `tests/` của tác giả.

## Cần gì trước khi dùng

- Tác giả khuyên đi theo thứ tự: board, competitors, consumer, pricing, offer, cfo, marketing, brand, ops, launch, plan. Chạy riêng từng skill cũng được. Các skill chuyển số liệu cho nhau qua thư mục `founder/` ở gốc bộ não.
- `founder-board` (3 thành viên) và `founder-consumer` (mỗi người mua một lượt) gọi agent phụ. Bộ não nào không có công cụ agent phụ thì phải làm lần lượt từng lượt.
- Mặc định có 100 người mua, tức 100 lượt agent phụ. Thêm `--quick` thì còn 20.
- Người mua là giả lập, không phải khách thật. Đừng dùng lời của họ làm lời khen của khách.
- Công cụ luôn in dấu $. Con số vẫn đúng với mọi loại tiền, miễn là bạn nhập cùng một loại tiền.
- Đây không phải lời khuyên về tài chính, thuế hay pháp lý.

## Mã chạy trong gói

Gói có bốn công cụ Python của tác giả, phát đúng như bản gốc:

- `founder-cfo/unit_economics.py`: tính tiền lãi của một đơn vị hàng, điểm hoà vốn, 12 tháng đầu và số tiền mặt cần có.
- `founder-consumer/panel.py`: chia hồ sơ người mua, viết đề cho từng người, kiểm và đếm câu trả lời; không bao giờ trả lời thay ai.
- `founder-pricing/van_westendorp.py`: tính khoảng giá chấp nhận được từ bốn câu trả lời về giá.
- `founder-plan/compile.py`: ghép các tệp trong `founder/` thành bản kế hoạch và tính ra kết luận; nó gọi công cụ của `founder-cfo` ở thư mục bên cạnh, nên hai skill phải nằm cạnh nhau.

Cả bốn chỉ dùng thư viện có sẵn của Python (bản 3.8 trở lên), không gọi mạng, không gọi chương trình khác. Chúng đọc và ghi trong `founder/` hoặc ở đường dẫn bạn đưa. Chúng là công cụ dòng lệnh, không thêm tool nào vào MCP Hub.

Trên Windows, nếu công cụ dừng vì lỗi bảng mã khi in chữ có dấu, đặt `PYTHONIOENCODING=utf-8` rồi chạy lại.

## Gói không tự đổi theo tác giả

Gói đứng yên ở bản nói trên. Tác giả sửa gì về sau thì gói chưa có, cho tới khi NAOTA ra bản mới của gói.

Tới ngày 06/10/2026, bản này vẫn là bản mới nhất của tác giả.
