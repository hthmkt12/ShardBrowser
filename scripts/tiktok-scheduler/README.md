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

Khi publish thật, driver đếm số bài mang cùng caption trong TikTok Studio Content **trước** khi đăng và chỉ ghi thành công nếu số đó tăng lên — `clicked` từ công cụ không tự nó chứng minh bài đã lên. Cột Ghi chú theo định dạng GemLogin: `Đăng vào lúc: DD-MM-YYYY-HH:mm:ss` hoặc `Đặt lịch thành công vào lúc: …`.

## Sheet

`schedule.csv` là mẫu; `.xlsx` cần openpyxl. Trên máy này đã cài trong `vendor/`; nếu thiếu:

```bash
python3 -m pip install --target vendor openpyxl
```

Các cột:

`Profile, Ngày, Giờ, Nội dung, Link video, Đặt lịch, Người có thể xem, Cho phép bình luận, Trạng thái, Ghi chú`

- `Ngày` = `dd/MM/yyyy`, `Giờ` = `HH:mm`. Dòng có `Trạng thái` khác `Chưa đăng` bị bỏ qua.
- `--force` bỏ qua điều kiện tới giờ.
- `Profile` là tên profile ShardBrowser; `--profile` ghi đè tên này cho mọi dòng. Script tạo profile mới nếu chưa có; **đăng nhập TikTok bằng tay một lần** trong cửa sổ profile đó để dùng lại cookies.

## Giới hạn hiện tại

- Publish/`save_row` chỉ xảy ra khi có cả `--post` và `--confirm-selectors`; và chỉ khi sheet không còn trỏ `sample.mp4`.
- Dry-run vẫn thao tác trên trang (quyền xem, bình luận, form lịch) nhưng **không bấm nút Đăng**.
- Không bind proxy từ script: tạo profile có proxy trong launcher rồi điền tên vào cột `Profile`.
- `due()` chặn dòng có giờ tương lai nếu không dùng `--force` — kể cả khi `Đặt lịch=x`.
- Giá trị visibility/comment không được kiểm tra sau khi click; hãy nhìn lại trang trước `--confirm-selectors`.

Logic gốc và phương án ánh xạ: `~/.orca/bots/lead-dev-shardbrowser/memory/tiktok-gemlogin-rewrite.md`.

## Kết quả xác minh sau khi bấm Đăng

Chỉ báo thành công khi Content của đúng profile đã tải, có link bài với caption khớp toàn bộ và số bài khớp tăng so với baseline đọc trước upload. Không đếm caption xuất hiện trong phần văn bản khác. Không đọc được baseline (kể cả Content chưa có card để xác nhận đã tải) thì dừng trước upload/publish; không tự coi là 0.

Khi đếm link Content, chấp nhận caption nguyên văn hoặc dạng hiển thị thay mỗi LF bằng đúng một dấu cách, áp dụng giống nhau cho baseline và sau đăng. Không gộp khoảng trắng khác, đổi chữ/dấu/hashtag hay khớp một phần; không chứng minh LF được lưu nguyên trong bài. Gate caption ở editor trước đăng không đổi.

Sau khi thử bấm Đăng, lỗi quan sát, hết phiên, không thấy bài mới hoặc số bài không tăng được báo `Chưa xác minh`. Đây là yêu cầu kiểm tra Content thủ công; không tự đăng lại. `Đăng thất bại` vẫn dùng cho lỗi trước publish hoặc khi xác nhận không có nút để bấm. Không có thay đổi các gate publish.

Regression checks: `python3 -m unittest discover -s scripts/tiktok-scheduler/tests -v` (chạy từ root repository; cần Python và Node có sẵn, không gọi browser/publish).

Verifier quan sát tối đa 45 giây theo đồng hồ monotonic sau publish, mở lại Content giữa các lần đọc và nghỉ tối đa 3 giây khi số bài khớp chưa tăng. Deadline chung áp dụng cho chờ phản hồi MCP, kể cả navigation/readiness/evaluate; lỗi hoặc hết hạn vẫn là `Chưa xác minh`, không bấm Đăng lại. Đây là ngân sách thực dụng, không bảo đảm TikTok sẽ hiển thị bài trong 45 giây. Lệnh browser đã gửi có thể còn kết thúc phía MCP sau khi client hết hạn; không dùng phản hồi trễ để tuyên bố thành công.
