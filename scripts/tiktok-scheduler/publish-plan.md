# Publish & scheduling plan — extracted from `auto-dat-lich-dang-video-tiktok.gemlogin`

Source (read-only): `/home/hth/.config/orca/agent-session-attachments/c47e956d-ff5c-4d06-92e2-54f5299758b8/auto-dat-lich-dang-video-tiktok.gemlogin`
Parsed with `python3/json`: Drawflow `drawflow.nodes` = 138, `drawflow.edges` = 133; workflow name `AutoTiktok-Gem`, version `1.0.0`. Main reachable component is rooted at trigger `k431idi`; several publish-looking nodes (`if76kj9`, `pokxaub`, `26ad7vz`, `498lmt2`, `y6in4y5`, `5mhukqw`, `0pmp9xi`/`akyd8yr`) are disconnected leftovers.

Target: `scripts/tiktok-scheduler/tiktok_schedule.py` (existing dry-run driver). This document is analysis only — no launcher, no publish, no commit.

---

## 1. Exact selectors and node ids (quoted from the .gemlogin file)

### 1.1 Post-now / final publish button

* `nk38y4g` — `element-exists` gate, `findBy: xpath`, `tryCount: "10"`, `timeout: "5000"`, `throwError: false`:
  `//button[@data-e2e='post_video_button' and @aria-disabled='false' and @data-loading='false' and .//div[contains(text(), 'Đăng') or contains(text(), 'Lên lịch')]]`
* `625oq58` — `event-click`, description `nút đăng ngay sáng`, `selectOption: leftClick`, `delay: "5000"`, same selector verbatim. Its `output-1` → `f4hf720` (`Đăng thành công`), `output-fallback` → `hh87s9n`.
* `7v8a74f` — `element-exists` gate on the scheduled branch (`tryCount: "10"`, `timeout: "5000"`), same selector verbatim.
* `i2oalkd` — `event-click`, description `nút đặt lịch`, same selector verbatim, `delay: "5000"`. Its `output-1` → `rcog7rq` (`Đã lên lịch`), `output-fallback` → `hh87s9n`.
* Disconnected leftovers (quoteable but not on the live path):
  * `if76kj9` — `event-click`, description `nút đăng ngay`: `//button[@data-e2e='post_video_button']`, `delay: "5000"`.
  * `pokxaub` — `event-click`, description `nút đặt lịch`: `//button[@data-e2e="post_video_button" and (.//div[contains(text(), "Lên lịch")] or .//div[contains(text(), "Schedule")])]`, `delay: "5000"`.

Note: the connected button check accepts either label (`Đăng` **or** `Lên lịch`); only the leftover `pokxaub` checks `Schedule` in English.

### 1.2 Schedule radio

* `3p3any1` — `element-exists`, description `nút lên lịch`, `findBy: xpath`, `tryCount: "3"`, `timeout: "1500"`, `throwError: false`:
  `//input[@type='radio' and @name='postSchedule' and @value='schedule']`
  Its `output-1` → `p4b2tfg`. There is no `output-fallback` edge — a missing radio stops this branch.
* The same XPath is re-evaluated inside `p4b2tfg` (JS, `context: website`) to click the radio:
  `document.evaluate("//input[@type='radio' and @name='postSchedule' and @value='schedule']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue; radioBtn?.click();`

### 1.3 Timepicker / date selection — all selectors in `p4b2tfg` (`javascript-code`, description `chọn mở timepicker rồi chọn ngày giờ thêm dk cách 20 phút`, `timeout: "30000"`, `delay: "5000"`)

* Open calendar (date field trailing icon): `document.querySelectorAll('.TUXTextInputCore-trailingIconWrapper')[1]?.click();`
* Month/year read-out: `document.querySelector('.month-title')?.innerText?.trim()`, `document.querySelector('.year-title')?.innerText?.trim()`.
* Month names (hardcoded Vietnamese): `'Tháng Một','Tháng Hai','Tháng Ba','Tháng Tư','Tháng Năm','Tháng Sáu','Tháng Bảy','Tháng Tám','Tháng Chín','Tháng Mười','Tháng Mười Một','Tháng Mười Hai'`.
* Next-month arrow: `document.querySelectorAll('.month-header-wrapper .arrow')[1]?.click(); // mũi tên phải`. Guards `goNextMonth` / `sameMonth`.
* Day pick: `document.querySelectorAll('span.day.valid')`, match `el.textContent.trim() === String(parseInt(dd))` then `el.click()`; failure warns `⚠️ Không tìm thấy ngày hợp lệ.` and calls `NextBlock()`.
* Open time picker: `document.querySelectorAll('.TUXTextInputCore-trailingIconWrapper')[0]?.click();`
* Hour pick: `document.querySelectorAll('.tiktok-timepicker-left')`, match trimmed text `hh`; minute pick: `document.querySelectorAll('.tiktok-timepicker-right')`, match trimmed text `mi`.
* Nested timings: `setTimeout(..., 250)` calendar, `setTimeout(..., 250)` day, `setTimeout(..., 300)` hour/minute.

### 1.4 Caption field

* `p2hm2zk` — `event-click`, description `vùng nhập nội dung`, `findBy: xpath`, `delay: "3000"`, `waitForSelector: false`, `waitSelectorTimeout: 5000`:
  `//div[contains(@class, 'public-DraftEditor-content') and @contenteditable='true']`
  (identical to `CAPTION` in `tiktok_schedule.py`).
* `1q3bo2e` — `delay`, `time: "5000,7000"` (before clicking caption).
* `9bv5s20` — `press-key`, `keys: "Control,a"`, `action: press-key`, `findBy: cssSelector`, description `Ctrl+A bôi đen tên video`.
* `b2tq0fy` — `press-key`, `action: multiple-keys`, `keysToPress: "{{variables.noidung}}"`, `level: Browser`, `pressTime: "50"`, `delay: "2000"`, description `nội dung`.
  `noidung` ← sheet column `Nội dung` (`t3z92y8`). GemLogin types the caption with keystrokes; the Python driver uses `browser_fill`.

### 1.5 Visibility dropdown — `srf8r8v` (`javascript-code`, description `chọn người có thể xem`, `timeout: "20000"`, `delay: "1000"`)

Verbatim mapping and selectors:

```js
const visibilityMap = {
  "Follower": "0",
  "Bạn bè": "2",
  "Chỉ mình bạn": "1"
};
const visibility = RefData('variables', 'nguoicothexem')?.trim();
const targetValue = visibilityMap[visibility] || "0";
const container = document.querySelector('[data-e2e="video_visibility_container"]');
const dropdownBtn = container.querySelector('button.Select__trigger');
dropdownBtn.click();
const options = document.querySelectorAll('[role="option"]');
const val = opt.getAttribute('data-value')?.replace(/"/g, '');
```

Default when unmapped: `"0"`. `nguoicothexem` ← sheet column `Người có thể xem` (`t3z92y8`). `3m0qlf1` additionally tests `{{variables.nguoicothexem}} eq "Chỉ mình bạn"`.

### 1.6 Comment checkbox — `ktpjbjf` (`javascript-code`, description `chọn cho phép bình luận hay ko`, `timeout: "20000"`, `delay: "1000"`)

Verbatim selectors and rule:

```js
const expandMoreBtn = document.querySelector('[data-e2e="advanced_settings_container"].collapsed .more-btn');
if (expandMoreBtn) expandMoreBtn.click();
const allowComment = RefData('variables', 'chophepbinhluan')?.trim().toLowerCase() === 'x';
const checkboxLabel = Array.from(document.querySelectorAll('[data-e2e="user_perm_container"] label')).find(label => {
  return label.innerText?.toLowerCase().includes('bình luận') || label.innerText?.toLowerCase().includes('comment');
});
const checkbox = checkboxLabel.querySelector('input[type="checkbox"]');
if (checkbox && checkbox.checked !== allowComment) checkbox.click();
```

Warn text `Không tìm thấy checkbox bình luận`. `chophepbinhluan` ← sheet column `Cho phép bình luận` (`t3z92y8`); only exact `x` (case-insensitive after trim) enables comments.

---

## 2. Decision guards and their values

### 2.1 Where `diffMin` / `diffDay` are set — `p4b2tfg` (JS)

```js
const ngaydatlich = RefData('variables', 'ngaydang'); // "dd/MM/yyyy"
const giodatlich  = RefData('variables', 'giodang');  // "HH:mm"
const [dd, mm, yyyy] = (ngaydatlich || '').split('/');
const [hh, mi] = (giodatlich || '00:00').split(':');
const target = new Date(parseInt(yyyy), parseInt(mm)-1, parseInt(dd), parseInt(hh), parseInt(mi));
const now = new Date();
const diffMin = (target - now) / 60000;
const diffDay = (target - now) / (1000 * 60 * 60 * 24);
SetVariable('diffMin', diffMin);
SetVariable('diffDay', diffDay);
```

`ngaydang` / `giodang` ← sheet columns `Ngày` / `Giờ` via `t3z92y8`. In-JS guards run before the radio is clicked:

* `// ===== CASE 0: LỖI nếu > 1 tháng =====` → `if (diffDay > 30) { console.warn('❌ Đặt lịch vượt quá 1 tháng (TikTok không cho phép).'); NextBlock(); return; }`
* `// ===== CASE 1: Đăng ngay nếu thời gian < 20 phút =====` → `if (diffMin < 20) { console.warn('⏱ Thời gian < 20 phút, bỏ qua đặt lịch.'); NextBlock(); return; }`
* `// ===== CASE 2: Đặt lịch =====` → only here does the radio click and date/time selection run.

### 2.2 Re-check as workflow conditions — `om8d8jv` (`conditions`, fed by `p4b2tfg-output-1`)

| condition name | item (quoted) | handle → next node | outcome |
|---|---|---|---|
| `diffMin<20` | `{{variables.diffMin}}` `lt` `20` | `om8d8jv-output-LeFWkSnRlDNDEllkV5NeC` → `g61pl8h` → `nk38y4g` → `625oq58` | post now |
| `diffDay>30` | `{{variables.diffDay}}` `gt` `30` | `om8d8jv-output-pcsJTPr9FHrADOtYGz-CE` → `r0o8zdw` → `vaav659` → `8odf9cn` → `8mtqpul` | error / schedule-failure |
| fallback | neither matches | `om8d8jv-output-fallback` → `7v8a74f` → `i2oalkd` → `rcog7rq` → `mxg1adz` → `1xldlrq` | schedule |

Note values: `20` minutes, `30` days. `g61pl8h` sets `loidatlich = "Thời gian đặt lịch đã qua nên sẽ đăng ngay"`; `r0o8zdw` sets `loidatlich = "Đặt lịch vượt quá 1 tháng so với hiện tại TikTok không cho phép"`.

### 2.3 Other guards on the same path (cite, do not merge with the two above)

* `3m0qlf1` (`conditions`, description `Xem có chọn lên lịch không`), in ← `ktpjbjf`:
  * `EshikcugjuzLLFvuKf1ON` name `Đăng chế độ Chỉ mình bạn`: `{{variables.nguoicothexem}} eq "Chỉ mình bạn"` → `nk38y4g` (post now).
  * `YyEnEzakOiLcAX-kqrE4C` name `Có chọn lên lịch`: `{{variables.datlich}} eq "x"` → `3p3any1` → `p4b2tfg`.
  * `3m0qlf1-output-fallback` → `nk38y4g` (post now). So scheduling only runs when `Đặt lịch == x` **and** visibility is not `Chỉ mình bạn`. `datlich` ← sheet column `Đặt lịch` (`t3z92y8`).
* `szq4whi` (`javascript-code`) builds `timestampDang = Date.parse(ngayISO)` from `${yyyy}-${mm}-${dd}T${giodang}:00` and `timestampHienTai = now.getTime()`; `xhbq0l6` (`conditions`, description `xét thời gian bài đăng`) tests `{{variables.timestampHienTai}} gte {{variables.timestampDang}}` **and** `{{variables.datlich}} eq "x"`, then `tge8otj` tests `{{variables.trangthai}} eq "Chưa đăng"` or `eq ""`.
* `t0n54ce` (`conditions`) tests `data#exists variables@loidatlich` ("có lỗi đặt lịch") after post-now status write; `xbaehbu` (`delete-data`, description `loidatlich`) clears it.

---

## 3. Sheet write-back: columns I / J / K and row offset

### 3.1 Cells and row

All `excel` blocks are `type: update`, `refKey: postFB`, `path: {{variables.path_file_excel}}`, `valueInputOption: RAW`, `dataFrom: custom`, `customData: [[...]]`. Sheet name is trigger parameter `name_sheet_tiktok`, default `Lịch đăng Tiktok` (`k431idi`).

* Status → column I: `range: "{{variables.name_sheet_tiktok}}!I{{variables.ô sheet}}:I{{variables.ô sheet}}"`.
* Note → column J: `range: "{{variables.name_sheet_tiktok}}!J{{variables.ô sheet}}:J{{variables.ô sheet}}"`.
* Login/key error note → column K: `range: "{{variables.name_sheet_tiktok}}!K3:K3"` — **fixed row 3**, not the row offset (`10abt4g`, `m8ihv1i`, plus disconnected `y6in4y5`, `5mhukqw`).

Row offset `ô sheet`: set in `mfywoza`, `p2nnx3o`, `syi302l` as `{{loopData.loop_sheet_tiktok.$index}}` (description `lấy index dòng trong sheet`); then `w6cgp0j` / `fifywnz` / `2ref5zq` are `increase-variable` with `variableName: "ô sheet"`, `increaseBy: "2"`. So the written Excel row is `$index + 2` (header row + 1-based numbering). Descriptions say `tăng biến ô sheet lên 1 để đúng ô hiện tại` — the literal value is **2**, not 1; keep the literal. The loop is `kl8pq3n` (`loop-data`, `loopId: loop_sheet_tiktok`, `startIndex: "0"`, `referenceKey: postTiktok`).

The Python driver's `save_row(path, index, status, note)` already writes `r = index + 2` for `.xlsx` and columns `Trạng thái` / `Ghi chú` (I/J) for `.csv` — consistent with the source.

### 3.2 Values written

| outcome | I (Trạng thái) | J (Ghi chú) | nodes |
|---|---|---|---|
| post-now success | `Đăng thành công` (`f4hf720` sets `trangthai`) | `Đăng vào lúc:  {{variables.hoan_thanh_luc}}` (`aa2frxm`) or `{{variables.loidatlich}}. Đăng vào lúc:  {{variables.hoan_thanh_luc}}` (`obay16n`, when `t0n54ce` finds `loidatlich`) | `f4hf720` → `5r809lu` → `t0n54ce` → `aa2frxm`/`obay16n` |
| schedule success | `Đã lên lịch` (`rcog7rq` sets `trangthai`) | `Đặt lịch thành công vào lúc:  {{variables.hoan_thanh_luc}}` (`1xldlrq`) | `rcog7rq` → `mxg1adz` → `1xldlrq` |
| publish failure | `Đăng thất bại` (`hwb26vj` sets `trangthai`; `g6jf56s` writes `{{variables.trangthai}}`) | no I/J note on that branch; click fallback writes `Video chưa hoàn tất tải lên` (`hh87s9n`) | `625oq58-output-fallback` / `i2oalkd-output-fallback` → `hh87s9n` |
| schedule failure (>30 days) | `Đặt lịch thất bại` (`vaav659` sets `trangthai`; `8odf9cn` writes `{{variables.trangthai}}`) | `{{variables.loidatlich}}. Vào lúc:  {{variables.hoan_thanh_luc}}` (`8mtqpul`) | `r0o8zdw` → `vaav659` → `8odf9cn` → `8mtqpul` |
| schedule failure (`1p2njgl` branch) | literal `Đặt lịch thất bại` (`m8mnme0`) | — | `1p2njgl-output-YyEnEzakOiLcAX-kqrE4C` → `m8mnme0` |
| upload failure | — | `Không thể tải lên video` (`f7nja7k`) | `rlmegq5-output-fallback` → `f7nja7k` |
| login / key error | — | `{{variables.loidangnhap}},  lúc {{variables.dangnhaploiluc}}` (`10abt4g`) / `{{variables.loikey}}, lúc {{variables.loiluc}}` (`m8ihv1i`), both **K3** | error branches |

Timestamp format in all J notes: `hoan_thanh_luc = {{$date("DD-MM-YYYY")}}-{{$replace([$date("HH:mm:ss")], " $", "")}}` (`f4hf720`, `rcog7rq`, `vaav659`).

Internal inconsistencies to preserve as-is unless the owner confirms: `vaav659` description says `set trạng thái là "Đã lên lịch"` but value is `Đặt lịch thất bại`; `m8ihv1i`/`10abt4g` hardcode `K3` while all other writes use `ô sheet`; `8odf9cn` writes `{{trangthai}}` while `m8mnme0` writes a literal.

---

## 4. Minimal mapping to `scripts/tiktok-scheduler/tiktok_schedule.py`

The driver calls the same ShardBrowser MCP server as `tools.shardx.*` via `mcp.call("<tool>", args)` (`mcp_client.py`). Keep the existing profile/navigate/upload/caption dry-run sequence; add only the publish/scheduling tail.

| GemLogin block (node) | shardx MCP call in the Python driver |
|---|---|
| `k431idi` trigger params `path_file_excel`, `name_sheet_tiktok` | local `load_rows` / `save_row`; no browser call |
| `ofuxpgb` `excel get` + `kl8pq3n` `loop-data` | `for i, row in enumerate(rows):` in `main()` |
| `t3z92y8` `insert-data` (row → variables) | `row.get(...)` dict lookups |
| `xocxzlq`/`qhvgumg` etc. login + `s02y7tc` `open-url` (`https://www.tiktok.com/tiktokstudio/upload`) | `mcp.call("find_profile_by_name" / "create_profile" / "start_profile")`, `browser_navigate`, `browser_wait_for_load`, `browser_wait`, `browser_evaluate` (already present in `process()`) |
| `rlmegq5` `upload-file` (`//button[@data-e2e='select_video_button']`) | `browser_wait_for_selector(FILE_INPUT)` + `browser_set_files` (already present; `FILE_INPUT = "input[type=file]"`) |
| `p2hm2zk` click + `9bv5s20` Ctrl+A + `b2tq0fy` type | `browser_fill(CAPTION, text)` (already present); `browser_press(key="Control+A")` + `browser_type` only if `browser_fill` proves insufficient |
| `srf8r8v` visibility JS | `browser_evaluate` with the quoted JS, after `browser_wait` (no new dependency) |
| `ktpjbjf` comment JS | `browser_evaluate` with the quoted JS; `browser_set_checkbox` is an alternative once the checkbox is identified |
| `3m0qlf1` (`datlich == x`, `nguoicothexem == Chỉ mình bạn`) | local `if` on `row["Đặt lịch"]` / `row["Người có thể xem"]` (no browser call) |
| `3p3any1` `element-exists` schedule radio | `browser_exists` or `browser_wait_for_selector` with the quoted XPath, `timeout_ms=1500` |
| `p4b2tfg` diffMin/diffDay + radio + calendar/timepicker JS | local `datetime.strptime` diff (`diffMin`, `diffDay`) + `browser_evaluate` for radio/date/time; `browser_wait(ms=250/300)` only if the in-page `setTimeout` chain is not awaited |
| `om8d8jv` conditions | local `if` guards: `diffMin < 20` → post-now, `diffDay > 30` → error, else schedule |
| `nk38y4g` / `7v8a74f` `element-exists` publish button | `browser_wait_for_selector` with the quoted XPath, then `browser_exists` |
| `625oq58` / `i2oalkd` `event-click` publish button | `browser_click` (or `browser_evaluate` `.click()` fallback) — **must stay behind `--post`** |
| `f4hf720`, `rcog7rq`, `vaav659`, `hwb26vj`, `g61pl8h`, `r0o8zdw` `insert-data` | local status/note strings passed to `save_row` |
| `5r809lu`, `mxg1adz`, `aa2frxm`, `1xldlrq`, `8odf9cn`, `8mtqpul`, `m8mnme0`, `hh87s9n`, `10abt4g`, `m8ihv1i` `excel update` | `save_row(path, i, status, note)` — already called only `if args.post:` |
| `1q3bo2e`, `d5589mx`, `szq4whi`, `xhbq0l6`, `tge8otj`, `t0n54ce`, `xbaehbu` | fold into local guards/timestamps; `browser_wait` for the `5000,7000` delay |

**Flag gate:** the only irreversible step is the click on `//button[@data-e2e='post_video_button' ...]` (`625oq58` post-now / `i2oalkd` schedule). It, and the sheet write-back, stay inside `if args.post:` in `main()`/`process()`, exactly as `tiktok_schedule.py` already does. Everything else (navigate, upload, caption, visibility, comment, schedule form, dry-run detection) is safe to run without `--post`.

Minimal change set: add visibility/comment `browser_evaluate` calls, the local `diffMin`/`diffDay` gate, the schedule-form `browser_evaluate`, and the final `browser_click` under `args.post`; no new tools, no new files.

---

## 5. Selectors needing live verification after the owner logs in

Do not guess these; verify in the logged-in profile before enabling `--post`:

1. `//button[@data-e2e='post_video_button' ...]` (`625oq58`, `i2oalkd`, `nk38y4g`, `7v8a74f`) — label text may be `Đăng`, `Lên lịch`, `Schedule`, or localized; `aria-disabled`/`data-loading` attributes and `data-e2e` may change. `browser_click` is documented as CSS-selector based, while these are XPath — verify that the MCP accepts XPath for `browser_click`/`browser_wait_for_selector` (the existing `CAPTION` XPath with `browser_fill` suggests it does).
2. `//input[@type='radio' and @name='postSchedule' and @value='schedule']` (`3p3any1`) — confirm the radio still exists and that clicking it reveals the date/time fields; the block has no fallback edge.
3. `.TUXTextInputCore-trailingIconWrapper` index `[1]` (date) and `[0]` (time), `.month-title`, `.year-title`, `.month-header-wrapper .arrow`, `span.day.valid`, `.tiktok-timepicker-left`, `.tiktok-timepicker-right` — all generated class names and the Vietnamese month strings are version/locale sensitive; confirm icon order and month name rendering.
4. `[data-e2e="video_visibility_container"]`, `button.Select__trigger`, `[role="option"]`, `data-value` values `0`/`1`/`2`, and the sheet labels `Follower`/`Bạn bè`/`Chỉ mình bạn` — confirm actual option values; unknown labels silently fall back to `0`.
5. `[data-e2e="advanced_settings_container"].collapsed .more-btn`, `[data-e2e="user_perm_container"] label`, `input[type="checkbox"]`, and the label text `bình luận`/`comment` — confirm the advanced panel toggle and checkbox state semantics.
6. `//div[contains(@class, 'public-DraftEditor-content') and @contenteditable='true']` and `input[type=file]` — confirm still valid for the current TikTok Studio upload page; the existing driver already assumes them.
7. `ô sheet` row offset `$index + 2` and the hardcoded `K3:K3` login-error cell — confirm against the owner's actual sheet before enabling write-back.

---

## Evidence index (node ids)

`k431idi` trigger params · `ofuxpgb`/`kl8pq3n` sheet+loop · `t3z92y8` row→vars · `zi2ugcz` loop-name · `mfywoza`/`p2nnx3o`/`syi302l` `ô sheet` · `w6cgp0j`/`fifywnz`/`2ref5zq` +2 · `szq4whi` timestamps · `xhbq0l6` time guard · `tge8otj` status guard · `hwb26vj`/`mfywoza` failure chain · `1p2njgl` schedule branch · `m8mnme0`/`g6jf56s` I writes · `rlmegq5` upload · `f7nja7k` upload-fail · `1q3bo2e`/`p2hm2zk`/`9bv5s20`/`b2tq0fy` caption · `srf8r8v` visibility · `ktpjbjf` comment · `3m0qlf1` schedule/private gate · `3p3any1` radio · `p4b2tfg` diff+timepicker JS · `om8d8jv` diff guards · `g61pl8h`/`r0o8zdw` `loidatlich` · `nk38y4g`/`625oq58` post now · `7v8a74f`/`i2oalkd` schedule click · `f4hf720`/`5r809lu`/`t0n54ce`/`aa2frxm`/`obay16n` post-now write-back · `rcog7rq`/`mxg1adz`/`1xldlrq` schedule success · `vaav659`/`8odf9cn`/`8mtqpul` schedule failure · `hh87s9n` click-fallback note · `xbaehbu` clear `loidatlich` · `10abt4g`/`m8ihv1i` K3 errors · `5ft4w1v` loop breakpoint.

Unresolved questions: (1) owner must confirm the real sheet has I=`Trạng thái`, J=`Ghi chú` and whether column K is intended for login errors at fixed row 3; (2) owner must confirm the diffDay>30 and diffMin<20 thresholds still match TikTok's current rules; (3) the internal inconsistency in `vaav659` (description vs value) and `w6cgp0j` (+1 description vs +2 value) needs an owner decision before codifying; (4) schedule-failure has two parallel write-back paths (`8odf9cn`/`8mtqpul` vs `m8mnme0`) — confirm which one to keep in the minimal driver.
