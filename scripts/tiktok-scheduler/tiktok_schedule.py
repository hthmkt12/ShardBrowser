#!/usr/bin/env python3
"""Dry-run replacement for auto-dat-lich-dang-video-tiktok.gemlogin.

Reads a schedule sheet, opens one ShardBrowser profile per account, uploads a
video and fills the caption. It never presses the final publish button unless
both --post and --confirm-selectors are given, so a routine run cannot publish
anything by accident.

Usage:
  python3 tiktok_schedule.py --sheet schedule.csv --plan
  python3 tiktok_schedule.py --sheet schedule.csv --force
  python3 tiktok_schedule.py --sheet schedule.csv --force --post --confirm-selectors
"""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "vendor"))
from mcp_client import MCP  # noqa: E402
from publish_steps import (  # noqa: E402
    apply_comments,
    apply_visibility,
    click_publish,
    count_posts,
    fill_schedule,
    plan_publish,
    verify_published,
)

COLUMNS = ["Profile", "Ngày", "Giờ", "Nội dung", "Link video", "Đặt lịch",
           "Người có thể xem", "Cho phép bình luận", "Trạng thái", "Ghi chú"]
CAPTION = "//div[contains(@class, 'public-DraftEditor-content') and @contenteditable='true']"
FILE_INPUT = "input[type=file]"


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


def save_row(path, index, status, note):
    """index is 0-based over data rows. Only a real --post writes back."""
    if path.suffix.lower() == ".csv":
        rows = load_rows(path)
        rows[index]["Trạng thái"] = status
        rows[index]["Ghi chú"] = note
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        return
    from openpyxl import load_workbook
    wb = load_workbook(path)
    ws = wb.active
    r = index + 2
    ws.cell(row=r, column=COLUMNS.index("Trạng thái") + 1, value=status)
    ws.cell(row=r, column=COLUMNS.index("Ghi chú") + 1, value=note)
    wb.save(path)


def due(row):
    try:
        when = datetime.strptime(f"{row.get('Ngày')} {row.get('Giờ')}", "%d/%m/%Y %H:%M")
    except (ValueError, TypeError):
        return False
    return when <= datetime.now()


def profile_for(mcp, name):
    found = mcp.call("find_profile_by_name", {"name": name})
    if found.get("found"):
        return found["profiles"][0]["id"]
    made = mcp.call("create_profile", {"name": name, "platform": "Windows"})
    print(f"created profile {name}: {made['id']} — log into TikTok in its window once")
    return made["id"]


def process(mcp, row, args):
    name = args.profile or (row.get("Profile") or "tiktok-auto").strip()
    pid = profile_for(mcp, name)
    mcp.call("start_profile", {"id": pid, "headless": False})
    caption = row.get("Nội dung") or ""
    # Baseline only matters for a real publish: a post with the same caption
    # may already exist, so counting from zero would report false success.
    publish_attempted = False
    try:
        baseline = count_posts(mcp, pid, caption) if (args.post and args.confirm_selectors) else 0
        mcp.call("browser_navigate", {
            "profile_id": pid,
            "url": "https://www.tiktok.com/tiktokstudio/upload",
        })
        # The upload URL redirects to /login before the page settles; checking
        # straight after navigate reads the pre-redirect document. Do not wait
        # for networkidle: TikTok keeps connections open and that never settles.
        mcp.call("browser_wait", {"profile_id": pid, "ms": 3000})
        raw = mcp.call("browser_evaluate", {
            "profile_id": pid,
            "expression": "!location.pathname.includes('/login')",
        })
        # browser_evaluate returns text, e.g. "false" — a non-empty string is
        # truthy in Python, so compare it explicitly.
        logged_in = raw.strip().lower() == "true" if isinstance(raw, str) else bool(raw)
        if not logged_in:
            print(f"  {name}: chưa đăng nhập — hãy đăng nhập trong cửa sổ profile rồi chạy lại")
            return "Chưa đăng nhập", "Cần đăng nhập tay lần đầu"
        mcp.call("browser_wait_for_selector", {
            "profile_id": pid, "selector": FILE_INPUT, "state": "attached", "timeout_ms": 20000,
        })
        mcp.call("browser_set_files", {
            "profile_id": pid, "selector": FILE_INPUT,
            "paths": [str(Path(row["Link video"]).expanduser().resolve())],
        })
        mcp.call("browser_wait_for_selector", {
            "profile_id": pid, "selector": CAPTION, "state": "visible", "timeout_ms": 30000,
        })
        mcp.call("browser_fill", {
            "profile_id": pid, "selector": CAPTION, "text": caption,
        })
        # Safe form work: neither step publishes anything.
        print(f"  visibility: {apply_visibility(mcp, pid, row.get('Người có thể xem'))}")
        print(f"  comments:   {apply_comments(mcp, pid, row.get('Cho phép bình luận'))}")
        action, status, note = plan_publish(row)
        print(f"  kế hoạch: {action} — {note}")
        if action == "error":
            return status, note
        if action == "schedule":
            fill_schedule(mcp, pid, row)
            print("  đã điền form lên lịch (chưa bấm)")
        if args.post and args.confirm_selectors:
            publish_attempted = True
            clicked = click_publish(mcp, pid)
            if clicked != "clicked":
                return ("Đăng thất bại" if clicked == "no button" else "Chưa xác minh"), "Không xác nhận được nút Đăng"
            if verify_published(mcp, pid, caption, baseline) is not True:
                return "Chưa xác minh", "Chưa xác nhận bài mới; kiểm tra Content, không đăng lại tự động"
            stamp = datetime.now().strftime("%d-%m-%Y-%H:%M:%S")
            if action == "schedule":
                full_note = f"Đặt lịch thành công vào lúc: {stamp}"
            else:
                full_note = f"{note}. Đăng vào lúc: {stamp}" if note else f"Đăng vào lúc: {stamp}"
            return status, full_note
        print("  dry-run: KHÔNG bấm đăng; cần --post và --confirm-selectors để publish")
        return "Chưa đăng", f"Dry-run OK — {action}"
    except Exception as exc:
        print(f"  lỗi: {exc}")
        return ("Chưa xác minh" if publish_attempted else "Đăng thất bại"), "Không xác nhận được thao tác; kiểm tra Content"
    finally:
        try:
            mcp.call("stop_profile", {"id": pid})
        except Exception:
            print("  không dừng được profile; cần kiểm tra runtime")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sheet", default=str(HERE / "schedule.csv"))
    ap.add_argument("--profile", default="", help="override the profile column")
    ap.add_argument("--post", action="store_true", help="allow a real publish")
    ap.add_argument("--confirm-selectors", action="store_true",
                    help="required with --post; confirms selectors were checked on the logged-in page")
    ap.add_argument("--force", action="store_true", help="ignore the scheduled time")
    ap.add_argument("--plan", action="store_true", help="print the row plan without opening a browser")
    args = ap.parse_args()
    sheet = Path(args.sheet).expanduser().resolve()
    rows = load_rows(sheet)
    for i, row in enumerate(rows):
        status = (row.get("Trạng thái") or "").strip()
        if status and status != "Chưa đăng":
            continue
        if not args.force and not due(row):
            continue
        action, status, note = plan_publish(row)
        print(f"dòng {i + 2}: {row.get('Profile')} → {action} | {status} | {note}")
    if args.plan:
        return
    if args.post and args.confirm_selectors and any(
        "sample.mp4" in (r.get("Link video") or "") for r in rows
    ):
        raise SystemExit("từ chối publish: file video mẫu sample.mp4 vẫn nằm trong sheet")
    mcp = MCP()
    try:
        print(f"health: {json.dumps(mcp.call('health_check', {}), ensure_ascii=False)}")
        for i, row in enumerate(rows):
            status = (row.get("Trạng thái") or "").strip()
            if status and status != "Chưa đăng":
                continue
            if not args.force and not due(row):
                print(f"dòng {i + 2}: chưa tới giờ, bỏ qua")
                continue
            print(f"dòng {i + 2}: {row.get('Profile')} — {row.get('Link video')}")
            result_status, note = process(mcp, row, args)
            if args.post and args.confirm_selectors:
                save_row(Path(args.sheet).expanduser().resolve(), i, result_status, note)
            print(f"  kết quả: {result_status} — {note}")
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
