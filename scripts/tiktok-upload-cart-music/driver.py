#!/usr/bin/env python3
"""Minimal MCP driver for the 110-node GemLogin upload/cart/music workflow.

Safety ladder:
  (no flags)                        PLAN ONLY — no MCP/browser call at all
  --run                             open profile, upload, caption, schedule form; STOP before publish
  --run --post --confirm-selectors  also publish and verify via Content manager

Music/cart are OPT-IN (--with-music / --with-cart) and off by default. Sheet
write-back happens only with both publish flags, and writes OK / Lỗi time / Chưa xác minh.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
SCHEDULER = SCRIPTS / "tiktok-scheduler"
UPLOAD_SIMPLE = SCRIPTS / "tiktok-upload-simple"
# Order matters: scheduler's mcp_client wins over upload-simple's identical copy.
sys.path.insert(0, str(SCHEDULER / "vendor"))
sys.path.insert(0, str(UPLOAD_SIMPLE))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SCHEDULER))

from mcp_client import MCP  # noqa: E402
from publish_steps import (  # noqa: E402
    click_publish, count_posts, fill_schedule, plan_publish, verify_published,
)
from upload_steps import (  # noqa: E402
    REPLACE_MARKER, fill_caption, open_upload_page, set_video, upload_done,
)
from sheet import DONE, load_rows, pending, save_status, video_file  # noqa: E402
from steps import apply_cart, apply_music  # noqa: E402


def plan(row):
    """Map dd-mm-yyyy / HH:MM onto plan_publish; return status OK / Lỗi time."""
    raw = str(row.get("Giờ_phút") or "").strip()
    if raw.lower() in ("", "no", "0"):
        return "post", "OK", "Không đặt giờ — đăng ngay", dict(row)
    try:
        hh, mm = raw.split(":")
        datetime.strptime(f"{hh}:{mm}", "%H:%M")
        date_raw = str(row.get("Ngày_tháng_năm") or "").strip()
        if date_raw.lower() in ("", "no", "0"):
            date_raw = datetime.now().strftime("%d-%m-%Y")
        ready = dict(row)
        ready["Ngày"] = date_raw.replace("-", "/")
        ready["Giờ"] = f"{int(hh):02d}:{int(mm):02d}"
        ready["Đặt lịch"] = "x"
        ready["Người có thể xem"] = ""
    except (ValueError, TypeError) as exc:
        return "error", "Lỗi time", f"Ngày/giờ không hợp lệ: {exc}", dict(row)
    action, _old, note = plan_publish(ready)
    # GemLogin writes Lỗi time to H; success is written only after verification.
    return action, "OK" if action != "error" else "Lỗi time", note, ready


def profile_for(mcp, name):
    found = mcp.call("find_profile_by_name", {"name": name})
    if found.get("found"):
        return found["profiles"][0]["id"]
    made = mcp.call("create_profile", {"name": name, "platform": "Windows"})
    print(f"created profile {name}: {made['id']} — log into TikTok once in its window")
    return made["id"]


def process(mcp, row, args, video):
    name = (args.profile or row.get("Profile") or "tiktok-auto").strip()
    pid = profile_for(mcp, name)
    mcp.call("start_profile", {"id": pid, "headless": False})
    caption = str(row.get("Nội dung") or "").strip()
    publish = args.post and args.confirm_selectors
    publish_attempted = False
    try:
        baseline = count_posts(mcp, pid, caption) if publish else 0
        if not open_upload_page(mcp, pid):
            print(f"  {name}: chưa đăng nhập — đăng nhập tay rồi chạy lại")
            return "Chưa đăng nhập"
        if not set_video(mcp, pid, video, args.max_upload_attempts):
            return "Upload thất bại"
        fill_caption(mcp, pid, caption)
        if not upload_done(mcp, pid, args.upload_done_selector or REPLACE_MARKER,
                           args.upload_done_timeout):
            print("  KHÔNG bấm Đăng: chưa xác nhận video đã tải xong")
            return "Chưa đăng"
        if args.with_music:
            print(f"  nhạc: {apply_music(mcp, pid, row.get('Thêm nhạc'), args.max_opt_attempts)}")
        if args.with_cart:
            print(f"  giỏ hàng: {apply_cart(mcp, pid, row.get('ID sản phẩm'), args.max_opt_attempts)}")
        action, status, note, ready = plan(row)
        print(f"  kế hoạch: {action} — {note}")
        if action == "error":
            return status
        if action == "schedule":
            fill_schedule(mcp, pid, ready)
            print("  đã điền form lên lịch (chưa bấm Đăng)")
        if not publish:
            print("  DRY-RUN: KHÔNG bấm Đăng; cần --run --post --confirm-selectors")
            return "Chưa đăng"
        publish_attempted = True
        clicked = click_publish(mcp, pid)
        if clicked != "clicked":
            return "Đăng thất bại" if clicked == "no button" else "Chưa xác minh"
        if verify_published(mcp, pid, caption, baseline) is not True:
            return "Chưa xác minh"
        return "OK"
    except Exception as exc:
        print(f"  lỗi: {exc}")
        return "Chưa xác minh" if publish_attempted else "Đăng thất bại"
    finally:
        try:
            mcp.call("stop_profile", {"id": pid})
        except Exception:
            print("  không dừng được profile; cần kiểm tra runtime")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet", default=str(HERE / "sample.csv"))
    ap.add_argument("--row", type=int, help="1-based data row; overrides --limit")
    ap.add_argument("--limit", type=int, default=2, help="max pending rows (1..50, default 2)")
    ap.add_argument("--profile", default="", help="override the Profile cell")
    ap.add_argument("--folder-video", default="", help="folder for Tên video (default: sheet dir)")
    ap.add_argument("--run", action="store_true", help="allow browser/MCP calls")
    ap.add_argument("--post", action="store_true", help="allow the final publish click")
    ap.add_argument("--confirm-selectors", action="store_true",
                    help="required with --post; selectors checked on the logged-in page")
    ap.add_argument("--with-music", action="store_true", help="OPT-IN; default off")
    ap.add_argument("--with-cart", action="store_true", help="OPT-IN; default off")
    ap.add_argument("--max-upload-attempts", type=int, default=3)
    ap.add_argument("--max-opt-attempts", type=int, default=3)
    ap.add_argument("--upload-done-selector", default="")
    ap.add_argument("--upload-done-timeout", type=int, default=30000)
    args = ap.parse_args()

    if (args.post or args.confirm_selectors) and not (args.post and args.confirm_selectors):
        raise SystemExit("publish needs BOTH --post and --confirm-selectors")
    if (args.post or args.confirm_selectors) and not args.run:
        raise SystemExit("publish also needs --run")
    args.limit = max(1, min(args.limit, 50))
    args.max_upload_attempts = max(1, min(args.max_upload_attempts, 10))
    args.max_opt_attempts = max(1, min(args.max_opt_attempts, 5))

    sheet = Path(args.sheet).expanduser().resolve()
    rows = load_rows(sheet)
    if not rows:
        raise SystemExit("sheet has no data rows")
    selected = list(pending(rows, args.row, args.limit))
    for i, row in selected:
        action, status, note, _ = plan(row)
        print(f"dòng {i + 2}: {row.get('Profile')} → {action} | {status} | {note}")
    print(f"flags: --run={args.run} --post={args.post} "
          f"--confirm-selectors={args.confirm_selectors} "
          f"--with-music={args.with_music} --with-cart={args.with_cart} "
          f"--limit={args.limit}")
    if not args.run:
        print("PLAN ONLY: no MCP/browser call, no upload, no publish, no sheet write-back. "
              "Add --run to execute.")
        return

    mcp = MCP()
    try:
        print(f"health: {json.dumps(mcp.call('health_check', {}), ensure_ascii=False)}")
        publish = args.post and args.confirm_selectors
        for i, row in selected:
            video = video_file(sheet, row.get("Tên video"), args.folder_video)
            print(f"dòng {i + 2}: video={video} ({'exists' if video.exists() else 'MISSING'})")
            if not video.exists():
                print("  bỏ qua: video không tồn tại")
                continue
            result = process(mcp, row, args, video)
            print(f"  kết quả: {result}")
            if publish and result in DONE:
                save_status(sheet, i, result)
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
