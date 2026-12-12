"""Publish/schedule helpers extracted from the GemLogin workflow.

Selectors and thresholds come from publish-plan.md (node ids quoted there).
Nothing in this module clicks the final publish button; that call lives in
tiktok_schedule.py behind --post and --confirm-selectors.
"""
import json
import time
from datetime import datetime

POST_BUTTON = (
    "//button[@data-e2e='post_video_button' and @aria-disabled='false' "
    "and @data-loading='false' and .//div[contains(text(), 'Đăng') "
    "or contains(text(), 'Lên lịch')]]"
)
MONTHS_VI = ["Tháng Một", "Tháng Hai", "Tháng Ba", "Tháng Tư", "Tháng Năm", "Tháng Sáu",
             "Tháng Bảy", "Tháng Tám", "Tháng Chín", "Tháng Mười", "Tháng Mười Một",
             "Tháng Mười Hai"]


def plan_publish(row):
    """Return (action, status, note) before any browser action.

    Mirrors nodes om8d8jv / 3m0qlf1: >30 days is an error, <20 minutes posts
    now, and scheduling only runs when Đặt lịch == x and visibility is not
    'Chỉ mình bạn'.
    """
    try:
        target = datetime.strptime(f"{row.get('Ngày')} {row.get('Giờ')}", "%d/%m/%Y %H:%M")
    except (ValueError, TypeError):
        return "error", "Đặt lịch thất bại", "Ngày/giờ không hợp lệ"
    diff_min = (target - datetime.now()).total_seconds() / 60
    diff_day = diff_min / 1440
    if diff_day > 30:
        return "error", "Đặt lịch thất bại", "Đặt lịch vượt quá 1 tháng, TikTok không cho phép"
    if diff_min < 20:
        return "post", "Đăng thành công", "Thời gian đặt lịch đã qua nên sẽ đăng ngay"
    want_schedule = (row.get("Đặt lịch") or "").strip() == "x"
    private = (row.get("Người có thể xem") or "").strip() == "Chỉ mình bạn"
    if want_schedule and not private:
        return "schedule", "Đã lên lịch", "Đặt lịch thành công"
    return "post", "Đăng thành công", "Đăng ngay"


def _js(mcp, pid, expression):
    return mcp.call("browser_evaluate", {"profile_id": pid, "expression": expression})


def _wait(mcp, pid, ms=250):
    mcp.call("browser_wait", {"profile_id": pid, "ms": ms})


def apply_visibility(mcp, pid, value):
    text = json.dumps((value or "").strip(), ensure_ascii=False)
    opened = f"""(() => {{
      const c = document.querySelector('[data-e2e="video_visibility_container"]');
      if (!c) return 'no container';
      const b = c.querySelector('button.Select__trigger');
      if (!b) return 'no trigger';
      b.click(); return 'opened';
    }})()"""
    if _js(mcp, pid, opened) != "opened":
        return "no trigger"
    # The options render after the dropdown opens, not in the same turn.
    _wait(mcp, pid, 400)
    pick = f"""(() => {{
      const map = {{"Follower":"0","Bạn bè":"2","Chỉ mình bạn":"1"}};
      const target = map[{text}] || "0";
      const o = [...document.querySelectorAll('[role="option"]')].find(
        x => (x.getAttribute('data-value') || '').replace(/"/g, '') === target);
      if (!o) return 'no option ' + target;
      o.click(); return target;
    }})()"""
    return _js(mcp, pid, pick)


def apply_comments(mcp, pid, value):
    allow = "true" if (value or "").strip().lower() == "x" else "false"
    expr = f"""(() => {{
      const allow = {allow};
      const more = document.querySelector('[data-e2e="advanced_settings_container"].collapsed .more-btn');
      if (more) more.click();
      const label = [...document.querySelectorAll('[data-e2e="user_perm_container"] label')]
        .find(l => /bình luận|comment/i.test(l.innerText || ''));
      if (!label) return 'no label';
      const cb = label.querySelector('input[type=checkbox]');
      if (!cb) return 'no checkbox';
      if (cb.checked !== allow) cb.click();
      return String(cb.checked);
    }})()"""
    return _js(mcp, pid, expr)


def fill_schedule(mcp, pid, row):
    """Pick the schedule radio, month, day, hour and minute (node p4b2tfg)."""
    radio = """(() => {
      const b = document.evaluate(
        "//input[@type='radio' and @name='postSchedule' and @value='schedule']",
        document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      if (!b) return 'no radio';
      b.click(); return 'radio';
    })()"""
    if _js(mcp, pid, radio) != "radio":
        raise RuntimeError("schedule radio not found")
    _wait(mcp, pid, 800)
    # First pick asks for consent to store the video on TikTok's servers.
    consent = """(() => {
      const b = [...document.querySelectorAll('button')]
        .find(x => (x.innerText || '').trim() === 'Cho phép');
      if (!b) return 'none';
      b.click(); return 'consented';
    })()"""
    if _js(mcp, pid, consent) == "consented":
        _wait(mcp, pid, 800)
        _js(mcp, pid, radio)
    _wait(mcp, pid, 400)
    checked = _js(mcp, pid, "String(document.querySelector(\"input[name='postSchedule'][value='schedule']\")?.checked)")
    if checked not in (True, "true"):
        raise RuntimeError(f"schedule radio did not turn on: {checked!r}")
    _js(mcp, pid, "document.querySelectorAll('.TUXTextInputCore-trailingIconWrapper')[1]?.click()")
    _wait(mcp, pid)

    dd, mm, yyyy = (row.get("Ngày") or "01/01/1970").split("/")
    hh, mi = (row.get("Giờ") or "00:00").split(":")
    target_month = MONTHS_VI[int(mm) - 1]
    year = int(yyyy)
    # React re-renders the calendar between clicks, so drive the loop from the
    # host with a pause after each arrow click instead of one synchronous JS loop.
    found = False
    for _ in range(12):
        raw = _js(mcp, pid, "JSON.stringify({m:document.querySelector('.month-title')"
                            "?.innerText?.trim(),y:document.querySelector('.year-title')"
                            "?.innerText?.trim()})")
        cur = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(cur, dict) and cur.get("m") == target_month and int(cur.get("y") or 0) == year:
            found = True
            break
        clicked = _js(mcp, pid, """(() => {
          const a = [...document.querySelectorAll('.arrow')].find(
            x => x.querySelector('svg')?.style.transform.includes('-90deg'));
          if (!a) return 'no arrow';
          a.click(); return 'clicked';
        })()""")
        if clicked != "clicked":
            break
        _wait(mcp, pid, 400)
    if not found:
        raise RuntimeError("target month not reachable")
    _wait(mcp, pid)
    day = f"""(() => {{
      const d = {int(dd)};
      const el = [...document.querySelectorAll('span.day.valid')]
        .find(e => e.textContent.trim() === String(d));
      if (!el) return 'no day';
      el.click(); return 'day';
    }})()"""
    if _js(mcp, pid, day) != "day":
        raise RuntimeError("day not selectable")
    _wait(mcp, pid)
    _js(mcp, pid, "document.querySelectorAll('.TUXTextInputCore-trailingIconWrapper')[0]?.click()")
    _wait(mcp, pid)
    clock = f"""(() => {{
      const h = '{hh}', m = '{mi}';
      const he = [...document.querySelectorAll('.tiktok-timepicker-left')]
        .find(e => e.textContent.trim() === h);
      const me = [...document.querySelectorAll('.tiktok-timepicker-right')]
        .find(e => e.textContent.trim() === m);
      if (!he || !me) return 'no time';
      he.click(); me.click(); return 'time';
    }})()"""
    if _js(mcp, pid, clock) != "time":
        raise RuntimeError("time not selectable")


def click_publish(mcp, pid):
    """Irreversible. Only called by the driver after its two safety flags."""
    # The button only appears after the uploaded video has been processed.
    mcp.call("browser_wait_for_selector", {
        "profile_id": pid,
        "selector": POST_BUTTON,
        "state": "visible",
        "timeout_ms": 60000,
    })
    expr = f"""(() => {{
      const b = document.evaluate("{POST_BUTTON}", document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      if (!b) return 'no button';
      b.click(); return 'clicked';
    }})()"""
    return _js(mcp, pid, expr)


CONTENT_URL = "https://www.tiktok.com/tiktokstudio/content"


def count_posts(mcp, pid, caption, *, deadline=None):
    """Count caption links on the requested profile's loaded Content page.

    Content can render each LF as one space; accept only that projection or
    the original caption, for both baseline and subsequent observations.
    Unknown observations raise; they must never become a zero baseline.
    """
    if not caption.strip():
        raise RuntimeError("Không thể xác minh caption trống")
    def observe(name, args):
        if deadline is None:
            return mcp.call(name, args)
        if time.monotonic() >= deadline:
            raise TimeoutError("Content observation deadline exceeded")
        return mcp.call(name, args, deadline=deadline)

    nav = observe("browser_navigate", {"profile_id": pid, "url": CONTENT_URL})
    if not isinstance(nav, dict) or nav.get("url", "").split("?")[0].rstrip("/") != CONTENT_URL:
        raise RuntimeError("Không mở được Content hoặc cần đăng nhập")
    ready = """location.origin === 'https://www.tiktok.com' &&
      location.pathname === '/tiktokstudio/content' &&
      document.querySelector('a[data-tt="components_PostInfoCell_a"][href*="/video/"]') !== null"""
    timeout_ms = 30000 if deadline is None else max(1, min(30000, int((deadline - time.monotonic()) * 1000)))
    observe("browser_wait_for_function", {
        "profile_id": pid, "expression": ready, "timeout_ms": timeout_ms,
    })
    needle = json.dumps(caption, ensure_ascii=False)
    expr = f"""(() => {{
      const ready = {ready};
      const caption = {needle};
      const rendered = caption.replace(/\\n/g, ' ');
      const links = [...document.querySelectorAll('a[data-tt="components_PostInfoCell_a"][href*="/video/"]')];
      const ids = new Set(links.filter(a => {{
        const text = a.textContent.trim();
        return text === caption || text === rendered;
      }})
        .map(a => a.getAttribute('href')));
      return JSON.stringify({{ready, count: ids.size}});
    }})()"""
    raw = observe("browser_evaluate", {"profile_id": pid, "expression": expr})
    try:
        result = json.loads(raw) if isinstance(raw, str) else raw
        if (not isinstance(result, dict) or result.get("ready") is not True
                or type(result.get("count")) is not int or result["count"] < 0):
            raise ValueError("invalid observation")
        return result["count"]
    except (ValueError, TypeError) as exc:
        raise RuntimeError("Chưa đọc được danh sách bài Content") from exc


def verify_published(mcp, pid, caption, baseline):
    """True requires an observed increase; None means unverified, never retry.

    Refetch Content for up to 45 seconds: a new card can appear later.
    A URL wait or a returned click is not publication evidence.
    """
    if type(baseline) is not int or baseline < 0:
        return None
    deadline = time.monotonic() + 45
    try:
        while time.monotonic() < deadline:
            count = count_posts(mcp, pid, caption, deadline=deadline)
            if time.monotonic() >= deadline:
                return None
            if count > baseline:
                return True
            time.sleep(min(3, max(0, deadline - time.monotonic())))
    except Exception:
        return None
    return None
