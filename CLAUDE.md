# Làm việc trong kho naota-store

Kho này chứa các gói mà khách NAOTA bấm Cài. Gói mới tới máy khách mà không cần NAOTA ra bản, nên sai ở đây là sai ngay trên máy khách.

## Điều phải nhớ trước khi sửa

- **Gói có thể chạy Python ngay trong máy chủ của khách.** README công khai hứa rằng người phát hành đọc hết mã trước khi gộp. Vì vậy mọi thay đổi đi qua pull request, và chỉ chủ kho mới cho gộp.
- **Việc của bạn dừng ở nhánh.** Commit mọi thứ lên một nhánh riêng rồi mở pull request. Một người đọc và duyệt thì mới vào `main`. Không tự gộp, không đẩy thẳng lên `main`.
- **Luật đầy đủ nằm ở `CONTRIBUTING.md`.** Đọc nó trước khi thêm hay sửa gói.
- **Không dùng dấu gạch ngang dài (em dash, U+2014)** ở bất cứ chỗ nào chúng ta viết: mã, chú thích, tài liệu, chữ trên thẻ gói. Dùng dấu phẩy, dấu hai chấm hoặc gạch nối "-".

## Chữ của tác giả khác

- Gói nào có `docs/NGUON.md` là gói mang skill, agent của tác giả khác. Không sửa tay chữ của tác giả trong các gói đó, không sửa tệp giấy phép, không bỏ dòng ghi công.
- Không sửa tay những gì đồng bộ qua `theo-goc/`. Muốn đổi thì sửa cấu hình trong `theo-goc/` rồi để công cụ dựng lại.
- Không chép gì từ một kho gói khác vào đây. Chữ và mã của chúng ta thì tự viết; đồ của tác giả khác thì lấy từ chính kho công khai của tác giả, kèm giấy phép.

## Zalo

Tính năng Zalo mới thì thêm vào plugin `zalo-extras` của gói `naota.zalo`, không mở plugin Zalo thứ hai. Chủ kho quyết định việc này ngày 08/11/2026, và test của gói đó canh giữ nó.

## Công cụ

Các công cụ trong `tools/` là những mô-đun phẳng: mỗi tệp một việc, nằm cùng một thư mục, gọi nhau bằng `import` thẳng tên tệp. Không có thư mục con, không cần cài đặt.

Ra bản một hay nhiều gói:

    python tools/ra-ban.py <id> [<id>...]

- Chạy lệnh này bằng **Python 3.14**. Tệp nén làm bằng bản Python khác có thể khác từng byte, và mã băm ghi trong kho sẽ lệch.
- Lệnh tự tăng số bản ở mọi chỗ, dựng tệp zip, giữ lại các zip cũ và cập nhật danh mục.
- `--thu`: chỉ cho xem sẽ làm gì, không ghi gì.
- `--lech`: tự chọn những gói có zip đang cũ hơn thư mục gói.

Ra bản xong thì soát cả kho:

    python tools/kiem-tra.py

## Test

- Gói có mã thì được test trên một bản NAOTA thật. Đặt biến `NAOTA_OS_DIR` trỏ tới bản NAOTA đó rồi chạy từng tệp `tests/<id gói>/test_*.py`.
- Test của chính các công cụ kho nằm ở `tests/tools/` và không cần NAOTA.
- Mỗi tệp test chạy riêng được bằng `python <tệp>`, thoát mã khác 0 khi có lỗi.
- Trên GitHub, `.github/workflows/kiem-tra.yml` chạy cả hai nhóm. Pull request từ bản sao của người ngoài không có khoá để tải NAOTA, nên nhóm cần NAOTA được bỏ qua kèm một dòng thông báo.
