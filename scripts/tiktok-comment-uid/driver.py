#!/usr/bin/env python3
"""Minimal read-only ShardBrowser MCP driver for GemLogin comment/UID v0.1.

Safety ladder:
  (no flags)  PLAN ONLY — zero MCP/browser calls, zero output writes
  --run       open profile, navigate, expand comments, read DOM, append CSV

Always read-only on TikTok: no publish, like, comment or follow. No automated
login, no Account.txt, no password/token in argv, env or file. A persistent
profile logged in manually once is required; /login or DivLoginBar is a hard
stop with status "Cần đăng nhập".
"""
import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
SCHEDULER = SCRIPTS / "tiktok-scheduler"
# Scheduler's mcp_client wins over upload-simple's byte-identical copy.
sys.path.insert(0, str(SCHEDULER / "vendor"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SCHEDULER))

from csv_io import append_result, load_rows, pending  # noqa: E402
from mcp_client import MCP  # noqa: E402
from steps import scrape_video  # noqa: E402


def profile_for(mcp, name):
    """Reuse upload-cart-music's find-or-create shape; login is manual."""
    found = mcp.call("find_profile_by_name", {"name": name})
    if found.get("found"):
        return found["profiles"][0]["id"]
    made = mcp.call("create_profile", {"name": name, "platform": "Windows"})
    print(f"created profile {name}: {made['id']} — log into TikTok once in its window")
    return made["id"]


def process(mcp, row, args, output):
    name = (args.profile or row.get("Profile") or "tiktok-comment").strip()
    url = str(row.get("Url_video") or "").strip()
    pid = profile_for(mcp, name)
    mcp.call("start_profile", {"id": pid, "headless": False})
    try:
        rows = scrape_video(mcp, pid, url, args)
        added = append_result(output, rows)
        statuses = sorted({r["Trạng thái"] for r in rows})
        print(f"  {name}: {url} -> {', '.join(statuses)} ({added} new row(s))")
    except Exception as exc:
        print(f"  lỗi: {exc}")
        append_result(output, [{
            "Url_video": url, "Handle": "", "Comment": "", "Trạng thái": "Lỗi",
        }])
    finally:
        mcp.call("stop_profile", {"id": pid})


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default=str(HERE / "sample-comment-urls.csv"))
    ap.add_argument("--output", default=str(HERE / "comments.csv"))
    ap.add_argument("--profile", default="", help="override the Profile cell")
    ap.add_argument("--limit", type=int, default=1, help="max pending rows (1..20, default 1)")
    ap.add_argument("--max-view-index", type=int, default=10)
    ap.add_argument("--max-clicks-per-view", type=int, default=2)
    ap.add_argument("--max-scrolls", type=int, default=10)
    ap.add_argument("--panel-attempts", type=int, default=15)
    ap.add_argument("--view-attempts", type=int, default=10)
    ap.add_argument("--run", action="store_true", help="allow browser/MCP calls and output write")
    args = ap.parse_args()

    args.limit = max(1, min(args.limit, 20))
    args.max_view_index = max(1, min(args.max_view_index, 10))
    args.max_scrolls = max(1, min(args.max_scrolls, 10))
    args.max_clicks_per_view = max(1, min(args.max_clicks_per_view, 3))
    args.panel_attempts = max(1, min(args.panel_attempts, 30))
    args.view_attempts = max(1, min(args.view_attempts, 20))

    source = Path(args.input).expanduser().resolve()
    output = Path(args.output).expanduser().resolve()
    rows = load_rows(source)
    selected = list(pending(rows, args.limit))
    if not selected:
        raise SystemExit("no pending rows (all already OK / Lỗi)")
    for i, row in selected:
        print(f"dòng {i + 2}: {row.get('Profile')} → {row.get('Url_video')}")
    print(f"flags: --run={args.run} --limit={args.limit} "
          f"--max-view-index={args.max_view_index} "
          f"--max-clicks-per-view={args.max_clicks_per_view} "
          f"--max-scrolls={args.max_scrolls}")
    if not args.run:
        print("PLAN ONLY: no MCP/browser call, no output write. Add --run to execute. "
              "Read-only on TikTok; no publish/like/comment/follow.")
        return

    mcp = MCP()
    try:
        print(f"health: {json.dumps(mcp.call('health_check', {}), ensure_ascii=False)}")
        for _i, row in selected:
            process(mcp, row, args, output)
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
