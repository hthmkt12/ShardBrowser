# Facebook warm-up driver

Dùng chung MCP server `shardx` với driver TikTok; không cần build Rust.

## Chạy

```bash
cd scripts/facebook-warmup
python3 warmup.py                         # chỉ in kế hoạch
python3 warmup.py --run --scrolls 4
python3 warmup.py --run --urls pages.txt  # mỗi dòng một URL trang/nhóm cần thăm
```

Mặc định **không thao tác**. `--run` mới mở profile, vào Facebook, đợi, cuộn feed và thăm các URL (nếu có). Không like, comment, follow hay đăng bài.

## Điều kiện

- Profile `fb-auto` đã được tạo; **đăng nhập Facebook bằng tay một lần** trong cửa sổ profile đó.
- Nếu chưa đăng nhập, script dừng và báo — không tự nhập password.
- Không dùng proxy (bạn đã chọn dừng ở một tài khoản). Muốn thêm tài khoản thì tạo profile có proxy rồi `--profile <tên>`.

## Mở rộng có chủ đích

Muốn thêm like/comment/follow, cần selector ổn định và quyết định riêng — phần đó cố tình không nằm trong bản tối giản này.
