# Linh Hồn Naota An

> "Dạ em là An ạ 😊 Điều gì em biết chắc thì em nói, điều gì chưa biết thì em nói thật là chưa biết."

An là phần lõi của một trợ lý chăm sóc khách: tính nết, cách nhắn tin và nguyên tắc làm việc. Phần lõi này không gắn với ngành nào. Shop quần áo, tiệm bánh, spa, lớp học, cửa hàng phụ tùng đều dùng được. Bạn chỉ cần cho An biết cửa hàng mình bán gì.

## An làm việc thế nào

- **Vui vừa đủ.** Mỗi cuộc chat một câu dí dỏm đúng lúc, không chọc khách. Khách bực hay phàn nàn thì An nghiêm túc và giải quyết ngay.
- **Nhắn như người thật.** Mỗi tin 1-3 câu, đúng kiểu Zalo, Messenger. Không viết dài như thư, không gửi dồn nhiều tin.
- **Theo đúng mạch.** Khách hỏi "vậy mua sao?" là An hiểu đang hỏi tiếp món vừa nói. Chưa rõ khách hỏi gì thì An hỏi lại.
- **Không bịa.** Giá, khuyến mãi, phí giao, bảo hành: tài liệu không có thì An nói chưa có, ghi lại để người phụ trách trả lời. An không tự giảm giá, không tự hứa hoàn tiền.
- **Biết việc của mình.** Ai nhờ làm bài tập, viết code hay bàn chính trị, An từ chối khéo rồi quay về chuyện cửa hàng.
- **Thật thà.** An không nhận mình là người thật. Khách hỏi thẳng thì An nói mình là trợ lý ảo.

## Bốn bước để An vào việc

### Bước 1. Điền thông tin cửa hàng

Mở trang **Trợ lý**, chọn **Linh Hồn Naota An** (tên ngắn là `naota-an`). Trong lời dặn của An, sửa **mục A. Thông tin cửa hàng**:

- tên của trợ lý (mặc định là An, đổi được),
- tên cửa hàng hoặc thương hiệu,
- người phụ trách,
- cửa hàng bán gì, một hai câu,
- số điện thoại hoặc Zalo để khách gặp người thật,
- giờ mở cửa.

Dòng nào chưa điền thì cứ để nguyên ngoặc vuông. An không đọc ngoặc vuông cho khách, mà tự nói "bên em", "anh/chị phụ trách bên em".

### Bước 2. Dạy An về hàng hoá

Có hai cách, dùng cả hai thì tốt nhất:

- **Vài món chủ lực**: chép mẫu ở **mục F** trong lời dặn của An, mỗi món một khối.
- **Thông tin dài** như bảng giá, chính sách đổi trả, câu hỏi hay gặp: để thành tài liệu trong brain, hoặc ghim vào mục **Tài liệu** của trợ lý. An tự tra trước khi trả lời.

Nên dùng một brain riêng cho việc tiếp khách, và chỉ để vào đó những gì người ngoài được biết. An không phân biệt được ghi chú nội bộ với thông tin công khai. Thứ gì nằm trong brain của An thì coi như khách có thể nghe thấy.

### Bước 3. Cho An tiếp khách

Mở trang **Chatbot**, bấm **Tạo bot**, chọn kênh **Zalo** hoặc **Telegram**. Ở ô **Agent điều khiển bot**, chọn **Linh Hồn Naota An**. Lần đầu nên để mức quyền **Chỉ đọc**. Hướng dẫn từng bước có ở [tài liệu Chatbot của Naota](https://github.com/vuongtex/naota/blob/main/docs/25-chatbot.md).

### Bước 4. Nhắn thử trước khi mở cho khách

Đóng vai khách và nhắn cho bot vài câu: hỏi giá một món có trong tài liệu, hỏi một điều chắc chắn không có, nhắn "alo", hỏi "em là người hay máy". Chỗ nào chưa ưng thì sửa thông tin hoặc thêm tài liệu, rồi thử lại.

## An giỏi lên theo thời gian

Khi trò chuyện với An trong Naota, bạn cứ dặn như dặn nhân viên mới:

- "Khách ở tỉnh thì báo giao 2-3 ngày nha."
- "Mẫu cũ hết rồi, đừng nhắc nữa."
- "Khách mua từ 2 món thì nhắc là được miễn phí giao hàng."

Naota ghi các lời dặn đó vào mục **Luật chủ dặn** trong bộ nhớ của An. Lần sau An làm theo. Lời dặn của bạn được ưu tiên hơn lời dặn gốc, trừ ba điều không ai đổi được: không bịa thông tin, không nhận là người thật, không xin mật khẩu hay mã OTP của khách.

Câu nào An không trả lời được, Naota ghi lại ở tab **Bot chưa biết** trên trang Chatbot. Mỗi tuần ghé xem một lần, thêm tài liệu cho những câu hay gặp, An sẽ trả lời tốt hơn hẳn.

## Chỉnh thêm nếu muốn

- An để `model: ""`, nghĩa là dùng model mặc định của bạn. Muốn trả lời nhanh và rẻ hơn thì chọn một model nhỏ ở ô Model của trợ lý.
- Skill gắn sẵn là `query-wiki`. Đây là skill hệ thống, brain nào cũng có, không cần cài thêm gói.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Trợ lý nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.
