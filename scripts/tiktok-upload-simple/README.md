# TikTok upload driver tối giản (20-node GemLogin bulk immediate-post)

Driver MCP tối giản cho file `dang-video-tiktok-tool-dang-video-tiktok-tren-trinh-duyet.gemlogin` (20 nodes, bulk đăng ngay). Chạy trên launcher ShardBrowser qua `mcp_client.py`; không build Rust, không dùng GemLogin.

## Thứ tự an toàn

| Lệnh | Hành động |
|---|---|
| `python3 upload.py --sheet sample-upload.csv` | **PLAN ONLY** — đọc sheet, in kế hoạch, KHÔNG gọi MCP/browser |
| `python3 upload.py --sheet sample-upload.csv --run` | mở profile, vào trang upload, set file, điền caption, **DỪNG trước nút Đăng** |
| `python3 upload.py --sheet sample-upload.csv --run --post --confirm-selectors` | mới bấm Đăng, rồi verify qua Content manager |

Thiếu một trong hai flag publish thì tuyệt đối không click. Mặc định không xoá video local; chỉ xoá khi thêm `--delete-after-publish` **và** bài đã được xác nhận đăng. Không có like/comment/follow; không có secret trong mã (token được mint lúc chạy từ settings của launcher).

## Sheet

Một dòng dữ liệu = một video + một caption. Cột: `Profile,Nội dung,Link video`. Chọn dòng bằng `--row` (1-based, mặc định 1). `Link video` tương đối được resolve theo thư mục chứa sheet. `.xlsx` cần `openpyxl` (đặt trong `vendor/` nếu thiếu).

Profile ShardBrowser là persistent: tạo mới nếu chưa có, **đăng nhập TikTok bằng tay một lần** trong cửa sổ profile đó.

## Giới hạn upload

GemLogin có cạnh fallback `alvmy3v → o8trikq` không giới hạn số lần thử (tryCount cực lớn). Python cap lại bằng `--max-upload-attempts` (1..10, mặc định 3). Upload thất bại → dừng, không publish. Marker "Replace" (`5vj4zpl`) có `throwError:false` trong GemLogin; ở đây không xác nhận được thì cũng dừng, không publish.

## Selector cần kiểm tra live trước khi `--post`

1. `//button[@role="button" and contains(@class, "upload-stage-btn")]` (`alvmy3v`) — gemlogin target là **button**, driver target `input[type=file]`. Xem lại `input` có sẵn hay phải click button trước.
2. `//span[contains(@class, "TUXText--weight-medium") ...]` (`tn6f5tr`) — quá chung, không dùng làm gate; thay bằng marker Replace/caption.
3. `//button[.//span[@data-icon="ArrowRepeat"] and .//div[contains(text(), "Replace")]]` (`5vj4zpl`) — nhạy locale; override bằng `--upload-done-selector`.
4. CAPTION `//div[contains(@class, "public-DraftEditor-content") and @contenteditable='true']` (`5e31gvn`).
5. `//button[@data-e2e="post_video_button"]` (`3l42gkl`) — bản driver dùng XPath chặt hơn (kiểm tra `aria-disabled`/`data-loading`); xác nhận nút không bị disabled.
6. `input[type=file]` — xác nhận `browser_set_files` hoạt động khi input ẩn.
7. Login gate `!location.pathname.includes('/login')` sau khi navigate tới `.../upload?from=webapp`.

Ánh xạ node → MCP: handoff `plans/orchestrate-inputs/scout-gemlogin-upload.md`.

## Kết quả xác minh sau khi bấm Đăng

Chỉ báo thành công khi Content của đúng profile đã tải, có link bài với caption khớp toàn bộ và số bài khớp tăng so với baseline đọc trước upload. Không đếm caption xuất hiện trong phần văn bản khác. Không đọc được baseline (kể cả Content chưa có card để xác nhận đã tải) thì dừng trước upload/publish; không tự coi là 0.

Sau khi thử bấm Đăng, lỗi quan sát, hết phiên, không thấy bài mới hoặc số bài không tăng được báo `Chưa xác minh`. Đây là yêu cầu kiểm tra Content thủ công; không tự đăng lại. `Đăng thất bại` vẫn dùng cho lỗi trước publish hoặc khi xác nhận không có nút để bấm. Không có thay đổi các gate publish.

Video local chỉ được xoá khi xác minh thành công; `Chưa xác minh` luôn giữ video. Driver không ghi trạng thái vào sheet, nên phải kiểm tra Content trước khi tự chạy lại cùng dòng.

Nếu đã xác minh đăng nhưng xoá video local bị lỗi, kết quả vẫn là `Đăng thành công`; log yêu cầu dọn file thủ công.

Verifier quan sát tối đa 45 giây theo đồng hồ monotonic sau publish, mở lại Content giữa các lần đọc và nghỉ tối đa 3 giây khi số bài khớp chưa tăng. Deadline chung áp dụng cho chờ phản hồi MCP, kể cả navigation/readiness/evaluate; lỗi hoặc hết hạn vẫn là `Chưa xác minh`, không bấm Đăng lại. Đây là ngân sách thực dụng, không bảo đảm TikTok sẽ hiển thị bài trong 45 giây. Lệnh browser đã gửi có thể còn kết thúc phía MCP sau khi client hết hạn; không dùng phản hồi trễ để tuyên bố thành công.
