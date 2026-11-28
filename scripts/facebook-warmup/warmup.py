#!/usr/bin/env python3
"""Minimal Facebook warm-up driver for ShardBrowser.

Conservative first version: open the feed, dwell, scroll, and optionally visit
a list of URLs. It does not like, comment, follow or post — those need an
explicit decision and stable selectors.

Usage:
  python3 warmup.py                              # plan only, no browser
  python3 warmup.py --run --scrolls 5
  python3 warmup.py --run --urls pages.txt
"""
import argparse
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tiktok-scheduler"))
sys.stdout.reconfigure(line_buffering=True)
from mcp_client import MCP  # noqa: E402

HOME = "https://www.facebook.com/"


def logged_in(mcp, pid):
    raw = mcp.call("browser_evaluate", {
        "profile_id": pid,
        "expression": "!location.href.includes('/login') && "
                      "!document.querySelector(\"input[name='email']\")",
    })
    if isinstance(raw, str):
        return raw.strip().lower() == "true"
    return bool(raw)


def open_feed(mcp, pid):
    mcp.call("browser_navigate", {"profile_id": pid, "url": HOME})
    mcp.call("browser_wait", {"profile_id": pid, "ms": 5000})
    if not logged_in(mcp, pid):
        # Facebook can show the login shell for a moment before the session
        # cookies settle; give it one more chance before concluding.
        mcp.call("browser_wait", {"profile_id": pid, "ms": 3000})
        if not logged_in(mcp, pid):
            raise RuntimeError("Facebook chưa đăng nhập trong profile này")


def scroll(mcp, pid, times):
    for n in range(times):
        y = mcp.call("browser_evaluate", {
            "profile_id": pid,
            "expression": "window.scrollTo(0, document.body.scrollHeight); "
                          "JSON.stringify({y: window.scrollY})",
        })
        print(f"  cuộn {n + 1}/{times}: {y}")
        # A short, uneven pause reads less like a loop than a fixed interval.
        mcp.call("browser_wait", {"profile_id": pid, "ms": random.randint(1500, 4000)})


def visit(mcp, pid, url):
    mcp.call("browser_navigate", {"profile_id": pid, "url": url})
    mcp.call("browser_wait", {"profile_id": pid, "ms": random.randint(2500, 5000)})
    title = mcp.call("browser_evaluate", {"profile_id": pid, "expression": "document.title"})
    print(f"  thăm {url} — {title}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="fb-auto")
    ap.add_argument("--run", action="store_true", help="perform the actions; default is plan only")
    ap.add_argument("--scrolls", type=int, default=4)
    ap.add_argument("--urls", default="", help="text file with one URL per line")
    ap.add_argument("--dwell", type=int, default=5, help="seconds on the feed before scrolling")
    args = ap.parse_args()

    urls = [u.strip() for u in Path(args.urls).read_text(encoding="utf-8").splitlines()
            if u.strip() and not u.startswith("#")] if args.urls else []
    print(f"profile={args.profile} feed={HOME} scrolls={args.scrolls} urls={len(urls)}")
    if not args.run:
        print("chế độ kế hoạch — thêm --run để thao tác")
        return

    mcp = MCP()
    try:
        found = mcp.call("find_profile_by_name", {"name": args.profile})
        if not found.get("found"):
            made = mcp.call("create_profile", {"name": args.profile, "platform": "Windows"})
            print(f"đã tạo profile {args.profile}: {made['id']} — đăng nhập Facebook một lần rồi chạy lại")
            return
        pid = found["profiles"][0]["id"]
        mcp.call("start_profile", {"id": pid, "headless": False})
        try:
            open_feed(mcp, pid)
            mcp.call("browser_wait", {"profile_id": pid, "ms": args.dwell * 1000})
            scroll(mcp, pid, args.scrolls)
            for url in urls:
                visit(mcp, pid, url)
            print("warm-up xong; không like/comment/post")
        except Exception as exc:
            print(f"lỗi: {exc}")
        finally:
            mcp.call("stop_profile", {"id": pid})
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
