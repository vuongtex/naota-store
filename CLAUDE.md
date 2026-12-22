# Naota Store: quy ước cho phiên Claude Code

Repo này chứa các gói cài thêm cho NAOTA. Gói có mã sẽ chạy Python thật trong máy chủ của người dùng, và `README.md`
hứa rằng người phát hành kho đọc mã của mọi gói trước khi trộn. Vì vậy: mở Pull Request rồi báo chủ kho duyệt, chỉ tự
trộn khi chủ kho bảo.

Đọc `CONTRIBUTING.md` trước khi sửa một gói. Những luật hay bị quên:

- **Tính năng Zalo mới đi vào plugin `zalo-extras` của gói `naota.zalo`, không tạo plugin mới** (chủ kho chốt
  08/11/2026). Cách thêm tool xem mục "Tính năng Zalo mới" trong `CONTRIBUTING.md`. Test
  `tests/naota.zalo/test_zalo_extras.py` sẽ đỏ nếu có thêm thư mục plugin thứ hai.
- Ra bản mới: `python tools/ra-ban.py <id> [<id> ...]` tự tăng số bản (cả `plugin.yaml` đi cùng số), đóng zip mới
  (giữ zip cũ), sửa mục trong `index.json`. Thêm `--thu` để xem trước, `--lech` để lấy mọi gói có zip đã cũ. Xong thì
  chạy `python tools/kiem-tra.py`.
- Gói có mã thì chạy test của nó trên một bản NAOTA: `NAOTA_OS_DIR=../naota python tests/<id>/test_*.py`. Test của
  chính các công cụ kho nằm ở `tests/tools/` và không cần NAOTA.
- Không dùng ký tự gạch ngang dài (em dash) ở bất kỳ tệp nào.
