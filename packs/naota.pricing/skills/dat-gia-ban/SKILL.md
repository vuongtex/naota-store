---
name: Đặt giá bán
name_en: Sell and Still Earn
description: "Tính giá bán bằng naota_tinh_gia_ban, cho biết mỗi món lãi thật bao nhiêu khi sàn trừ phí, giá nhập tăng hay khách xin bớt."
description_en: "See what you really keep per item after platform fees, cost rises or discounts, and what to charge. Uses naota_tinh_gia_ban."
group: Bán hàng
---

# Đặt giá bán

Chủ shop hỏi giá thường vì đang lo một chuyện cụ thể. Tìm ra chuyện đó trước, rồi mới tính. Xong việc, chủ
shop phải có một con số để ghi lên món hàng và biết bán một món thì bỏ túi bao nhiêu.

## Khi nào dùng

- "Bán trên Shopee bị trừ phí hết lãi, giờ để giá bao nhiêu?"
- "Chỗ nhập vừa báo tăng giá, có phải tăng theo không?"
- "Khách lấy 10 cái xin bớt, bớt được tới đâu?"
- "Món này vốn từng này thì bán bao nhiêu?", hoặc gửi cả danh sách hàng cần giá.

## Cần có trong tay

**Giá vốn một món.** Gồm tiền nhập và những khoản tốn cho từng món như hộp, túi, tiền chở về. Lấy từ lời chủ
shop hoặc từ phần mềm bán hàng đã kết nối. Chưa có thì hỏi. Không đoán.

**Số tiền phải đủ số.** Chủ shop viết "85" hay "85k" thì hỏi lại cho chắc là 85.000 đồng, rồi gửi tool số
`85000`. Cả danh sách cùng viết một kiểu thì hỏi một lần cho cả danh sách.

**Mức lãi muốn giữ.** Đừng hỏi chủ shop về cách tính phần trăm. Xin họ một món đang bán mà họ thấy lãi vậy là
vừa: món đó nhập bao nhiêu, bán bao nhiêu. Lấy tiền lãi chia cho giá bán chưa VAT, đổi ra phần trăm, rồi gửi số đó
vào `bien_loi_nhuan` cho món mới. Món mẫu bán trên sàn thì trừ phí sàn trước khi chia.

Ví dụ: chủ shop nói "lãi 40%" và đưa món mẫu nhập 48.000, bán 80.000 đồng. Lãi 32.000, đúng 40% của giá bán. Món
mới vốn 57.000 thì gửi `bien_loi_nhuan` là 40, ra giá 95.000, lãi 38.000. Nếu phần trăm chủ shop nói lại khớp với
tiền lãi chia cho giá vốn thì gửi nó vào `ty_le_markup`; bán trên sàn
thì đổi nó ra tiền trên vốn món mới rồi làm theo mục Giữ đúng một số tiền. Không khớp bên nào thì đọc lại hai con số của món mẫu cho
chủ shop nghe và hỏi.

Shop mới, chưa có món mẫu, thì hỏi bằng tiền: "Bán được một món này, mình muốn bỏ túi bao nhiêu?" Có số tiền rồi thì
làm theo mục Giữ đúng một số tiền ở dưới.

**VAT.** Chỉ điền `vat` khi chủ shop cho biết mức thuế. Không biết thì để trống, nói là giá chưa tính VAT và
khuyên hỏi kế toán. Phí sàn, tiền ship, tiền quảng cáo không phải VAT, đừng điền vào đó.

## Tiền thật sự giữ lại

Tool chưa biết phí sàn, nên bán ở đâu cũng tính thêm bước này trước khi báo lãi:

1. Giá khách trả, chia cho (1 + VAT/100), ra giá chưa VAT. Không có VAT thì giữ nguyên.
2. Phí sàn = phần trăm phí nhân giá khách trả. Sàn tính phí trên số khác thì theo bảng đối soát của sàn. Bán qua
   Zalo, tại shop thì phí là 0.
3. Giá chưa VAT, trừ phí sàn, trừ giá vốn. Còn lại là tiền giữ được. Ra số âm là lỗ.

**Phần trăm phí để gửi tool.** Không có VAT thì là đúng phần trăm phí. Có VAT thì nhân nó với (1 + VAT/100), vì sàn
lấy phí trên cả phần thuế.

**Giữ đúng một số tiền.** Muốn mỗi món bỏ túi đúng một số tiền thì gửi `gia_von` là vốn cộng số tiền đó, gửi
`bien_loi_nhuan` là phần trăm phí để gửi tool (không qua sàn thì gửi 0). Giá ra đã đủ trả phí. Lần này câu tóm tắt của
tool coi tiền muốn giữ là vốn, nên đừng đọc câu đó cho chủ shop. Tính tiền giữ lại theo ba bước trên với vốn thật.

## Chuyện 1: sàn trừ phí

Phí sàn thường tính theo phần trăm giá bán. Giá càng cao thì phí càng nhiều, nên cộng phí vào vốn là thiếu.

1. Hỏi tổng phần trăm sàn đang trừ. Chủ shop xem trong bảng đối soát của sàn. Khoản trừ cố định trên mỗi đơn
   thì cộng vào giá vốn. Đơn có nhiều món thì hỏi chủ shop muốn chia khoản đó ra sao.
2. Lấy phần trăm phí để gửi tool cộng với phần trăm lãi muốn giữ, gửi tổng đó vào `bien_loi_nhuan`.
3. Số lãi tool trả về lúc này **còn lẫn phí sàn**. Tính lại tiền giữ được theo mục trên rồi mới báo.

Ví dụ: vốn cả hộp 85.000 đồng, sàn trừ 14%, muốn còn lãi 25%. Gửi `bien_loi_nhuan` là 39, ra giá 140.000 đồng.
Tool báo lãi 55.000. Sàn lấy 19.600. Chủ shop còn 35.400 đồng.

Tổng phí và lãi từ 100% trở lên thì không giá nào làm được. Nói thẳng và bàn hạ mức lãi.

## Chuyện 2: chỗ nhập tăng giá

Cho chủ shop xem ba con số để tự chọn, con nào cũng là tiền giữ lại sau phí và VAT:

- **Không tăng giá.** Tính tiền giữ lại ở giá đang bán, một lần với vốn cũ, một lần với vốn mới.
- **Tăng để giữ số tiền cũ.** Lấy tiền giữ lại với vốn cũ, làm theo mục Giữ đúng một số tiền với vốn mới. Không lấy giá
  cũ cộng thêm phần vốn tăng: giá cao hơn thì phí sàn cũng cao hơn, cộng vậy là hụt.
- **Tăng để giữ phần trăm cũ.** Lấy tiền giữ lại với vốn cũ chia cho giá chưa VAT, đổi ra phần trăm, rồi tính như
  Chuyện 1.

Ví dụ: vốn từ 95.000 lên 110.000 đồng, đang bán 160.000 trên sàn trừ 12%, không VAT.

| Cách làm | Giá bán | Phí sàn | Giữ lại |
|---|---|---|---|
| Lúc vốn còn 95.000 | 160.000 | 19.200 | 45.800 |
| Không tăng giá | 160.000 | 19.200 | 30.800 |
| Giữ số tiền cũ: gửi vốn 155.800, `bien_loi_nhuan` 12 | 178.000 | 21.360 | 46.640 |
| Giữ phần trăm cũ: 28,625% cộng phí 12% | 186.000 | 22.320 | 53.680 |

Hai giá mới giữ được nhỉnh hơn một chút vì đã làm tròn lên.

Hỏi thêm trong kho còn bao nhiêu hàng nhập giá cũ. Số hàng đó vẫn lãi như trước, nên có thể chưa cần tăng ngay.

## Chuyện 3: khách xin bớt

1. Tìm giá chạm đáy: gọi tool với `lam_tron` là 0 và `bien_loi_nhuan` là phần trăm phí để gửi tool. Không qua sàn thì
   gửi 0. Bán đúng giá đó là hòa vốn.
2. Tính tiền giữ lại ở giá khách xin, đủ ba bước: tách VAT, trừ phí sàn, trừ vốn. Tính cả ở giá đang bán để so. Phí
   sàn tính theo giá khách trả thật, nên bớt giá thì phí cũng giảm.
3. Nói ra điều chủ shop dễ quên: phải bán thêm mấy món mới bù được. Lấy tổng tiền giữ lại lúc chưa bớt chia cho tiền
   giữ lại một món sau khi bớt, rồi làm tròn lên. Sau khi bớt mà không còn đồng nào thì bán thêm bao nhiêu cũng không
   bù được.

Ví dụ: áo vốn 210.000, bán 320.000 đồng, khách xin bớt 10% còn 288.000, không VAT.

- Bán qua Zalo, không mất phí: giữ lại từ 110.000 xuống 78.000. Trước bán 10 áo, giờ phải bán 15 áo mới bằng.
- Bán trên sàn trừ 12%: giữ lại từ 71.600 xuống 43.440. Trước bán 10 áo, giờ phải bán 17 áo. Giá chạm đáy khoảng
  238.636.

Lãi còn mỏng thì gợi ý cách khác như tặng món nhỏ hoặc bớt khi mua nhiều. Quà tặng cũng tốn tiền, nhớ hỏi giá
vốn của quà rồi trừ vào lãi.

## Đọc kết quả của tool

- **Có `da_hieu`**: có số đọc được theo hai kiểu. Câu đầu tiên nói với chủ shop phải là số đó đã được hiểu
  thành bao nhiêu. Sai thì tính lại. Nói giá sau.
- **Bắt đầu bằng `ERROR:`**: tool không nhận số đó. Hỏi lại chủ shop bằng lời thường. Không tự sửa số rồi gửi
  lại.
- **`lai_moi_don_vi` âm, hoặc trừ phí sàn xong thành âm**: bán là lỗ. Nói lỗ bao nhiêu ngay cạnh giá. Chủ shop cố ý bán lỗ để xả hàng thì
  được, nhưng họ phải biết con số.
- Giá được làm tròn lên theo `lam_tron` (bỏ trống là 1.000 đồng), nên lãi thật thường nhỉnh hơn mức đã xin.
  Báo theo giá đã làm tròn, lấy `lai_moi_don_vi` rồi trừ phí sàn nếu có. Hàng giá vài nghìn thì hỏi có muốn tròn theo
  số nhỏ hơn không, ví dụ 100 đồng.

## Trả lời chủ shop

Kể theo đường đi của tiền: khách trả bao nhiêu, ai lấy bớt bao nhiêu, cuối cùng chủ shop giữ bao nhiêu. Chủ shop tự
cộng trừ lại được thì mới tin con số.

Ví dụ: "Túi vải ghi 140.000. Sàn lấy 19.600, vốn 85.000, mình giữ 35.400. Số này chưa trừ tiền quảng cáo."

Nhiều món thì vẫn kể như vậy cho từng món, nhưng chia theo việc chủ shop phải làm:

- **Ghi giá được luôn**: món đủ số và có lãi như ý.
- **Cần quyết**: món đang lỗ hoặc giữ lại ít hơn mức chủ shop muốn. Kèm giá phải bán để đạt mức đó.
- **Cần thêm số**: món thiếu vốn hoặc có số chưa đọc chắc. Hỏi gọn trong một câu cho cả nhóm.

Hai điều giữ cho đúng:

- Không tự nêu giá thị trường hay giá của shop khác. Chủ shop muốn so thì xin họ con số, hoặc lấy từ nguồn đã
  kết nối và nói rõ nguồn.
- Tool chỉ tính. Giá trên sàn và trong phần mềm bán hàng vẫn như cũ, đừng nói là đã đổi.
