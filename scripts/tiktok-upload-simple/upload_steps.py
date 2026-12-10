"""Bounded upload / caption / publish helpers for the 20-node GemLogin
bulk immediate-post workflow.

Selectors are quoted from the scout handoff (scout-gemlogin-upload.md). Nothing
in this module publishes on its own: click_publish is called only by the driver
after BOTH --post and --confirm-selectors are set.
"""
import json
from pathlib import Path
import sys

# Use the same observation contract as scheduler and cart/music.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tiktok-scheduler"))
from publish_steps import apply_visibility, count_posts, verify_published  # noqa: E402,F401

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
CAPTION_CSS = "div.public-DraftEditor-content[contenteditable='true']"
# Upload completion control: ArrowRepeat plus its rendered English/Vietnamese label.
REPLACE_MARKER = (
    '//button[.//span[@data-icon="ArrowRepeat"] '
    'and (normalize-space(.)="Replace" or normalize-space(.)="Thay thế")]'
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

    Returns True once the caption editor appears, allowing form preparation.
    This is not upload readiness; the driver must still require upload_done.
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
    """Replace Draft.js content through real keyboard events, then read it back."""
    validate_caption(caption)
    # Draft.js keeps old blocks when Playwright fill is applied to the
    # contenteditable; select/delete first, then insert text into the focused
    # editor so React receives the same input path as a user.
    mcp.call("browser_click", {"profile_id": pid, "selector": CAPTION_CSS})
    mcp.call("browser_press", {"profile_id": pid, "key": "Control+A"})
    mcp.call("browser_press", {"profile_id": pid, "key": "Backspace"})
    mcp.call("browser_type", {"profile_id": pid, "selector": CAPTION_CSS,
                                "text": caption, "delay_ms": 20})
    # Blur without Enter: Enter can accept a hashtag suggestion or submit text.
    mcp.call("browser_press", {"profile_id": pid, "key": "Tab"})
    _wait(mcp, pid, 500)
    observed = read_form(mcp, pid).get("caption")
    if observed != caption:
        raise RuntimeError(f"Caption đọc lại không khớp sheet: {observed!r}; kiểm tra giới hạn ký tự và editor, không đăng")


def validate_caption(caption):
    if not isinstance(caption, str) or not caption.strip():
        raise ValueError("Caption phải là văn bản không trống trong cột Nội dung")
    if any(ord(c) < 32 and c != "\n" or 0xD800 <= ord(c) <= 0xDFFF for c in caption):
        raise ValueError("Caption chứa ký tự điều khiển không hỗ trợ; dùng xuống dòng LF trong sheet")
    return caption


def read_form(mcp, pid):
    """Read rendered controls, never infer success from a setter response."""
    expr = f"""(() => {{
      const editors = document.querySelectorAll('.public-DraftEditor-content[contenteditable="true"]');
      const triggers = document.querySelectorAll('[data-e2e="video_visibility_container"] button.Select__trigger');
      const radios = [...document.querySelectorAll('input[name="postSchedule"]')];
      const now = radios.find(x => x.value === 'post_now');
      const schedule = radios.find(x => x.value === 'schedule');
      const button = document.evaluate({json.dumps(POST_BUTTON)}, document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      return JSON.stringify({{
        upload: location.origin === 'https://www.tiktok.com' && location.pathname === '/tiktokstudio/upload',
        caption: editors.length === 1 && editors[0].getClientRects().length ? (editors[0].innerText || '') : null,
        audience: triggers.length === 1 && triggers[0].getClientRects().length ? triggers[0].innerText.trim() : null,
        immediate: radios.length === 2 && !!now && !!schedule && now.checked &&
          now.getAttribute('aria-checked') === 'true' && !schedule.checked &&
          schedule.getAttribute('aria-checked') === 'false',
        ready: !!button && !!button.getClientRects().length && button.getAttribute('aria-disabled') !== 'true' && button.getAttribute('data-loading') !== 'true'
      }});
    }})()"""
    raw = _js(mcp, pid, expr)
    state = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(state, dict):
        raise RuntimeError("Không đọc được form upload; không đăng")
    return state


def verify_form(mcp, pid, caption):
    state = read_form(mcp, pid)
    if (state.get("upload") is not True or state.get("caption") != caption
            or state.get("audience") not in ("Mọi người", "Everyone", "Public")
            or state.get("immediate") is not True or state.get("ready") is not True):
        raise RuntimeError("Form chưa khớp caption / Mọi người / Bây giờ hoặc chưa sẵn sàng; không đăng")
    return state


def prepare_form(mcp, pid, caption):
    fill_caption(mcp, pid, caption)
    # Existing shared helper selects value 0; verify its rendered label below.
    selected = apply_visibility(mcp, pid, "Mọi người")
    # MCP decodes the JSON scalar string "0" into the integer 0.
    if not (selected == "0" or type(selected) is int and selected == 0):
        raise RuntimeError("Không chọn được Mọi người; không đăng")
    result = _js(mcp, pid, """(() => {
      const now = document.querySelector('input[name="postSchedule"][value="post_now"]');
      if (!now || now.disabled) return false;
      now.click(); return true;
    })()""")
    if result is not True:
        raise RuntimeError("Không chọn được Bây giờ; không đăng")
    _wait(mcp, pid, 500)


def check_publish_form(mcp, pid, caption):
    """Same settled-form gate for dry-run and publish, after upload readiness."""
    mcp.call("browser_wait_for_selector", {
        "profile_id": pid, "selector": POST_BUTTON,
        "state": "visible", "timeout_ms": 60000,
    })
    verify_form(mcp, pid, caption)
    _wait(mcp, pid, 500)
    state = verify_form(mcp, pid, caption)
    print(f"  form confirmed: caption={state['caption']!r}; audience={state['audience']}; timing=Bây giờ")
    return state


def upload_done(mcp, pid, marker, timeout_ms=30000):
    """Require a current-upload marker; never infer readiness from Đăng.

    A missing/changed marker and an MCP/tool failure both stop the workflow. In
    particular, an enabled post button can belong to a restored draft and is
    only checked later as a final form control, never as upload readiness.
    """
    mcp.call("browser_wait_for_selector", {
        "profile_id": pid, "selector": marker,
        "state": "visible", "timeout_ms": timeout_ms,
    })
    return True


def click_publish(mcp, pid):
    """Irreversible. Only the driver may call it, after its two safety flags."""
    expr = f"""(() => {{
      const b = document.evaluate({json.dumps(POST_BUTTON)}, document, null,
        XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
      if (!b) return 'no button';
      b.click(); return 'clicked';
    }})()"""
    return _js(mcp, pid, expr)
