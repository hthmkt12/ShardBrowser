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
