# Test cho gói naota.claude-seo

Các skill và script trong gói do **AgriciDaniel** viết (dự án claude-seo), giấy phép **MIT**. Toàn văn giấy phép và
nguồn nằm trong `packs/naota.claude-seo/docs/`.

Test ở đây là của NAOTA. Nó không sửa và không chép script của tác giả. Nó chỉ làm đúng việc một khách sẽ làm:
lấy câu lệnh in trong skill, chạy y nguyên, và xem có tới được trình khởi chạy của tác giả không.

Vì sao cần: tác giả viết cho Claude Code, nơi có sẵn thư mục plugin. NAOTA cài skill vào `<bộ não>/skills/<tên>/`,
tệp không có quyền chạy, đường dẫn bộ não có thể có dấu cách. Chỉ cần một câu lệnh trỏ sai là skill hỏng mà
không ai thấy.

    python tests/naota.claude-seo/test_lenh_trong_skill.py

Cần `bash` và Python 3.11 tới 3.14. Lệnh chỉ được chạy với `--help`: không dựng môi trường, không gọi mạng.
