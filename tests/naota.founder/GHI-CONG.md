# Test cho bốn công cụ của gói naota.founder

Bốn công cụ Python trong gói (`unit_economics.py`, `van_westendorp.py`, `panel.py`, `compile.py`) do
**Jake Schincariol** viết, thuộc dự án founder-skill, giấy phép **MIT**. Gói phát chúng đúng như bản gốc.
Toàn văn giấy phép: `packs/naota.founder/docs/LICENSE.txt`. Nguồn: `packs/naota.founder/docs/NGUON.md`.

Các test trong thư mục này là của NAOTA. Chúng không sửa và không chép mã của tác giả: chỉ chạy công cụ
bằng dòng lệnh rồi so kết quả.

Vì sao phải test đồ của người khác: skill bảo AI chạy các công cụ này rồi đọc con số cho một người sắp bỏ tiền
tiết kiệm ra kinh doanh. Một lần cập nhật gói mà làm lệch con số thì phải có đèn đỏ.

Số liệu trong test là số chúng tôi tự đặt cho một quán trà nhỏ làm ví dụ. Đáp số hoặc tính tay được từ đề bài,
hoặc là tính chất phải đúng với mọi đề bài.

Chạy riêng từng tệp, không cần mạng, không cần NAOTA:

    python tests/naota.founder/test_tien_lai.py
