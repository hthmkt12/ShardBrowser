# TikTok scheduler driver (thay cho file .gemlogin)

Chạy trên launcher ShardBrowser hiện tại qua MCP. Không cần build Rust.

## Chạy

```bash
cd scripts/tiktok-scheduler
python3 tiktok_schedule.py --sheet schedule.csv --force
```

Mặc định là **dry-run**: mở profile, vào TikTok Studio, upload video, điền caption, áp quyền xem/comment, điền form lên lịch nếu cần, rồi **không bấm Đăng**. Log in ra terminal.

`--plan` in ra từng dòng sẽ xử lý mà không mở browser — dùng để duyệt lịch trước.

Publish cần **cả hai** flag: `--post --confirm-selectors`. Flag thứ hai là xác nhận bạn đã kiểm tra selector trên trang đã đăng nhập (xem `publish-plan.md` mục 5). Thiếu một trong hai thì không click, không ghi sheet. Script cũng từ chối publish nếu sheet còn trỏ tới `sample.mp4`.

Khi publish thật, cột Ghi chú được ghi theo định dạng GemLogin: `Đăng vào lúc: DD-MM-YYYY-HH:mm:ss` hoặc `Đặt lịch thành công vào lúc: …`.

## Sheet

`schedule.csv` là mẫu; `.xlsx` cần openpyxl. Trên máy này đã cài trong `vendor/`; nếu thiếu:

```bash
python3 -m pip install --target vendor openpyxl
```

Các cột:

`Profile, Ngày, Giờ, Nội dung, Link video, Đặt lịch, Người có thể xem, Cho phép bình luận, Trạng thái, Ghi chú`

- `Ngày` = `dd/MM/yyyy`, `Giờ` = `HH:mm`. Dòng có `Trạng thái` khác `Chưa đăng` bị bỏ qua.
- `--force` bỏ qua điều kiện tới giờ.
- `Profile` là tên profile ShardBrowser. Script tạo profile mới nếu chưa có; **đăng nhập TikTok bằng tay một lần** trong cửa sổ profile đó để dùng lại cookies.

## Giới hạn hiện tại

- Chưa bấm nút Đăng/Lên lịch — cố tình để dry-run trước.
- Chưa xử lý quyền xem, bình luận, thời gian đặt lịch, và ghi ngược vào sheet khi chưa `--post`.
- Chưa bind proxy. Khi có provider, tạo profile có proxy rồi điền tên vào cột `Profile`.

Logic gốc và phương án ánh xạ: `~/.orca/bots/lead-dev-shardbrowser/memory/tiktok-gemlogin-rewrite.md`.
