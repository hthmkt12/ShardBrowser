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

## Caption, quyền xem và đăng ngay

Lệnh chuẩn luôn thay toàn bộ caption hiện tại bằng nguyên văn ô `Nội dung`, chủ động chọn **Public / Mọi người** và **immediate / Bây giờ**; không kế thừa quyền xem hoặc lịch của draft trước. PLAN ONLY in đầy đủ ba giá trị này mà không mở browser. Không có thêm cột hay flag cho quyền xem/lịch.

Caption phải là chuỗi không trống; giữ nguyên khoảng trắng, Unicode, emoji, hashtag và xuống dòng LF. Ký tự điều khiển khác LF (kể cả CR/tab) và surrogate không hợp lệ bị từ chối trước khi mở profile. Với CSV nhiều dòng, đặt ô caption trong dấu ngoặc kép theo chuẩn CSV. Không cắt caption để vừa giới hạn TikTok: nếu editor giữ thiếu hoặc đổi nội dung, lệnh dừng và yêu cầu kiểm tra sheet/editor.

Driver chèn toàn bộ caption bằng một sự kiện `browser_insert_text` (`keyboard.insertText`) thay vì gõ từng ký tự: một lần input duy nhất nên re-render của Draft.js không thể nhảy con trỏ giữa chuỗi (nguyên nhân làm caption dài bị xoay, rụng dấu và mất đuôi). Vẫn click vào editor, Control+A, Backspace, rồi Tab blur, chờ 500 ms và so sánh `innerText` đọc lại đúng nguyên văn. Không chuẩn hóa, không cắt, không substring và không tự thử lại caption khi không khớp.

Sau khi điền, driver rời editor bằng Tab và đọc lại `innerText` thực tế. Sau **marker Replace/Thay thế của lần upload hiện tại** và nút Đăng sẵn sàng, driver kiểm tra caption khớp toàn bộ, nhãn Mọi người và trạng thái radio Bây giờ được chọn / Lên lịch bỏ chọn hai lần cách nhau 500 ms. Nút Đăng enabled chỉ là kiểm tra form cuối, không chứng minh file mới đã sẵn sàng; không có fallback từ marker sang nút Đăng. Không đọc được marker, không khớp hoặc lỗi MCP/tool đều dừng trước `click_publish`. Selector `--upload-done-selector` vẫn là hard gate: marker tùy chọn phải hiện diện, nếu không thì dừng. `--run` dùng cùng chuẩn bị và kiểm tra này rồi dừng, không đăng. Lỗi trước click vẫn là `Đăng thất bại` hoặc `Chưa đăng`, không phải `Chưa xác minh` sau click.

## Giới hạn upload

GemLogin có cạnh fallback `alvmy3v → o8trikq` không giới hạn số lần thử (tryCount cực lớn). Python cap lại bằng `--max-upload-attempts` (1..10, mặc định 3). Upload thất bại → dừng, không publish. Marker mặc định yêu cầu cùng một button có `span[data-icon="ArrowRepeat"]` và toàn bộ text sau chuẩn hóa khoảng trắng là `Replace` hoặc `Thay thế`, kể cả khi nhãn nằm trong phần tử con. Button phải hiển thị; không xác nhận được thì dừng, không publish. Lỗi MCP/transport/protocol không bị coi là marker vắng và không được thử đường khác.

Khi `browser_set_files` báo lỗi (timeout 15 s của `setInputFiles`), driver đọc trạng thái trang đúng một lần qua `browser_evaluate`, không đổi `TIMEOUT`, không navigate. Nếu thấy tên file cần upload cùng dấu hiệu đang tải/đã xong (tiến độ > 0 hoặc marker/editor có mặt trong khi input đã bị tiêu thụ) thì tiếp tục chính upload đó, tuyệt đối không gọi lại `browser_set_files`. Trạng thái mơ hồ (lỗi tool, JSON không đọc được, input mất mà không có marker/tiến độ/tên file) thì dừng ngay. Chỉ trạng thái "chưa upload, input còn, không có tên file/tiến độ/marker" mới dùng lại vòng thử có giới hạn. Marker upload hiện tại vẫn là gate bắt buộc trước khi đăng; không khẳng định danh tính media khác ngoài việc khớp tên file.

Probe chỉ đọc ngày 10/12/2026 quan sát file vừa chọn tăng tiến độ đến `Đã tải lên`, rồi xuất hiện button `Thay thế` có icon ArrowRepeat; XPath cũ chỉ nhận `Replace` nên dừng an toàn. Selector mặc định hiện nhận cả hai nhãn này. Bằng chứng probe xác nhận control tiếng Việt, chưa chứng nhận một dry-run hoàn chỉnh với selector đã sửa. Kết quả dry-run trước đây dùng fallback không chứng nhận readiness cho phiên bản này. Chỉ dùng selector override sau khi đã chứng minh đó là tín hiệu của file vừa upload; không dùng editor, preview cũ hoặc nút Đăng làm override.

## Selector cần kiểm tra live trước khi `--post`

1. `//button[@role="button" and contains(@class, "upload-stage-btn")]` (`alvmy3v`) — gemlogin target là **button**, driver target `input[type=file]`. Xem lại `input` có sẵn hay phải click button trước.
2. `//span[contains(@class, "TUXText--weight-medium") ...]` (`tn6f5tr`) — quá chung, không dùng làm gate; thay bằng marker Replace/caption.
3. `//button[.//span[@data-icon="ArrowRepeat"] and (normalize-space(.)="Replace" or normalize-space(.)="Thay thế")]` (`5vj4zpl`) — nhận nhãn tiếng Anh/Việt; locale khác cần `--upload-done-selector` đã kiểm chứng.
4. CAPTION `//div[contains(@class, "public-DraftEditor-content") and @contenteditable='true']` (`5e31gvn`).
5. `//button[@data-e2e="post_video_button"]` (`3l42gkl`) — chỉ dùng để kiểm tra form cuối sau marker upload hiện tại; enabled Đăng không phải upload-readiness marker và không được dùng làm fallback.
6. `input[type=file]` — xác nhận `browser_set_files` hoạt động khi input ẩn.
7. Login gate `!location.pathname.includes('/login')` sau khi navigate tới `.../upload?from=webapp`.

Ánh xạ node → MCP: handoff `plans/orchestrate-inputs/scout-gemlogin-upload.md`.

## Kết quả xác minh sau khi bấm Đăng

Chỉ báo thành công khi Content của đúng profile đã tải, có link bài với caption khớp toàn bộ và số bài khớp tăng so với baseline đọc trước upload. Không đếm caption xuất hiện trong phần văn bản khác. Không đọc được baseline (kể cả Content chưa có card để xác nhận đã tải) thì dừng trước upload/publish; không tự coi là 0.

Khi đếm link Content, shared verifier chấp nhận caption nguyên văn hoặc dạng thay mỗi LF bằng đúng một dấu cách, ở cả baseline lẫn sau đăng. Đây là cách Content hiển thị caption, không chứng minh LF được lưu nguyên trong bài. Các khoảng trắng khác, chữ, dấu và hashtag vẫn phải khớp toàn bộ; gate đọc lại caption tại editor trước đăng vẫn khớp nguyên văn. Xem [hợp đồng verifier dùng chung](../tiktok-scheduler/README.md#kết-quả-xác-minh-sau-khi-bấm-đăng).

Sau khi thử bấm Đăng, lỗi quan sát, hết phiên, không thấy bài mới hoặc số bài không tăng được báo `Chưa xác minh`. Đây là yêu cầu kiểm tra Content thủ công; không tự đăng lại. `Đăng thất bại` vẫn dùng cho lỗi trước publish hoặc khi xác nhận không có nút để bấm. Không có thay đổi các gate publish.

Video local chỉ được xoá khi xác minh thành công; `Chưa xác minh` luôn giữ video. Driver không ghi trạng thái vào sheet, nên phải kiểm tra Content trước khi tự chạy lại cùng dòng.

Nếu đã xác minh đăng nhưng xoá video local bị lỗi, kết quả vẫn là `Đăng thành công`; log yêu cầu dọn file thủ công.

Verifier quan sát tối đa 45 giây theo đồng hồ monotonic sau publish, mở lại Content giữa các lần đọc và nghỉ tối đa 3 giây khi số bài khớp chưa tăng. Deadline chung áp dụng cho chờ phản hồi MCP, kể cả navigation/readiness/evaluate; lỗi hoặc hết hạn vẫn là `Chưa xác minh`, không bấm Đăng lại. Đây là ngân sách thực dụng, không bảo đảm TikTok sẽ hiển thị bài trong 45 giây. Lệnh browser đã gửi có thể còn kết thúc phía MCP sau khi client hết hạn; không dùng phản hồi trễ để tuyên bố thành công.

## Kiểm thử offline

Chạy `python3 scripts/tiktok-upload-simple/tests/test_form_checks.py` từ root repo. Các test XPath dùng `lxml` trong môi trường kiểm thử để thực thi selector trên DOM fixture; driver không cần dependency này. Test không mở browser hoặc đăng bài.
