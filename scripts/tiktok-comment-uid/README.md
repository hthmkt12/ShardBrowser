# tiktok-comment-uid (v0.1)

Read-only ShardBrowser MCP driver ported from the 37-node GemLogin file
"Tool lấy comment và uid người dùng từ url video tiktok.gemlogin".

## Safety ladder

| Invocation | Effect |
| --- | --- |
| `python3 driver.py` (no flags) | **PLAN ONLY** — print resolved rows, profile, limits and flags; zero MCP calls, zero file writes, zero browser actions |
| `python3 driver.py --run` | Open a persistent profile, navigate to public URLs, open/expand comments, read DOM, append the output CSV |

There is deliberately **no** `--post`, `--with-login`, `--account`, `--raw-txt`
or `--output-format xlsx` flag. The driver never likes, comments, follows,
publishes, or types into the comment composer. No email, phone, password,
cookie, token or account-file path is read or accepted. `mcp_client.py` is
imported from `tiktok-scheduler` and mints its JWT at runtime; no token is
stored by this driver.

**Manual login prerequisite:** start the named profile once in the
ShardBrowser UI and log into TikTok by hand. If the page redirects to `/login`
or shows `//div[contains(@class, 'DivLoginBar')]`, the row is stopped with
status `Cần đăng nhập`; the driver will not attempt to log in.

## Input / output

- Input (`--input`, default `sample-comment-urls.csv`) header is exactly
  `Profile,Url_video,Trạng thái`. Rows already `OK` or `Lỗi` are skipped.
  `sample-comment-urls.csv` uses a deliberately fake `@example` video URL —
  illustrative only, no personal data.
- Output (`--output`, default `comments.csv`) header is exactly
  `Url_video,Handle,Comment,Trạng thái`. It is **append + dedupe** on
  `Url_video|Handle|Comment`; existing rows are never overwritten. Re-runs add
  no duplicates.
- Terminal statuses: `OK`, `Không tìm thấy comment`, `Cần đăng nhập`, `Lỗi`.
  Extracted comments get `OK`; a URL-level failure writes one row with empty
  `Handle`/`Comment` and the corresponding status.

## "UID" is only `/@handle`

The GemLogin regex captures `href="/@<uniqueId>"` — a **public handle**, not a
numeric TikTok UID. The source file contains no numeric-UID extraction. This
driver does not invent, resolve or purchase UID data. Numeric UID enrichment
would be a new, explicitly flagged feature, not part of this port.

## Selector checklist (verify live on a logged-in profile)

Quoted from the scout; not live-verified during implementation:

- `//div[contains(@class, 'DivLoginBar')]` — logged-out gate.
- `!location.pathname.includes('/login')` — post-redirect gate after 3000 ms.
- `//button[.//span[@data-e2e="comment-icon"] and .//strong[@data-e2e="comment-count"]]` — comment button.
- `div[class*="DivCommentListContainer"]` — virtualised comment list; `browser_get_html` output is parsed host-side.
- `(//span[contains(text(), 'View') or contains(text(), 'Xem')])[n]` — nth "View/Xem" span (`n` = 1..10), clicked via `document.evaluate(...).singleNodeValue.click()`.
- `//div[@data-e2e='comment-text']//div[@contenteditable='true']` — read-only "panel open" hint; never typed into.
- Regex: `<a href="/@…">…</a>…<span data-e2e="comment-level-[12]">…<p>…</p>`, with tags stripped and HTML entities unescaped for CSV safety.

## Bounded gates (GemLogin `throwError:false`)

Every such gate is explicit: `_require` (hard, raises) or `_require_soft`
(bounded poll, caller handles `False`). Missing comment button -> `Lỗi`.
Missing nth View span -> stop expanding. Login bar at any step -> `Cần đăng
nhập`. Comment composer absence -> recorded hint, never a silent pass that
would write a comment. GemLogin's "click anyway" fallback on the comment
button and its unbounded `retryCount=10` spam branch are intentionally dropped.

## Deferred

Numeric UID, automated login, raw `Result.txt` mirror, XLSX output, orphan
Excel/initialiser nodes, human-like input/captcha handling, and any bulk or
high-volume harvesting.

## Files

`driver.py` (CLI, profile loop), `steps.py` (selectors, helpers, extraction),
`csv_io.py` (CSV load/append/dedupe), `sample-comment-urls.csv`, this README.
`mcp_client.py` is imported, not copied.
