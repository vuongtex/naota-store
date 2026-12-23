# Nguồn của gói naota.hermes-productivity

Các skill trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Nous Research. Dự án: Hermes Agent.
- Giấy phép: MIT.
- Giấy phép MIT cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ dòng bản quyền và nội dung giấy phép đi kèm.
- Dòng bản quyền của tác giả: Copyright (c) 2025 Nous Research
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/NousResearch/hermes-agent
- Gói lấy đúng một bản, mã bản (commit) là `463292351fec7ea74013e8ff6080eba82806cab3`, ngày 05/09/2026.
- Xem bản đó: https://github.com/NousResearch/hermes-agent/tree/463292351fec7ea74013e8ff6080eba82806cab3
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `airtable`: ở `skills/productivity/airtable`.
  Người viết ghi trong tệp: community.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Cần có lệnh: `curl`.
  Cần đặt biến: `AIRTABLE_API_KEY`.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `box`: ở `skills/productivity/box`.
  Người viết ghi trong tệp: Chris Kim (iskysun96), Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Cần có lệnh: `box`.
- `notion`: ở `skills/productivity/notion`.
  Người viết ghi trong tệp: community.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Cần đặt biến: `NOTION_API_KEY`.
  Tác giả có nhắc tới: Task/Agent tool.
- `obsidian`: ở `skills/note-taking/obsidian`.
  Người viết ghi trong tệp: Teknium (teknium1), Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `google-workspace`: ở `skills/productivity/google-workspace`.
  Người viết ghi trong tệp: Nous Research.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `teams-meeting-pipeline`: ở `skills/productivity/teams-meeting-pipeline`.
  Người viết ghi trong tệp: Hermes Agent + Teknium.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Cần có lệnh: `hermes`.
  Cần đặt biến: `MSGRAPH_TENANT_ID`, `MSGRAPH_CLIENT_ID`, `MSGRAPH_CLIENT_SECRET`.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `maps`: ở `skills/productivity/maps`.
  Người viết ghi trong tệp: Mibayy.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `weekly-review-planning`: ở `skills/productivity/weekly-review-planning`.
  Người viết ghi trong tệp: Ben Barclay (benbarclay), Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.

"Tác giả có nhắc tới" là những thứ lời dặn gọi tên. Thiếu chúng chưa chắc mục đó không chạy được.

## NAOTA đã làm gì với gói

- Chọn mục nào vào gói và xếp nhóm cho chúng.
- Ở từng tệp lời dặn: những thay đổi ghi theo từng mục ở trên. Chữ trong phần thân vẫn là của tác giả.
- Đổi dấu xuống dòng kiểu Windows thành kiểu Unix cho mọi tệp chữ.

## Cần gì trước khi dùng

- Không có yêu cầu chung cho cả gói. Yêu cầu riêng của từng mục, nếu có, ghi ở danh sách trên.

## Gói không tự đổi theo tác giả

Gói đứng yên ở bản nói trên. Tác giả sửa gì về sau thì gói chưa có, cho tới khi NAOTA ra bản mới của gói.

Lần gần nhất NAOTA xem kho của tác giả là ngày 22/12/2026, ở bản `ce0bcaefec7f`. Lúc đó:

- `box` đã dời sang `optional-skills/productivity/box`.
- `google-workspace` đã dời sang `optional-skills/productivity/google-workspace`.
- Không còn trong kho của tác giả: `airtable`, `notion`.
- Tác giả đã sửa tiếp: `box`, `google-workspace`, `teams-meeting-pipeline`, `weekly-review-planning`.
