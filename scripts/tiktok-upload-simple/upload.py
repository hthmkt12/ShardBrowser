#!/usr/bin/env python3
"""Minimal MCP driver for the 20-node GemLogin bulk immediate-post workflow.

Safety ladder:
  (no flags)                        PLAN ONLY — no MCP or browser call at all
  --run                             open profile, upload, fill caption, verify current-upload marker, STOP before publish
  --run --post --confirm-selectors  also click Đăng and verify via Content manager

Reads ONE row (video path + caption) from a CSV/XLSX sheet. The local video is
never deleted unless --delete-after-publish is set AND the publish is verified.

Usage:
  python3 upload.py --sheet sample-upload.csv
  python3 upload.py --sheet sample-upload.csv --run
  python3 upload.py --sheet sample-upload.csv --run --post --confirm-selectors
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "vendor"))
from mcp_client import MCP  # noqa: E402
from upload_steps import (  # noqa: E402
    CAPTION,
    FILE_INPUT,
    REPLACE_MARKER,
    UPLOAD_STAGE_BUTTON,
    UPLOAD_URL,
    click_publish,
    count_posts,
    prepare_form,
    check_publish_form,
    validate_caption,
    open_upload_page,
    set_video,
    upload_done,
    verify_published,
)

COL_PROFILE = "Profile"
COL_CAPTION = "Nội dung"
COL_VIDEO = "Link video"


def load_rows(path):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        ws = load_workbook(path).active
        it = ws.iter_rows(values_only=True)
        head = [str(c or "") for c in next(it)]
        return [dict(zip(head, row)) for row in it if any(v not in (None, "") for v in row)]
    raise SystemExit(f"unsupported sheet: {path}")


def profile_for(mcp, name):
    found = mcp.call("find_profile_by_name", {"name": name})
    if found.get("found"):
        return found["profiles"][0]["id"]
    made = mcp.call("create_profile", {"name": name, "platform": "Windows"})
    print(f"created profile {name}: {made['id']} — log into TikTok in its window once")
    return made["id"]


def process(mcp, row, args, video):
    caption = validate_caption(row.get(COL_CAPTION) or "")
    name = (args.profile or row.get(COL_PROFILE) or "tiktok-auto").strip()
    pid = profile_for(mcp, name)
    mcp.call("start_profile", {"id": pid, "headless": False})
    publish = args.post and args.confirm_selectors
    # Baseline only matters for a real publish; count from zero would falsely
    # report success when a post with the same caption already exists.
    publish_attempted = False
    try:
        baseline = count_posts(mcp, pid, caption) if publish else 0
        if not open_upload_page(mcp, pid):
            print(f"  {name}: chưa đăng nhập — đăng nhập tay trong cửa sổ profile rồi chạy lại")
            return "Chưa đăng nhập"
        if not set_video(mcp, pid, video, args.max_upload_attempts):
            return "Upload thất bại"
        prepare_form(mcp, pid, caption)
        done = upload_done(mcp, pid, args.upload_done_selector or REPLACE_MARKER,
                           args.upload_done_timeout)
        print(f"  upload-done marker: {'confirmed' if done else 'UNCONFIRMED'}")
        if not done:
            print("  KHÔNG bấm Đăng: chưa xác nhận video đã tải xong")
            return "Chưa đăng"
        check_publish_form(mcp, pid, caption)
        if not publish:
            print("  DRY-RUN: KHÔNG bấm Đăng; cần --run --post --confirm-selectors")
            return "Chưa đăng"
        publish_attempted = True
        clicked = click_publish(mcp, pid)
        if clicked != "clicked":
            return "Đăng thất bại" if clicked == "no button" else "Chưa xác minh"
        if verify_published(mcp, pid, caption, baseline) is not True:
            return "Chưa xác minh"
        if args.delete_after_publish:
            try:
                video.unlink(missing_ok=True)
                print(f"  đã xoá video local sau khi xác nhận đăng: {video}")
            except OSError:
                print("  đã xác minh đăng; không xoá được video local, cần dọn file thủ công")
        return "Đăng thành công"
    except Exception as exc:
        print(f"  lỗi: {exc}")
        return "Chưa xác minh" if publish_attempted else "Đăng thất bại"
    finally:
        try:
            mcp.call("stop_profile", {"id": pid})
        except Exception:
            print("  không dừng được profile; cần kiểm tra runtime")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sheet", default=str(HERE / "sample-upload.csv"))
    ap.add_argument("--row", type=int, default=1, help="1-based data row to process")
    ap.add_argument("--profile", default="", help="override the Profile cell")
    ap.add_argument("--run", action="store_true", help="allow browser/MCP calls")
    ap.add_argument("--post", action="store_true", help="allow the final Đăng click")
    ap.add_argument("--confirm-selectors", action="store_true",
                    help="required with --post; confirms selectors were checked while logged in")
    ap.add_argument("--max-upload-attempts", type=int, default=3,
                    help="cap the GemLogin upload fallback loop (1..10, default 3)")
    ap.add_argument("--upload-done-selector", default="",
                    help="override the 'Replace / Thay thế' upload-done XPath")
    ap.add_argument("--upload-done-timeout", type=int, default=30000)
    ap.add_argument("--delete-after-publish", action="store_true",
                    help="opt-in; deletes the local video ONLY after verified publish")
    args = ap.parse_args()

    if (args.post or args.confirm_selectors) and not (args.post and args.confirm_selectors):
        raise SystemExit("publish needs BOTH --post and --confirm-selectors")
    args.max_upload_attempts = max(1, min(args.max_upload_attempts, 10))

    sheet = Path(args.sheet).expanduser().resolve()
    rows = load_rows(sheet)
    if not rows:
        raise SystemExit("sheet has no data rows")
    if not 1 <= args.row <= len(rows):
        raise SystemExit(f"--row {args.row} out of range (1..{len(rows)})")
    row = rows[args.row - 1]
    video_raw = (row.get(COL_VIDEO) or "").strip()
    if not video_raw:
        raise SystemExit(f"row {args.row} has no {COL_VIDEO}")
    video = Path(video_raw).expanduser()
    if not video.is_absolute():
        video = (sheet.parent / video).resolve()
    caption = validate_caption(row.get(COL_CAPTION) or "")
    publish = args.post and args.confirm_selectors

    print(f"sheet:  {sheet}")
    print(f"row:    {args.row}/{len(rows)}")
    print(f"video:  {video} ({'exists' if video.exists() else 'MISSING'})")
    print(f"caption: {caption!r}")
    print("audience: Public / Mọi người | timing: immediate / Bây giờ")
    print(f"profile: {args.profile or (row.get(COL_PROFILE) or 'tiktok-auto').strip()}")
    print(f"upload URL: {UPLOAD_URL}")
    print(f"upload-stage button (gemlogin): {UPLOAD_STAGE_BUTTON}")
    print(f"file selector: {FILE_INPUT} | caption selector: {CAPTION}")
    print(f"upload readiness marker (no Đăng fallback): {args.upload_done_selector or REPLACE_MARKER}")
    print(f"max upload attempts: {args.max_upload_attempts}")
    print(f"flags: --run={args.run} --post={args.post} "
          f"--confirm-selectors={args.confirm_selectors} "
          f"--delete-after-publish={args.delete_after_publish}")

    if not args.run:
        print("PLAN ONLY: no MCP/browser call, no upload, no publish. Add --run to execute.")
        return
    if not video.exists():
        raise SystemExit(f"video file missing: {video}")
    if args.delete_after_publish and not publish:
        print("note: --delete-after-publish ignored unless publish flags are set")

    mcp = MCP()
    try:
        print(f"health: {json.dumps(mcp.call('health_check', {}), ensure_ascii=False)}")
        status = process(mcp, row, args, video)
        print(f"kết quả: {status}")
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
