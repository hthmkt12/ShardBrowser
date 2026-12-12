# ShardBrowser driver cho GemLogin "Upload + đặt lịch + giỏ hàng + nhạc"

Port tối thiểu của `tiktok-upload-video-gio-hang-chon-nhac-cai-gio-dang.gemlogin`
(110 nodes). Dùng MCP có sẵn; **không** Google Sheets ID, JSON cache, serial
number hay credential. Chỉ đọc/ghi file CSV/XLSX local 8 cột.

```bash
python3 driver.py --sheet sample.csv                          # PLAN ONLY
python3 driver.py --sheet sample.csv --run                    # dry-run, không bấm Đăng
python3 driver.py --sheet sample.csv --run --post --confirm-selectors
python3 driver.py --sheet sample.csv --row 2 --with-music --with-cart --run
```

## Safety ladder

| Flags | Hành vi |
|---|---|
| `(none)` | **PLAN ONLY** — không khởi tạo MCP, không mở browser, không upload, không ghi sheet. In kế hoạch từng dòng. |
| `--run` | Mở profile, kiểm tra login, upload (có giới hạn attempts), `browser_fill` caption, kiểm tra marker tải xong, điền form lịch; **dừng trước nút Đăng**. |
| `--run --post --confirm-selectors` | Thêm click publish (strict) + xác minh Content manager; chỉ lúc này mới ghi `OK` / `Lỗi time` / `Chưa xác minh` vào cột `Trạng thái`. |

- `--post` hoặc `--confirm-selectors` thiếu một trong hai → reject ngay (`SystemExit`).
- `--post` / `--confirm-selectors` mà không có `--run` → reject.
- `--limit` mặc định `2` (= `Limit_Upload_Video`), clamp `1..50`; `--row` chọn đúng 1 dòng.
- Dòng đã có `OK`, `Lỗi time` hoặc `Chưa xác minh` bị bỏ qua (khớp `hojie9n`).
- `--with-music` / `--with-cart` **mặc định TẮT**; bật riêng từng tính năng, tối đa
  `--max-opt-attempts` lần (mặc định 3). Music: `yes`/`random`/`Ngẫu nhiên` → random
  "Use"; `No`/trống → bỏ qua; chuỗi khác → tìm bài và lấy kết quả đầu. Cart: `No`/trống
  → bỏ qua; ngược lại tìm sản phẩm. Thất bại → raise, hard stop, không publish.
- Mọi `throwError=false` (upload, music, cart, schedule, login) là hard stop:
  không xác nhận được thì không publish. Mọi `setTimeout`/`NextBlock` thành
  `browser_wait` + vòng lặp có hạn + return. Self-loop `2lhw7dy` được cap.
- `Lỗi time` = ngày/giờ không hợp lệ hoặc vượt quá 30 ngày (dùng `plan_publish`
  của scheduler thay cho error-text `4wlrojx`). `Giờ_phút = No` → đăng ngay, `OK`.

## Columns

`Profile,Nội dung,Tên video,Thêm nhạc,ID sản phẩm,Ngày_tháng_năm,Giờ_phút,Trạng thái`

`Tên video` là tên file (tự nối `.mp4`), resolve theo `--folder-video` hoặc thư mục sheet.
`Ngày_tháng_năm` = `dd-mm-yyyy`, `Giờ_phút` = `HH:MM`.

## Selector checklist — verify live trước khi bật (`scout.md` §5)

1. **Login gate**: sau navigate + `browser_wait(3000)`, `!location.pathname.includes('/login')`; không dùng `networkidle`.
2. **Upload**: `//input[@accept="video/*"]` hay phải click `upload-stage-btn` trước? `browser_set_files` có thấy input ẩn? Marker "Replace" sau khi xử lý?
3. **Caption**: `DraftEditor-editorContainer` hay `public-DraftEditor-content[@contenteditable='true']`; `browser_fill` có clear editor không?
4. **Music** (`--with-music`): `.edit-video-btn button`, `.search-bar-input`, `.music-card-container` + `.TUXButton .TUXButton-label` chứa `Use`, `.audio-name`, `editor_save_button`; hover có hiện "Use" không?
5. **Cart** (`--with-cart`): `anchor-tag-container button`, primary `TUXButton`, Search-products input, `product-search-icon`, `//tr//input[@type='radio']`, modal footer `[2]`, `Add`/`Thêm`, tab-bar `last()`.
6. **Schedule**: class `Radio__innerCircle`, nút "Allow", `TUXTextInputCore-input` index 0 = giờ / 1 = ngày, `.tiktok-timepicker-left/right`, `.month-title`/`.year-title`/`.arrow svg`, `.day.valid`, text lỗi `Schedule at least 15 minutes in advance` (locale).
7. **Publish proof**: `post_video_button` enabled + count caption trong Content manager + URL `tiktokstudio/content`.
8. **Write-back**: `save_status` đúng trên CSV và XLSX; không dùng cloud token.

Chưa verify live. Không publish, không commit trong lần implement này.

## Kết quả xác minh sau khi bấm Đăng

Chỉ báo thành công khi Content của đúng profile đã tải, có link bài với caption khớp toàn bộ và số bài khớp tăng so với baseline đọc trước upload. Không đếm caption xuất hiện trong phần văn bản khác. Không đọc được baseline (kể cả Content chưa có card để xác nhận đã tải) thì dừng trước upload/publish; không tự coi là 0.

Shared verifier đếm caption nguyên văn hoặc dạng hiển thị thay mỗi LF bằng đúng một dấu cách, áp dụng cùng quy tắc trước/sau đăng. Không chuẩn hóa khoảng trắng khác hay chấp nhận khớp một phần. Xem [hợp đồng verifier dùng chung](../tiktok-scheduler/README.md#kết-quả-xác-minh-sau-khi-bấm-đăng).

Sau khi thử bấm Đăng, lỗi quan sát, hết phiên, không thấy bài mới hoặc số bài không tăng được báo `Chưa xác minh`. Đây là yêu cầu kiểm tra Content thủ công; không tự đăng lại. `Đăng thất bại` vẫn dùng cho lỗi trước publish hoặc khi xác nhận không có nút để bấm. Không có thay đổi các gate publish.

`Chưa xác minh` được ghi vào sheet và bỏ qua ở lần chạy sau, kể cả chọn `--row`. Chỉ sửa trạng thái sau khi đã kiểm tra Content, tránh tái đăng bài chưa rõ kết quả.

Verifier quan sát tối đa 45 giây theo đồng hồ monotonic sau publish, mở lại Content giữa các lần đọc và nghỉ tối đa 3 giây khi số bài khớp chưa tăng. Deadline chung áp dụng cho chờ phản hồi MCP, kể cả navigation/readiness/evaluate; lỗi hoặc hết hạn vẫn là `Chưa xác minh`, không bấm Đăng lại. Đây là ngân sách thực dụng, không bảo đảm TikTok sẽ hiển thị bài trong 45 giây. Lệnh browser đã gửi có thể còn kết thúc phía MCP sau khi client hết hạn; không dùng phản hồi trễ để tuyên bố thành công.
