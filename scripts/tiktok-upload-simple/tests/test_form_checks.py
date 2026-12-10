import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import upload_steps as steps
import upload


class UploadMarkerSelectorTests(unittest.TestCase):
    def matches(self, markup):
        return etree.HTML(markup).xpath(steps.REPLACE_MARKER)

    def test_default_matches_english_and_vietnamese_rendered_labels(self):
        self.assertEqual(upload.REPLACE_MARKER, steps.REPLACE_MARKER)
        for label in ("Replace", "Thay thế"):
            for content in (label, f"<span>{label}</span>"):
                with self.subTest(label=label, content=content):
                    matches = self.matches(
                        '<button><div class="Button__content">'
                        '<span data-icon="ArrowRepeat"></span>\n  '
                        f'{content}  </div></button>'
                    )
                    self.assertEqual(len(matches), 1)
                    self.assertEqual(matches[0].tag, "button")

    def test_default_rejects_publish_and_stale_controls_without_matching_icon_and_label(self):
        controls = (
            '<button data-e2e="post_video_button" aria-disabled="false" '
            'data-loading="false"><div>Đăng</div></button>'
            '<div class="public-DraftEditor-content" contenteditable="true">caption</div>'
            '<video src="stale-preview.mp4"></video>',
            '<button><div>Thay thế</div></button>',
            '<button><div>Replace</div></button>',
            '<button><span data-icon="Other"></span><div>Thay thế</div></button>',
            '<button><span data-icon="ArrowRepeat"></span><div>Đăng</div></button>',
            '<span data-icon="ArrowRepeat"></span><button><div>Thay thế</div></button>',
            '<button aria-label="Thay thế"><span data-icon="ArrowRepeat"></span>'
            '<div>Đăng</div></button>',
            '<button><span data-icon="ArrowRepeat"></span><div>Replace later</div></button>',
        )
        for markup in controls:
            with self.subTest(markup=markup):
                self.assertEqual(self.matches(markup), [])


class FormTests(unittest.TestCase):
    def state(self, caption="caption", **changes):
        return dict(caption=caption, audience="Mọi người", immediate=True,
                    upload=True, ready=True, **changes)

    def test_caption_replacement_and_exact_readback(self):
        caption = " Tiếng Việt 🦴 #x\nDòng hai #y "
        browser = Mock()
        browser.call.return_value = self.state(caption)
        steps.fill_caption(browser, "p", caption)
        calls = [(a.args[0], a.args[1]) for a in browser.call.call_args_list]
        self.assertIn(("browser_press", {"profile_id":"p", "key":"Control+A"}), calls)
        self.assertIn(("browser_insert_text", {"profile_id":"p", "text":caption}), calls)
        self.assertFalse(any(name == "browser_type" for name, _ in calls))
        for retained in ("stale" + caption, caption[:-1], caption.replace("\n", "")):
            browser.call.return_value = self.state(retained)
            with self.subTest(retained=retained), self.assertRaises(RuntimeError):
                steps.fill_caption(browser, "p", caption)

    def test_invalid_caption(self):
        for value in ("", "  ", 123, "x\t", "x\r\n", "x\x00", "\ud800"):
            with self.subTest(value=repr(value)), self.assertRaises(ValueError):
                steps.validate_caption(value)

    def test_unreadable_or_mismatched_form(self):
        for field, value in (("caption", "caption extra"), ("audience", "Chỉ mình bạn"),
                             ("immediate", False), ("ready", False), ("upload", False)):
            state = self.state()
            state[field] = value
            with patch.object(steps, "read_form", return_value=state), self.assertRaises(RuntimeError):
                steps.verify_form(Mock(), "p", "caption")
        for raw in (None, "null", "bad json", True):
            with patch.object(steps, "_js", return_value=raw), self.assertRaises((RuntimeError, ValueError)):
                steps.read_form(Mock(), "p")

    def test_final_recheck_catches_rerender(self):
        changed = self.state()
        changed["immediate"] = False
        with patch.object(steps, "read_form", side_effect=[self.state(), changed]) as read:
            with self.assertRaises(RuntimeError):
                steps.check_publish_form(Mock(), "p", "caption")
            self.assertEqual(read.call_count, 2)

    def test_public_and_now_setters_are_checked(self):
        with patch.object(steps, "fill_caption"), patch.object(steps, "apply_visibility", return_value="no trigger"), self.assertRaises(RuntimeError):
            steps.prepare_form(Mock(), "p", "caption")
        with patch.object(steps, "fill_caption"), patch.object(steps, "apply_visibility", return_value="0"), patch.object(steps, "_js", return_value=False), self.assertRaises(RuntimeError):
            steps.prepare_form(Mock(), "p", "caption")

    def run_process(self, post=True, failure=None, client=None):
        args = SimpleNamespace(profile="p", post=post, confirm_selectors=post,
            max_upload_attempts=1, upload_done_selector="", upload_done_timeout=10,
            delete_after_publish=True)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for name, result in (("profile_for", "p"), ("count_posts", 2),
                             ("open_upload_page", True), ("set_video", True),
                             ("prepare_form", None), ("upload_done", True),
                             ("check_publish_form", None)):
            if client is not None and name == "upload_done":
                continue
            stack.enter_context(patch.object(upload, name, side_effect=RuntimeError("unreadable") if name == failure else None, return_value=result))
        click = stack.enter_context(patch.object(upload, "click_publish", return_value="clicked"))
        verify = stack.enter_context(patch.object(upload, "verify_published", return_value=None))
        video = Mock()
        status = upload.process(client or Mock(), {"Nội dung":"caption"}, args, video)
        return status, click, verify, video

    def test_preparation_or_final_check_error_never_clicks(self):
        for failure in ("prepare_form", "check_publish_form"):
            status, click, verify, video = self.run_process(failure=failure)
            self.assertEqual(status, "Đăng thất bại")
            click.assert_not_called()
            verify.assert_not_called()
            video.unlink.assert_not_called()

    def test_fill_caption_mismatch_never_clicks_publish(self):
        args = SimpleNamespace(profile="p", post=True, confirm_selectors=True,
            max_upload_attempts=1, upload_done_selector="", upload_done_timeout=10,
            delete_after_publish=True)
        client = Mock()
        client.call.return_value = "ok"
        row = {"Nội dung": "caption", "Link video": "/tmp/unused.mp4"}
        with contextlib.ExitStack() as stack:
            for name, value in (("profile_for", "p"), ("count_posts", 2),
                                ("open_upload_page", True), ("set_video", True)):
                stack.enter_context(patch.object(upload, name, return_value=value))
            stack.enter_context(patch.object(steps, "read_form",
                                             return_value=self.state("caption rotated")))
            click = stack.enter_context(patch.object(upload, "click_publish"))
            verify = stack.enter_context(patch.object(upload, "verify_published"))
            status = upload.process(client, row, args, Mock())
        self.assertEqual(status, "Đăng thất bại")
        click.assert_not_called()
        verify.assert_not_called()

    def test_late_effect_with_missing_marker_never_clicks_publish(self):
        video = Path("/tmp/upload-candidate.mp4")
        calls = []

        def call(name, args):
            calls.append((name, args))
            if name == "browser_set_files":
                raise TimeoutError("locator.setInputFiles: Timeout 15000ms exceeded")
            if name == "browser_evaluate":
                return json.dumps({
                    "url": "https://www.tiktok.com/tiktokstudio/upload",
                    "input": 0, "editor": 1, "marker": False,
                    "filename": video.name, "progress": 50,
                })
            if name == "browser_wait_for_selector":
                if args["selector"] == steps.REPLACE_MARKER:
                    raise TimeoutError("current upload marker absent")
                return "visible"
            return "ok"

        client = Mock()
        client.call.side_effect = call
        args = SimpleNamespace(profile="p", post=True, confirm_selectors=True,
            max_upload_attempts=3, upload_done_selector="", upload_done_timeout=10,
            delete_after_publish=True)
        row = {"Nội dung": "caption", "Link video": str(video)}
        with contextlib.ExitStack() as stack:
            for name, value in (("profile_for", "p"), ("count_posts", 2),
                                ("open_upload_page", True)):
                stack.enter_context(patch.object(upload, name, return_value=value))
            stack.enter_context(patch.object(upload, "prepare_form"))
            click = stack.enter_context(patch.object(upload, "click_publish"))
            verify = stack.enter_context(patch.object(upload, "verify_published"))
            status = upload.process(client, row, args, video)
        self.assertEqual(status, "Đăng thất bại")
        click.assert_not_called()
        verify.assert_not_called()
        self.assertEqual(len([c for c in calls if c[0] == "browser_set_files"]), 1)
        self.assertTrue(any(c[0] == "browser_wait_for_selector" and
                            c[1]["selector"] == steps.REPLACE_MARKER for c in calls))

    def test_dry_run_and_post_verifier_delegation(self):
        status, click, verify, video = self.run_process(post=False)
        self.assertEqual(status, "Chưa đăng")
        click.assert_not_called()
        verify.assert_not_called()
        status, click, verify, video = self.run_process()
        self.assertEqual(status, "Chưa xác minh")
        click.assert_called_once()
        verify.assert_called_once_with(unittest.mock.ANY, "p", "caption", 2)
        video.unlink.assert_not_called()

    def test_upload_marker_transport_error_does_not_try_post_button(self):
        class MarkerClient:
            def __init__(self, failure):
                self.failure = failure
                self.calls = []

            def call(self, name, args):
                self.calls.append((name, args))
                if name == "browser_wait_for_selector":
                    if args["selector"] == steps.REPLACE_MARKER:
                        raise self.failure
                    if args["selector"] == steps.POST_BUTTON:
                        return "stale enabled button"
                return "ok"

        for error in (RuntimeError("MCP transport/protocol failure"),
                      RuntimeError("MCP tool browser_wait_for_selector failed"),
                      TimeoutError("current upload marker absent; stale form visible")):
            with self.subTest(error=str(error)):
                client = MarkerClient(error)
                status, click, verify, video = self.run_process(client=client)
                self.assertEqual(status, "Đăng thất bại")
                click.assert_not_called()
                verify.assert_not_called()
                video.unlink.assert_not_called()
                selectors = [args["selector"] for name, args in client.calls
                             if name == "browser_wait_for_selector"]
                self.assertEqual(selectors, [steps.REPLACE_MARKER])

    def test_missing_current_marker_stops_even_when_stale_post_button_is_enabled(self):
        client = Mock()
        client.call.side_effect = TimeoutError("marker absent")
        with self.assertRaises(TimeoutError):
            steps.upload_done(client, "p", steps.REPLACE_MARKER, 10)
        client.call.assert_called_once()

        status, click, verify, video = self.run_process(failure="upload_done")
        self.assertEqual(status, "Đăng thất bại")
        click.assert_not_called()
        verify.assert_not_called()
        video.unlink.assert_not_called()

    def test_custom_upload_marker_remains_a_hard_gate(self):
        client = Mock()
        client.call.side_effect = TimeoutError("custom marker absent")
        with self.assertRaisesRegex(TimeoutError, "custom marker"):
            steps.upload_done(client, "p", "//div[@data-upload-current='yes']", 10)
        client.call.assert_called_once_with(
            "browser_wait_for_selector",
            {"profile_id": "p", "selector": "//div[@data-upload-current='yes']",
             "state": "visible", "timeout_ms": 10},
        )

    def test_plan_only_and_publish_flag_gates_no_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "input.csv"
            sheet.write_text('Profile,Nội dung,Link video\np,caption,missing.mp4\n')
            with patch.object(upload, "MCP") as mcp, patch.object(sys, "argv", ["upload.py", "--sheet", str(sheet)]), contextlib.redirect_stdout(io.StringIO()) as out:
                upload.main()
                mcp.assert_not_called()
                self.assertIn("Mọi người", out.getvalue())
                self.assertIn("Bây giờ", out.getvalue())
            for flag in ("--post", "--confirm-selectors"):
                with patch.object(upload, "MCP") as mcp, patch.object(sys, "argv", ["upload.py", "--sheet", str(sheet), "--run", flag]), self.assertRaises(SystemExit):
                    upload.main()
                mcp.assert_not_called()


LONG_CAPTION = (
    "Endurance bị mắc kẹt trong băng: hành trình sinh tồn của Shackleton và "
    "28 thủy thủ giữa biển Weddell. Hoạt hình minh họa với thuyết minh tiếng Anh. "
    "#Endurance #Shackleton #LichSu #KhoaHoc #HoatHinh"
)
ROTATED_CAPTION = (
    "h sinh tồn của Shackleton và 28 thủy thủ giữa biển Weddell. Hoạt hình "
    "minh họa với thuyết minh tiếng Anh. #Endurance #ShackleEndurance bị mắc "
    "kẹt trong băng: hành trn"
)


class LateUploadEffectTests(unittest.TestCase):
    def _client(self, observed_state, video_name="x.mp4"):
        calls = []
        client = Mock()

        def call(name, args):
            calls.append((name, args))
            if name == "browser_set_files":
                raise TimeoutError(
                    "locator.setInputFiles: Timeout 15000ms exceeded; "
                    "locator resolved to input[type=file]")
            if name == "browser_wait_for_selector":
                return "attached" if args["selector"] == steps.FILE_INPUT else "visible"
            if name == "browser_evaluate":
                return json.dumps(observed_state)
            return "ok"

        client.call.side_effect = call
        return client, calls

    def test_late_effect_continues_with_zero_set_files_retry(self):
        client, calls = self._client({
            "url": "https://www.tiktok.com/tiktokstudio/upload",
            "input": 0, "editor": 1, "marker": True,
            "filename": "x.mp4", "progress": 100,
        })
        self.assertIs(steps.set_video(client, "p", Path("/tmp/x.mp4"), attempts=3), True)
        self.assertEqual(len([c for c in calls if c[0] == "browser_set_files"]), 1)
        self.assertEqual(len([c for c in calls if c[0] == "browser_evaluate"]), 1)
        self.assertFalse(any(c[0] in ("browser_navigate", "browser_click") for c in calls))
        caption_waits = [c for c in calls if c[0] == "browser_wait_for_selector" and
                         c[1]["selector"] == steps.CAPTION]
        self.assertEqual(len(caption_waits), 1)

    def test_ambiguous_state_stops_with_zero_set_files_retry(self):
        client, calls = self._client({
            "url": "https://www.tiktok.com/tiktokstudio/upload",
            "input": 0, "editor": 0, "marker": False,
            "filename": None, "progress": None,
        })
        self.assertIs(steps.set_video(client, "p", Path("/tmp/x.mp4"), attempts=3), False)
        self.assertEqual(len([c for c in calls if c[0] == "browser_set_files"]), 1)
        self.assertFalse(any(c[0] == "browser_wait_for_selector" and
                             c[1]["selector"] == steps.CAPTION for c in calls))

    def test_unreadable_observation_is_ambiguous_and_never_resubmits(self):
        for raw in ("not json", None, True, {"input": "1"},
                    RuntimeError("MCP evaluate failed")):
            with self.subTest(raw=raw):
                calls = []
                client = Mock()

                def call(name, args, raw=raw):
                    calls.append((name, args))
                    if name == "browser_set_files":
                        raise TimeoutError("locator.setInputFiles: Timeout 15000ms exceeded")
                    if name == "browser_evaluate":
                        if isinstance(raw, Exception):
                            raise raw
                        return raw
                    return "ok"

                client.call.side_effect = call
                self.assertIs(steps.set_video(client, "p", Path("/tmp/x.mp4"), attempts=3), False)
                self.assertEqual(len([c for c in calls if c[0] == "browser_set_files"]), 1)

    def test_clean_no_upload_state_may_use_bounded_retry(self):
        calls = []
        client = Mock()

        def call(name, args):
            calls.append((name, args))
            if name == "browser_set_files":
                raise TimeoutError("locator.setInputFiles: Timeout 15000ms exceeded")
            if name == "browser_evaluate":
                return json.dumps({
                    "url": "https://www.tiktok.com/tiktokstudio/upload",
                    "input": 1, "editor": 0, "marker": False,
                    "filename": None, "progress": None,
                })
            return "ok"

        client.call.side_effect = call
        self.assertIs(steps.set_video(client, "p", Path("/tmp/x.mp4"), attempts=3), False)
        self.assertEqual(len([c for c in calls if c[0] == "browser_set_files"]), 3)
        self.assertEqual(len([c for c in calls if c[0] == "browser_evaluate"]), 3)


class LongCaptionFidelityTests(unittest.TestCase):
    def state(self, caption, **changes):
        return dict(caption=caption, audience="Mọi người", immediate=True,
                    upload=True, ready=True, **changes)

    def call_args(self, browser):
        return [(a.args[0], a.args[1]) for a in browser.call.call_args_list]

    def test_atomic_insert_receives_full_unicode_caption(self):
        browser = Mock()
        browser.call.return_value = self.state(LONG_CAPTION)
        steps.fill_caption(browser, "p", LONG_CAPTION)
        calls = self.call_args(browser)
        self.assertIn(("browser_insert_text", {"profile_id": "p", "text": LONG_CAPTION}), calls)
        self.assertFalse(any(name == "browser_type" for name, _ in calls))
        for key in ("Control+A", "Backspace", "Tab"):
            self.assertTrue(any(name == "browser_press" and args["key"] == key
                                for name, args in calls))
        self.assertTrue(any(name == "browser_click" and
                            args["selector"] == steps.CAPTION_CSS for name, args in calls))

    def test_reproduced_rotation_is_rejected(self):
        browser = Mock()
        browser.call.return_value = self.state(ROTATED_CAPTION)
        with self.assertRaisesRegex(RuntimeError, "không khớp sheet"):
            steps.fill_caption(browser, "p", LONG_CAPTION)

    def test_diacritic_tail_newline_and_suffix_loss_are_rejected(self):
        cases = (
            (LONG_CAPTION, LONG_CAPTION.replace("ì", "i", 1)),
            (LONG_CAPTION, LONG_CAPTION[:-30]),
            (LONG_CAPTION, LONG_CAPTION + " extra"),
            ("Dòng một #x\nDòng hai #y", "Dòng một #xDòng hai #y"),
        )
        for caption, observed in cases:
            with self.subTest(observed=observed[-12:]):
                browser = Mock()
                browser.call.return_value = self.state(observed)
                with self.assertRaises(RuntimeError):
                    steps.fill_caption(browser, "p", caption)

    def test_emoji_hashtag_newline_roundtrip(self):
        caption = "🌭 Bones & 🦴 #HoáThạch #KhoaHoc\nDòng hai có dấu: Ngày mai"
        browser = Mock()
        browser.call.return_value = self.state(caption)
        steps.fill_caption(browser, "p", caption)
        self.assertIn(("browser_insert_text", {"profile_id": "p", "text": caption}),
                      self.call_args(browser))


if __name__ == "__main__":
    unittest.main()
