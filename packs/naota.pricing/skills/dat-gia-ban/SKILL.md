---
name: Đặt giá bán
description: Ra giá bán từ giá vốn - tách rõ biên lợi nhuận và markup, cộng VAT, làm tròn số chẵn. Dùng cùng tool naota_tinh_gia_ban.
description_en: "Price a product from its cost: margin versus markup, VAT, round to a tidy figure. Works with the naota_tinh_gia_ban tool."
group: Bán hàng
---

# Đặt giá bán

## Khi nào dùng

Người dùng hỏi kiểu: "món này nên bán bao nhiêu", "muốn lãi 30% thì để giá mấy", "nhập về 120 nghìn
thì bán bao nhiêu", hoặc gửi một bảng giá vốn và cần ra giá bán cho từng món.

## Chỗ dễ nhầm nhất

**Biên lợi nhuận khác markup.** Biên lợi nhuận tính trên giá BÁN. Markup tính trên giá VỐN. Cùng giá
vốn 120.000 và cùng câu "lãi 30%", hai cách hiểu cho ra hai giá:

- Theo biên lợi nhuận 30%: bán 171.429, lãi 51.429 mỗi món.
- Theo markup 30%: bán 156.000, lãi 36.000 mỗi món.

Mỗi món lệch nhau hơn 15 nghìn. Nếu người dùng chỉ nói "lãi 30%" mà không nói tính trên giá nào,
**hãy hỏi lại một câu** trước khi tính. Đừng tự đoán.

Người dùng nghĩ theo markup khi họ nói: "cộng thêm 30%", "nhân 1,3", "gấp rưỡi". Họ nghĩ theo biên
lợi nhuận khi nói: "lãi gộp", "margin", "30% doanh thu".

## Cách làm

Gọi `naota_tinh_gia_ban` với `gia_von` và MỘT trong hai: `bien_loi_nhuan` hoặc `ty_le_markup`. Nếu
giá niêm yết đã gồm thuế thì thêm `vat`. Đặt `lam_tron` theo cách shop hay làm tròn giá (1.000 cho
hàng bán lẻ, 10.000 cho hàng đắt tiền).

Tool làm tròn ở bước CUỐI, tức là đúng con số in trên tem giá. Vì thế biên lợi nhuận thật sẽ lệch
một chút so với con số người dùng đưa vào. Tool trả về `bien_loi_nhuan_thuc`: **hãy báo con số
này**, không lặp lại con số người dùng vừa nhập.

Kết quả có `da_hieu` nghĩa là số người dùng ghi có hai cách đọc, ví dụ "1.500". Nói ngay Naota đang
hiểu là bao nhiêu, rồi mới báo giá. Tool báo không đọc được số thì hỏi lại, đừng tự sửa số.

## Báo kết quả thế nào

Thường chỉ cần một câu: giá niêm yết, tiền lãi mỗi món, biên lợi nhuận thật. Chỉ lập bảng khi người
dùng đưa nhiều món cùng một lúc.

Nếu giá tính ra trông lạ (thấp hơn giá vốn, hoặc cao gấp nhiều lần giá thị trường), hãy nói điều đó
trước rồi mới đưa con số. Đừng chỉ đọc số rồi thôi.
