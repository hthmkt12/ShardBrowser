"""Bounded upload / caption / publish helpers for the 20-node GemLogin
bulk immediate-post workflow.

Selectors are quoted from the scout handoff (scout-gemlogin-upload.md). Nothing
in this module publishes on its own: click_publish is called only by the driver
after BOTH --post and --confirm-selectors are set.
"""
import json

UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload?from=webapp"
CONTENT_URL = "https://www.tiktok.com/tiktokstudio/content"

# GemLogin alvmy3v / 7eqrwrp: upload-stage BUTTON (needs live confirmation).
UPLOAD_STAGE_BUTTON = (
    '//button[@role="button" and contains(@class, "upload-stage-btn")]'
)
# Driver-proven target for browser_set_files; the GemLogin targets the button.
FILE_INPUT = "input[type=file]"
# GemLogin 5e31gvn: caption editor (identical to tiktok_schedule.CAPTION).
CAPTION = (
    "//div[contains(@class, 'public-DraftEditor-content') "
    "and @contenteditable='true']"
)
# GemLogin 5vj4zpl: "Replace" marker = upload processed (locale sensitive).
REPLACE_MARKER = (
    '//button[.//span[@data-icon="ArrowRepeat"] '
    'and .//div[contains(text(), "Replace")]]'
)
# GemLogin 3l42gkl: final Đăng button. Kept behind the two publish flags.
POST_BUTTON = (
    "//button[@data-e2e='post_video_button' and @aria-disabled='false' "
    "and @data-loading='false' and .//div[contains(text(), 'Đăng') "
    "or contains(text(), 'Lên lịch')]]"
)


def _js(mcp, pid, expression):
    return mcp.call("browser_evaluate", {"profile_id": pid, "expression": expression})


def _wait(mcp, pid, ms=250):
    mcp.call("browser_wait", {"profile_id": pid, "ms": ms})


def open_upload_page(mcp, pid):
    """Navigate to the upload URL, then check login after the redirect settles."""
    mcp.call("browser_navigate", {"profile_id": pid, "url": UPLOAD_URL})
    # TikTok redirects to /login before the page settles; checking right after
    # navigate reads the pre-redirect document. Do not wait for networkidle.
    _wait(mcp, pid, 3000)
    raw = _js(mcp, pid, "!location.pathname.includes('/login')")
    return raw.strip().lower() == "true" if isinstance(raw, str) else bool(raw)


def set_video(mcp, pid, video_path, attempts=3):
    """Bounded port of GemLogin alvmy3v + its UNBOUNDED fallback edge.

    Returns True once the caption editor appears (proof the file was accepted).
    The GemLogin loop retries a new random video forever; here retries are
    capped and a failed upload never leads to a publish.
    """
    last = ""
    for attempt in range(1, attempts + 1):
        try:
            mcp.call("browser_wait_for_selector", {
                "profile_id": pid, "selector": FILE_INPUT,
                "state": "attached", "timeout_ms": 20000,
            })
            mcp.call("browser_set_files", {
                "profile_id": pid, "selector": FILE_INPUT,
                "paths": [str(video_path)],
            })
            mcp.call("browser_wait_for_selector", {
                "profile_id": pid, "selector": CAPTION,
                "state": "visible", "timeout_ms": 30000,
            })
            return True
        except Exception as exc:
            last = str(exc)
            if attempt < attempts:
                _wait(mcp, pid, 1000)
    print(f"  upload failed after {attempts} attempt(s): {last[:200]}")
    return False


def fill_caption(mcp, pid, caption):
    """browser_fill clears the editor, so GemLogin's Ctrl+A/Delete is redundant."""
    mcp.call("browser_fill", {"profile_id": pid, "selector": CAPTION, "text": caption})


def upload_done(mcp, pid, marker, timeout_ms=30000):
    """Bounded gate on the GemLogin 'Replace' marker (node 5vj4zpl).

    GemLogin sets throwError:false, which silently passes when the marker is
    absent. Here an unconfirmed marker is a hard STOP before publish.
    """
    try:
        mcp.call("browser_wait_for_selector", {
            "profile_id": pid, "selector": marker,
            "state": "visible", "timeout_ms": timeout_ms,
        })
        return True
    except Exception as exc:
        print(f"  upload-done marker not confirmed: {str(exc)[:160]}")
        return False


def click_publish(mcp, pid):
    """Irreversible. Only the driver may call it, after its two safety flags."""
    mcp.call("browser_wait_for_selector", {
        "profile_id": pid, "selector": POST_BUTTON,
        "state": "visible", "timeout_ms": 60000,
    })
    expr = f"""(() => {{
      const b = document.evaluate({json.dumps(POST_BUTTON)}, document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      if (!b) return 'no button';
      b.click(); return 'clicked';
    }})()"""
    return _js(mcp, pid, expr)


def count_posts(mcp, pid, caption):
    """How many posts in Content manager carry this exact caption."""
    mcp.call("browser_navigate", {"profile_id": pid, "url": CONTENT_URL})
    _wait(mcp, pid, 2000)
    needle = json.dumps(caption, ensure_ascii=False)
    expr = f"""(() => {{
      const t = document.body.innerText, n = {needle};
      let c = 0, i = 0;
      while ((i = t.indexOf(n, i)) >= 0) {{ c++; i += n.length; }}
      return JSON.stringify({{ count: c }});
    }})()"""
    raw = _js(mcp, pid, expr)
    if isinstance(raw, dict):
        return int(raw.get("count", 0))
    try:
        return int(json.loads(raw).get("count", 0))
    except (ValueError, TypeError, AttributeError):
        return 0


def verify_published(mcp, pid, caption, baseline):
    """A returned 'clicked' is not proof; only a new post in Content is."""
    try:
        mcp.call("browser_wait_for_url", {
            "profile_id": pid, "url": "tiktokstudio/content", "timeout_ms": 30000,
        })
    except Exception:
        return False
    return count_posts(mcp, pid, caption) > baseline
