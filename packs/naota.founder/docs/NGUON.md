# Gói `naota.founder` lấy từ đâu

Các skill trong gói này do **Jake Schincariol** viết, thuộc dự án founder-skill, commit `fd9385b0cfe1` (ngày 2026-10-06).
Trang gốc: <https://github.com/Jakeschincariol/founder-skill>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `founder-board`: thư mục `skills/founder-board`.
- `founder-competitors`: thư mục `skills/founder-competitors`.
- `founder-consumer`: thư mục `skills/founder-consumer`.
- `founder-pricing`: thư mục `skills/founder-pricing`.
- `founder-offer`: thư mục `skills/founder-offer`.
- `founder-cfo`: thư mục `skills/founder-cfo`.
- `founder-marketing`: thư mục `skills/founder-marketing`.
- `founder-brand`: thư mục `skills/founder-brand`.
- `founder-ops`: thư mục `skills/founder-ops`.
- `founder-launch`: thư mục `skills/founder-launch`.
- `founder-plan`: thư mục `skills/founder-plan`.

## Naota đã chỉnh gì

- Phần ruột giữ đúng như bản gốc, không dịch: lời hướng dẫn, `lenses.md`, các tệp mẫu `.json` và `.md`, cùng 4 công cụ Python.
- Mô tả của từng skill được viết lại cho gọn trong 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Mô tả gốc vẫn được giữ ở cuối tệp.
- Có thêm `group: "Founder"` để trang Kỹ năng xếp chung một nhóm.
- 5 skill mở tệp trong thư mục của chính nó bằng `${CLAUDE_SKILL_DIR}` (board, consumer, pricing, cfo, plan). Ngoài Claude Code, không máy nào tự điền biến này. Vì vậy dưới tiêu đề của 5 skill đó có thêm đúng một dòng `Naota:` chỉ đường `skills/<slug>` tính từ gốc bộ não.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.
- Thư mục `.claude-plugin/` và `tests/` của bản gốc không đi theo gói. Phần kiểm thử 4 công cụ nằm ở `tests/naota.founder/` của kho (ngoài gói) và chạy thẳng trên tệp trong gói.

## Mã chạy trong gói

Gói có 4 tệp `.py`. Cả 4 chỉ dùng thư viện có sẵn của Python, **không gọi ra mạng**, không chạy chương trình khác, và chỉ đọc ghi trong thư mục `founder/` (hoặc đường dẫn bạn đưa vào):

- `founder-cfo/unit_economics.py`: tính lãi trên mỗi đơn, điểm hoà vốn, từng tháng của năm đầu, và số tiền cần chuẩn bị.
- `founder-consumer/panel.py`: chia hồ sơ người mua giả lập, viết đề cho từng người, rồi kiểm và đếm câu trả lời. Nó không bao giờ tự trả lời thay người mua.
- `founder-pricing/van_westendorp.py`: từ 4 câu hỏi về giá, tính ra khoảng giá người mua chấp nhận.
- `founder-plan/compile.py`: gom các tệp trong `founder/` thành bản kế hoạch kinh doanh và tính kết luận. Tệp này mở `../founder-cfo/unit_economics.py`, nên hai skill phải nằm cạnh nhau trong `skills/`.

Đây là công cụ dòng lệnh mà mô hình chạy bằng shell khi làm theo skill. Nó không phải plugin của Naota, nên không thêm tool mới nào vào MCP Hub.

## Đọc trước khi dùng

- Nên chạy theo thứ tự: board, competitors, consumer, pricing, offer, cfo, marketing, brand, ops, launch, plan. Skill sau đọc những gì skill trước ghi vào thư mục `founder/` ở gốc bộ não. Chạy lẻ từng skill cũng được.
- `founder-board` và `founder-consumer` cần chạy nhiều agent phụ cùng lúc (tool Agent hay Task). Claude Code, Codex và Grok Build có sẵn tool này. Các bộ não gọi qua API thì không có, nên phải chạy lần lượt và chậm hơn nhiều.
- 100 người mua giả lập nghĩa là 100 lượt gọi agent phụ. Nên thử `--quick` (20 người) trước.
- Người mua giả lập không phải khách thật. Mô hình ngôn ngữ hay dễ gật đầu, nên tỉ lệ mua ra được chỉ là mức cao nhất có thể. Đừng dùng lời họ nói làm lời khen của khách.
- Ví dụ trong skill dùng đô la Mỹ và công cụ luôn in dấu `$`. Con số vẫn đúng với mọi loại tiền, miễn là bạn nhập mọi giá trị cùng một loại tiền.
- Đây không phải lời khuyên về tài chính, pháp lý hay thuế.
