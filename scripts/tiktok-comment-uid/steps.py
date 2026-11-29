"""Read-only browser steps ported from the 37-node GemLogin comment/UID file.

Helpers mirror tiktok-upload-cart-music/steps.py. Every GemLogin throwError=false
gate becomes an explicit bounded check, never a silent pass. Nothing here writes
a file or performs a write action on TikTok (no like/comment/follow/publish).
"""

import html as html_mod
import json
import re

LOGIN_BAR = "//div[contains(@class, 'DivLoginBar')]"
COMMENT_BUTTON = (
    '//button[.//span[@data-e2e="comment-icon"] '
    'and .//strong[@data-e2e="comment-count"]]'
)
COMMENT_LIST_CSS = 'div[class*="DivCommentListContainer"]'
COMMENT_COMPOSER = "//div[@data-e2e='comment-text']//div[@contenteditable='true']"
VIEW_XPATH = "(//span[contains(text(), 'View') or contains(text(), 'Xem')])[{}]"

# Verbatim port of the rh1ufhg regex, run host-side on browser_get_html output.
COMMENT_RE = re.compile(
    r'<a[^>]*href="(/@[^"]+)"[^>]*>.*?</a>.*?'
    r'<span[^>]*data-e2e="comment-level-[12]"[^>]*>.*?<p[^>]*>(.*?)</p>',
    re.S,
)
TAG_RE = re.compile(r"<[^>]+>")


def _bool(raw):
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, dict):
        return bool(raw.get("exists") or raw.get("found"))
    if isinstance(raw, str):
        lowered = raw.strip().lower()
        if lowered in ("true", "1", "yes"):
            return True
        try:
            return _bool(json.loads(raw))
        except (ValueError, TypeError):
            return False
    return bool(raw)


def _js(mcp, pid, expression):
    return mcp.call("browser_evaluate", {"profile_id": pid, "expression": expression})


def _wait(mcp, pid, ms=250):
    mcp.call("browser_wait", {"profile_id": pid, "ms": ms})


def _click(mcp, pid, xpath):
    """browser_click is CSS-only; GemLogin XPaths go through document.evaluate."""
    expr = ("(() => { const e = document.evaluate(" + json.dumps(xpath, ensure_ascii=False)
            + ", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;"
              " if (!e) return 'missing'; e.click(); return 'clicked'; })()")
    return _js(mcp, pid, expr)


def _seen(mcp, pid, selector):
    return _bool(mcp.call("browser_exists", {"profile_id": pid, "selector": selector}))


def _require(mcp, pid, selector, timeout_ms=4000):
    """Hard gate: raise when the element cannot be confirmed."""
    try:
        mcp.call("browser_wait_for_selector", {
            "profile_id": pid, "selector": selector,
            "state": "visible", "timeout_ms": timeout_ms,
        })
    except Exception as exc:
        raise RuntimeError(f"not confirmed: {selector} ({str(exc)[:120]})") from exc


def _require_soft(mcp, pid, selector, attempts=10, delay_ms=500):
    """Bounded poll returning bool; caller must handle False explicitly."""
    for _ in range(attempts):
        if _seen(mcp, pid, selector):
            return True
        _wait(mcp, pid, delay_ms)
    return False


def _text(mcp, pid, xpath):
    expr = ("(() => { const e = document.evaluate(" + json.dumps(xpath, ensure_ascii=False)
            + ", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;"
              " return e ? (e.textContent || '') : ''; })()")
    raw = _js(mcp, pid, expr)
    return raw if isinstance(raw, str) else str(raw)


def logged_in(mcp, pid):
    """Page-level login gate: /login redirect or DivLoginBar -> hard stop."""
    raw = _js(mcp, pid, "!location.pathname.includes('/login')")
    return _bool(raw) and not _seen(mcp, pid, LOGIN_BAR)


def open_comment_panel(mcp, pid, attempts=15):
    """Bounded 8kqill4/bmi5f98 gate + XPath click. No 'click anyway' fallback."""
    try:
        _require(mcp, pid, COMMENT_BUTTON, attempts * 500)
    except RuntimeError:
        return False
    if _click(mcp, pid, COMMENT_BUTTON) != "clicked":
        return False
    _wait(mcp, pid, 500)
    return True


def extract_comments(mcp, pid):
    """Port of rh1ufhg: browser_get_html + host-side regex, no injected JS state."""
    try:
        raw = mcp.call("browser_get_html", {
            "profile_id": pid, "selector": COMMENT_LIST_CSS,
        })
    except Exception as exc:
        print(f"  DivCommentListContainer not readable: {str(exc)[:100]}")
        return []
    markup = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    found = []
    for match in COMMENT_RE.finditer(markup):
        handle = match.group(1).strip()
        comment = html_mod.unescape(TAG_RE.sub("", match.group(2))).strip()
        if handle and comment:
            found.append((handle, comment))
    return found


def _row(url, handle, comment, status):
    return {
        "Url_video": url, "Handle": handle,
        "Comment": comment, "Trạng thái": status,
    }


def scrape_video(mcp, pid, url, args):
    """Read one public video URL; return output rows carrying per-row status."""
    mcp.call("browser_navigate", {"profile_id": pid, "url": url})
    _wait(mcp, pid, 3000)
    if not logged_in(mcp, pid):
        return [_row(url, "", "", "Cần đăng nhập")]
    if not open_comment_panel(mcp, pid, args.panel_attempts):
        return [_row(url, "", "", "Lỗi")]

    rows, seen = [], set()

    def collect():
        for handle, comment in extract_comments(mcp, pid):
            key = (url, handle, comment)
            if key not in seen:
                seen.add(key)
                rows.append(_row(url, handle, comment, "OK"))

    mcp.call("browser_scroll", {"profile_id": pid, "dy": 400})  # o7hqq89
    _wait(mcp, pid, 500)
    collect()

    for index in range(1, args.max_view_index + 1):
        if not logged_in(mcp, pid):  # as4i8ku fallback
            rows.append(_row(url, "", "", "Cần đăng nhập"))
            return rows
        selector = VIEW_XPATH.format(index)
        if not _require_soft(mcp, pid, selector, args.view_attempts, 500):
            break
        for _ in range(args.max_clicks_per_view):
            before = _text(mcp, pid, selector)
            if _click(mcp, pid, selector) != "clicked":  # 04rovh1
                break
            _wait(mcp, pid, 1000)
            collect()
            if not logged_in(mcp, pid) or not _require_soft(mcp, pid, selector, 5, 500):
                break
            if _text(mcp, pid, selector) == before:  # idvfoje: unchanged -> next index
                break

    for _ in range(args.max_scrolls):  # x874sao / z95ssd9 / 41qjffj
        _wait(mcp, pid, 1000)  # laf22x4
        mcp.call("browser_scroll", {"profile_id": pid, "dy": 3000})
        if not logged_in(mcp, pid):
            rows.append(_row(url, "", "", "Cần đăng nhập"))
            return rows
        # w4u1xpi throwError=false: absence is reported, never a license to type.
        if not _require_soft(mcp, pid, COMMENT_COMPOSER, 2, 500):
            print("  w4u1xpi: comment composer not confirmed (read-only; no typing)")
        collect()

    if not rows:
        return [_row(url, "", "", "Không tìm thấy comment")]
    return rows
