import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish_steps as steps
from mcp_client import MCP


class Browser:
    def __init__(self, snapshot=None, fail=None):
        self.snapshot = snapshot if snapshot is not None else {'count': 1, 'ready': True}
        self.fail = fail
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, args))
        if name == self.fail:
            raise RuntimeError('unavailable')
        if name == 'browser_navigate':
            return {'url': steps.CONTENT_URL}
        if name == 'browser_evaluate':
            return json.dumps(self.snapshot)
        return 'ok'


class VerificationTests(unittest.TestCase):
    def test_match_delta_without_redirect(self):
        b = Browser()
        self.assertIs(steps.verify_published(b, 'profile', 'caption', 0), True)
        self.assertFalse(any(n == 'browser_wait_for_url' for n, _ in b.calls))

    def test_unchanged_is_uncertain(self):
        self.assertIsNone(steps.verify_published(Browser(), 'profile', 'caption', 1))

    def test_missing_match_is_uncertain(self):
        self.assertIsNone(steps.verify_published(Browser({'count': 0, 'ready': True}), 'p', 'caption', 0))

    def test_inaccessible_is_uncertain(self):
        for fail in ('browser_navigate', 'browser_wait_for_function', 'browser_evaluate'):
            with self.subTest(fail=fail):
                self.assertIsNone(steps.verify_published(Browser(fail=fail), 'p', 'caption', 0))

    def test_expired_login_and_invalid_values_are_not_zero_baselines(self):
        for raw in ({'ready': False, 'count': 0}, {'count': 0}, {'ready': True, 'count': '0'}, {'ready': True, 'count': -1}):
            with self.subTest(raw=raw), self.assertRaises(RuntimeError):
                steps.count_posts(Browser(raw), 'p', 'caption')

    def test_missing_baseline_never_succeeds(self):
        self.assertIsNone(steps.verify_published(Browser(), 'p', 'caption', None))

    def test_empty_caption_rejected(self):
        with self.assertRaises(RuntimeError):
            steps.count_posts(Browser(), 'p', '')

    def test_mcp_tool_error_is_raised(self):
        m = MCP.__new__(MCP)
        with patch.object(m, 'request', return_value={'result': {'isError': True, 'content': [{'text': 'timeout'}]}}):
            with self.assertRaises(RuntimeError):
                m.call('browser_wait_for_url', {})



class CallerTests(unittest.TestCase):
    def test_callers_preserve_uncertainty_and_single_click(self):
        import importlib.util
        from types import SimpleNamespace
        from unittest.mock import Mock
        from contextlib import ExitStack
        root = Path(__file__).resolve().parents[2]
        args = SimpleNamespace(profile="", post=True, confirm_selectors=True,
            max_upload_attempts=1, upload_done_selector="", upload_done_timeout=10,
            delete_after_publish=True, with_music=False, with_cart=False)
        for folder, file in (("tiktok-upload-simple", "upload.py"),
                             ("tiktok-upload-cart-music", "driver.py"),
                             ("tiktok-scheduler", "tiktok_schedule.py")):
            sys.path.insert(0, str(root / folder))
            spec = importlib.util.spec_from_file_location(folder, root / folder / file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for verification in (True, None, RuntimeError("transport"), "prepublish", "cleanup"):
                with self.subTest(driver=folder, verification=verification), ExitStack() as stack:
                    for name, value in (("profile_for", "p"), ("count_posts", 1),
                                        ("fill_schedule", None), ("apply_visibility", "0"),
                                        ("apply_comments", "true"), ("open_upload_page", True),
                                        ("set_video", True), ("fill_caption", None), ("upload_done", True)):
                        if hasattr(module, name):
                            stack.enter_context(patch.object(module, name, return_value=value))
                    if hasattr(module, "plan_publish"):
                        stack.enter_context(patch.object(module, "plan_publish", return_value=("post", "Đăng thành công", "")))
                    if hasattr(module, "plan"):
                        stack.enter_context(patch.object(module, "plan", return_value=("post", "OK", "", {})))
                    if verification == "prepublish":
                        stack.enter_context(patch.object(module, "count_posts", side_effect=RuntimeError("baseline unavailable")))
                    click = stack.enter_context(patch.object(module, "click_publish", return_value="clicked"))
                    expected_success = verification is True or verification == "cleanup"
                    observed = True if verification == "cleanup" else verification
                    kwargs = {"side_effect": verification} if isinstance(verification, Exception) else {"return_value": observed}
                    stack.enter_context(patch.object(module, "verify_published", **kwargs))
                    mcp = Mock()
                    mcp.call.return_value = "true"
                    video = Mock()
                    if verification == "cleanup":
                        video.unlink.side_effect = PermissionError("cannot remove video")
                        mcp.call.side_effect = lambda name, args: (_ for _ in ()).throw(RuntimeError("stop failed")) if name == "stop_profile" else "true"
                    row = {"Profile": "p", "Nội dung": "caption", "Link video": "/tmp/unused"}
                    result = module.process(mcp, row, args) if folder == "tiktok-scheduler" else module.process(mcp, row, args, video)
                    status = result[0] if isinstance(result, tuple) else result
                    self.assertEqual(status, ("OK" if folder == "tiktok-upload-cart-music" else "Đăng thành công") if expected_success else ("Đăng thất bại" if verification == "prepublish" else "Chưa xác minh"))
                    self.assertEqual(click.call_count, 0 if verification == "prepublish" else 1)
                    self.assertEqual(video.unlink.call_count, int(expected_success and folder == "tiktok-upload-simple"))

    def test_uncertain_cart_row_is_persisted_and_not_pending(self):
        import importlib.util
        import tempfile
        path = Path(__file__).resolve().parents[2] / "tiktok-upload-cart-music" / "sheet.py"
        spec = importlib.util.spec_from_file_location("cart_sheet", path)
        sheet = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sheet)
        with tempfile.TemporaryDirectory() as tmp:
            csv = Path(tmp) / "input.csv"
            csv.write_text(",".join(sheet.COLUMNS) + "\n" + ",".join(["p", "caption", "video", "", "", "", "", ""]) + "\n")
            sheet.save_status(csv, 0, "Chưa xác minh")
            self.assertEqual(list(sheet.pending(sheet.load_rows(csv))), [])
            with self.assertRaises(SystemExit):
                list(sheet.pending(sheet.load_rows(csv), row=1))


class RenderedCaptionTests(unittest.TestCase):
    def test_exact_unique_links_and_content_origin(self):
        import subprocess
        class DOM(Browser):
            def call(self, name, args):
                if name != 'browser_evaluate':
                    return super().call(name, args)
                expression = args['expression']
                js = '''const location = {origin: process.argv[1], pathname: '/tiktokstudio/content'};
                const links = [
                    {textContent: 'caption', getAttribute: () => '/@account/video/1'},
                    {textContent: 'caption', getAttribute: () => '/@account/video/1'},
                    {textContent: 'caption extra', getAttribute: () => '/@account/video/2'}];
                const document = {querySelector: () => links[0], querySelectorAll: () => links};
                process.stdout.write(eval(process.argv[2]));'''
                return subprocess.check_output(['node', '-e', js, self.origin, expression], text=True)
        dom = DOM()
        dom.origin = 'https://www.tiktok.com'
        self.assertEqual(steps.count_posts(dom, 'p', 'caption'), 1)
        dom.origin = 'https://example.com'
        with self.assertRaises(RuntimeError):
            steps.count_posts(dom, 'p', 'caption')
