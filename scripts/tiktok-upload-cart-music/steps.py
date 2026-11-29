"""Opt-in music / cart browser steps ported from GemLogin nodes 19-35.

Both functions are OFF by default in driver.py. Each retries a bounded number
of times and raises on failure: a GemLogin throwError=false gate is a hard STOP
here, never a silent pass. No function in this module publishes anything.
"""
import json

# Scout §3 selectors; clicks go through document.evaluate (browser_click is CSS-only).
MUSIC_EDIT = ("//div[contains(@class, 'edit-video-btn')]//button"
              "[@data-button-name='sounds' or contains(normalize-space(.), 'Âm thanh')]")
MUSIC_ITEM = ".MusicPanelMusicItem__operation button"
MUSIC_SEARCH = "//input[contains(@class, 'search-bar-input')]"
AUDIO_NAME = ("//div[contains(@class, 'apply-range-container')]//div["
              "contains(@class, 'audio-name') and not(text()='Add sound')]")
MUSIC_SAVE = "//button[contains(normalize-space(.), 'Lưu') or contains(normalize-space(.), 'Save')]"
CART_ANCHOR = "//div[contains(@class, 'anchor-tag-container')]//button"
PRIMARY_TUX = ('//button[@class="TUXButton TUXButton--default TUXButton--medium '
               'TUXButton--primary"]')
PRODUCT_TAB = ('(//button[@class="TUXButton TUXButton--default TUXButton--medium '
               'TUXButton--primary" or @class="TUXTabBar-itemTitle"])[last()]')
PRODUCT_SEARCH = '//input[@placeholder="Search products" or @class="TUXTextInputCore-input"]'
SEARCH_ICON = '//*[contains(@class, "product-search-icon")]'
PRODUCT_RADIO = '//tr//input[@type="radio"]'
MODAL_NEXT = "(//div[contains(@class, 'common-modal-footer')]//button[not(@disabled)])[2]"
ADD_BTN = ("//div[contains(@class, 'common-modal-footer')]//div["
           "text()='Add' or text()='Thêm']")


def _js(mcp, pid, expression):
    return mcp.call("browser_evaluate", {"profile_id": pid, "expression": expression})


def _wait(mcp, pid, ms=250):
    mcp.call("browser_wait", {"profile_id": pid, "ms": ms})


def _click(mcp, pid, xpath):
    expr = ("(() => { const e = document.evaluate(" + json.dumps(xpath, ensure_ascii=False)
            + ", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;"
              " if (!e) return 'missing'; e.click(); return 'clicked'; })()")
    return _js(mcp, pid, expr)


def _seen(mcp, pid, selector):
    raw = mcp.call("browser_exists", {"profile_id": pid, "selector": selector})
    if isinstance(raw, dict):
        return bool(raw.get("exists"))
    if isinstance(raw, str):
        try:
            return bool(json.loads(raw).get("exists"))
        except (ValueError, AttributeError):
            return raw.strip().lower() == "true"
    return bool(raw)


def _require(mcp, pid, selector, timeout_ms=4000):
    """throwError=false -> hard stop when the element cannot be confirmed."""
    try:
        mcp.call("browser_wait_for_selector", {
            "profile_id": pid, "selector": selector,
            "state": "visible", "timeout_ms": timeout_ms,
        })
    except Exception as exc:
        raise RuntimeError(f"not confirmed: {selector} ({str(exc)[:120]})") from exc


def _closed(mcp, pid, selector, attempts=4, delay_ms=400):
    for _ in range(attempts):
        if not _seen(mcp, pid, selector):
            return True
        _wait(mcp, pid, delay_ms)
    return False


def _dismiss_modals(mcp, pid, attempts=5):
    """Close TikTok's onboarding/content-check overlays before clicking icons."""
    expr = """(() => {
      let n = 0;
      for (let i = 0; i < 5; i++) {
        const ov = document.querySelector('.TUXModal-overlay');
        if (!ov) break;
        const b = [...ov.querySelectorAll('button')]
          .find(x => /Hủy|Đã hiểu/i.test(x.innerText || ''));
        if (!b) break;
        b.click(); n++;
      }
      return n;
    })()"""
    for _ in range(attempts):
        if not _js(mcp, pid, expr):
            break
        _wait(mcp, pid, 300)


def _use_button(random_pick):
    """Adapted to the current UI: each suggested sound has an icon-only Plus button."""
    index = "Math.floor(Math.random() * buttons.length)" if random_pick else "0"
    return f"""(() => {{
      const buttons = [...document.querySelectorAll({json.dumps(MUSIC_ITEM)})]
        .filter(b => b.getAttribute('aria-disabled') !== 'true');
      if (buttons.length) {{ buttons[{index}].click(); return 'used'; }}
      const cards = [...document.querySelectorAll('.music-card-container')];
      cards.forEach(c => c.dispatchEvent(new MouseEvent('mouseover', {{bubbles:true}})));
      const old = [...document.querySelectorAll('.music-card-container .TUXButton')]
        .filter(b => /Use/i.test(b.innerText || ''));
      if (!old.length) return 'none';
      old[{index}].click(); return 'used';
    }})()"""


def apply_music(mcp, pid, value, attempts=3):
    """'yes' -> random sound; 'No'/empty -> skip; other -> search that song."""
    raw = str(value or "").strip()
    if raw.lower() in ("", "no", "0"):
        return "skipped"
    random_pick = raw.lower() in ("yes", "random", "ngẫu nhiên")
    last = ""
    for attempt in range(1, attempts + 1):
        try:
            if _click(mcp, pid, MUSIC_EDIT) != "clicked":
                raise RuntimeError("edit-video button missing")
            _dismiss_modals(mcp, pid)
            _require(mcp, pid, MUSIC_ITEM, 6000)
            if random_pick:
                _wait(mcp, pid, 800)
                if _js(mcp, pid, _use_button(True)) != "used":
                    raise RuntimeError("no random Use button")
            else:
                if not _seen(mcp, pid, MUSIC_SEARCH):
                    raise RuntimeError("named sound search is unavailable in the current UI")

                mcp.call("browser_fill", {"profile_id": pid, "selector": MUSIC_SEARCH, "text": raw})
                _wait(mcp, pid, 1000)
                mcp.call("browser_focus", {"profile_id": pid, "selector": MUSIC_SEARCH})
                mcp.call("browser_press", {"profile_id": pid, "key": "Enter"})
                _wait(mcp, pid, 1500)
                if _js(mcp, pid, _use_button(False)) != "used":
                    raise RuntimeError("no result Use button for search term")
            _dismiss_modals(mcp, pid)
            _require(mcp, pid, AUDIO_NAME)
            if _click(mcp, pid, MUSIC_SAVE) != "clicked":
                raise RuntimeError("editor save button missing")
            if not _closed(mcp, pid, MUSIC_SEARCH):
                raise RuntimeError("music editor did not close after Save")
            return "applied"
        except Exception as exc:
            last = str(exc)
            if attempt < attempts:
                _wait(mcp, pid, 1000)
    raise RuntimeError(f"music failed after {attempts} attempt(s): {last[:160]}")


def apply_cart(mcp, pid, value, attempts=3):
    """Attach a product link. 'No'/empty -> skip. Self-loop 2lhw7dy is capped."""
    product = str(value or "").strip()
    if product.lower() in ("", "no", "0"):
        return "skipped"
    last = ""
    for attempt in range(1, attempts + 1):
        try:
            mcp.call("browser_scroll", {"profile_id": pid, "selector": CART_ANCHOR})
            if _click(mcp, pid, CART_ANCHOR) != "clicked":
                raise RuntimeError("cart anchor button missing")
            _require(mcp, pid, PRIMARY_TUX)
            if _click(mcp, pid, PRIMARY_TUX) != "clicked":
                raise RuntimeError("primary TUXButton missing")
            _click(mcp, pid, PRODUCT_TAB)
            _require(mcp, pid, PRODUCT_SEARCH)
            mcp.call("browser_fill", {"profile_id": pid, "selector": PRODUCT_SEARCH, "text": product})
            mcp.call("browser_focus", {"profile_id": pid, "selector": PRODUCT_SEARCH})
            mcp.call("browser_press", {"profile_id": pid, "key": "Enter"})
            _wait(mcp, pid, 2000)
            if _seen(mcp, pid, SEARCH_ICON):
                _click(mcp, pid, SEARCH_ICON)
                _wait(mcp, pid, 2000)
            _require(mcp, pid, PRODUCT_RADIO)
            if _click(mcp, pid, PRODUCT_RADIO) != "clicked":
                raise RuntimeError("product radio missing")
            _wait(mcp, pid, 1000)
            if _click(mcp, pid, MODAL_NEXT) != "clicked":
                raise RuntimeError("modal footer button missing")
            _require(mcp, pid, ADD_BTN)
            if _click(mcp, pid, ADD_BTN) != "clicked":
                raise RuntimeError("Add button missing")
            if not _closed(mcp, pid, ADD_BTN):
                raise RuntimeError("product modal did not close after Add")
            return "added"
        except Exception as exc:
            last = str(exc)
            if attempt < attempts:
                _wait(mcp, pid, 1000)
    raise RuntimeError(f"cart failed after {attempts} attempt(s): {last[:160]}")
