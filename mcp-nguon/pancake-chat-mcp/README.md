# pancake-chat-mcp

Phần mềm nhỏ này nối một trang trên [Pancake](https://pages.fm) với NAOTA. Nối xong, chủ shop chỉ cần nhắn cho NAOTA,
ví dụ: "Sáng nay có ai nhắn mà chưa được trả lời không?"

Bạn không phải tự chạy phần mềm này. Hãy cài gói **Pancake (hộp thư)** trong Kho của NAOTA, NAOTA sẽ tự lo phần còn lại.

## NAOTA làm được gì

Bạn chọn mức quyền cho từng kết nối. Mức sau gồm cả mức trước.

| Mức quyền | NAOTA được làm |
|---|---|
| Chỉ đọc | Đọc tin nhắn, khách, bài đăng, thẻ, nhân viên và số liệu của trang |
| Ghi nháp | Gắn thẻ, giao cuộc trò chuyện cho nhân viên, đánh dấu đã đọc, ghi chú về khách |
| Toàn quyền | Gửi tin và ảnh cho khách thật |

Một kết nối dùng cho một trang. Có ba trang thì tạo ba kết nối.

## Khi gửi ảnh

- Dùng ảnh có sẵn trên máy đang chạy NAOTA: JPEG, PNG, GIF hoặc WebP. Mỗi lần nhiều nhất 10 ảnh.
- Mỗi ảnh tối đa 10 MB. Tài liệu của Pancake ghi giới hạn 500 KB một ảnh, nên hãy thu nhỏ ảnh nặng trước khi gửi.
- Chỉ cần một ảnh sai là cả lượt dừng lại, khách chưa nhận gì.
- Mạng đứt giữa chừng thì NAOTA báo khách đã nhận mấy ảnh. NAOTA không tự gửi lại, để khách không nhận hai lần.

## Chìa khóa của trang

Page Access Token giống như chìa khóa hộp thư. Phần mềm chỉ đưa nó cho máy chủ `pages.fm` của Pancake và che nó trong
mọi câu trả lời.

Trong Pancake, tạo token mới thì token cũ hỏng ngay. Phần mềm khác đang dùng token cũ cũng bị ngắt. Nếu trang đã có
token, hãy chép lại token đó để dùng.

## Dành cho người làm kỹ thuật

Cần Node 18 trở lên, không cài thêm thư viện nào. Chương trình nói chuyện theo chuẩn MCP qua stdio.

| Biến môi trường | Ý nghĩa |
|---|---|
| `PANCAKE_PAGE_ID` | Page ID của trang |
| `PANCAKE_PAGE_ACCESS_TOKEN` | Page Access Token của trang |
| `PANCAKE_API_BASE` | Chỉ để thử nghiệm. Chỉ nhận `http://127.0.0.1:<cổng>` hoặc `http://localhost:<cổng>`, giá trị khác bị bỏ qua |

Tài liệu API của Pancake: https://developer.pancake.biz

## Bản quyền

Hoàng Ngọc Vương, vuong.ai giữ mọi quyền. Thành viên NAOTA được cài và dùng miễn phí. Không bán lại, không chuyển cho
người khác khi chưa được đồng ý bằng văn bản. Xem tệp `LICENSE` và https://vuong.ai/terms.

Phần mềm này do vuong.ai viết, không phải sản phẩm của Pancake.
