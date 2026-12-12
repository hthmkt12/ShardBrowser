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

    def call(self, name, args, **kwargs):
        self.calls.append((name, args))
        if name == self.fail:
            raise RuntimeError('unavailable')
        if name == 'browser_navigate':
            return {'url': steps.CONTENT_URL}
        if name == 'browser_evaluate':
            return json.dumps(self.snapshot)
        return 'ok'


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        clock = patch('time.monotonic', side_effect=lambda: self.now)
        sleep = patch('time.sleep', side_effect=self.advance)
        clock.start()
        sleep.start()
        self.addCleanup(clock.stop)
        self.addCleanup(sleep.stop)

    def advance(self, seconds):
        self.now += seconds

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

    def test_malformed_observations_never_verify(self):
        for raw in ('not json', {'ready': True, 'count': True},
                    {'ready': False, 'count': 2}, {'ready': True, 'count': '2'}):
            with self.subTest(raw=raw):
                self.assertIsNone(steps.verify_published(Browser(raw), 'p', 'caption', 0))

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
                                        ("set_video", True), ("fill_caption", None), ("upload_done", True),
                                        ("prepare_form", None), ("check_publish_form", None)):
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
    def count_rendered(self, expected, rendered):
        """Execute the real DOM expression against Content-style caption links."""
        import subprocess
        class DOM(Browser):
            def call(self, name, args, **kwargs):
                if name != 'browser_evaluate':
                    return super().call(name, args, **kwargs)
                js = '''const location = {origin: 'https://www.tiktok.com', pathname: '/tiktokstudio/content'};
                const links = JSON.parse(process.argv[1]).map((textContent, i) =>
                    ({textContent, getAttribute: () => '/@account/video/' + i}));
                const document = {querySelector: () => links[0], querySelectorAll: () => links};
                process.stdout.write(eval(process.argv[2]));'''
                return subprocess.check_output(
                    ['node', '-e', js, json.dumps(rendered), args['expression']], text=True)
        return steps.count_posts(DOM(), 'p', expected)

    def test_content_lf_is_rendered_as_space(self):
        caption = 'Thuyền nhỏ: tiếng Việt.\n#JamesCaird #LichSu'
        rendered = caption.replace('\n', ' ')
        self.assertEqual(self.count_rendered(caption, [rendered]), 1)
        self.assertEqual(self.count_rendered(caption, [caption]), 1)
        # Use the same projection for the pre-upload baseline: an old card
        # must not look like a newly published post just because it has LF.
        self.assertEqual(self.count_rendered(rendered, [rendered]), 1)

    def test_content_lf_projection_is_used_before_and_after_publish(self):
        caption = 'Tiếng Việt\n\n#JamesCaird'
        rendered = caption.replace('\n', ' ')
        baseline = self.count_rendered(caption, [rendered])
        self.assertEqual(baseline, 1)
        self.assertEqual(self.count_rendered(caption, [rendered]), baseline)
        self.assertEqual(self.count_rendered(caption, [rendered, caption]), baseline + 1)
        self.assertEqual(self.count_rendered(caption, [rendered.replace('  ', ' ')]), 0)

    def test_content_projection_preserves_other_caption_differences(self):
        caption = 'Thuyền nhỏ: tiếng Việt.\n#JamesCaird #LichSu'
        rendered = caption.replace('\n', ' ')
        variants = [rendered + ' extra', rendered[:-1], rendered.lower(),
                    rendered.replace('nhỏ', 'nho'), rendered.replace(' ', '  ', 1),
                    rendered.replace(' ', '\t', 1), rendered.replace(' ', '\u00a0', 1),
                    rendered.replace('#JamesCaird', '#Other')]
        for variant in variants:
            with self.subTest(variant=variant):
                self.assertEqual(self.count_rendered(caption, [variant]), 0)

    def test_exact_unique_links_and_content_origin(self):
        import subprocess
        class DOM(Browser):
            def call(self, name, args, **kwargs):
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


class ObservationTests(unittest.TestCase):
    def test_delayed_exact_match_and_nonzero_baseline(self):
        for baseline, values in ((0, [0, 0, 1]), (1, [1, 1, 2])):
            now = [0.0]
            def sleep(seconds): now[0] += seconds
            with self.subTest(baseline=baseline), patch.object(steps, 'count_posts', side_effect=values) as count, patch('time.monotonic', side_effect=lambda: now[0]), patch('time.sleep', side_effect=sleep):
                self.assertIs(steps.verify_published(Browser(), 'p', 'caption', baseline), True)
                self.assertEqual(count.call_count, 3)

    def test_unchanged_observations_are_finite(self):
        now = [0.0]
        def sleep(seconds): now[0] += seconds
        with patch.object(steps, 'count_posts', return_value=1) as count, patch('time.monotonic', side_effect=lambda: now[0]), patch('time.sleep', side_effect=sleep):
            self.assertIsNone(steps.verify_published(Browser(), 'p', 'caption', 1))
            self.assertLessEqual(now[0], 45)
            self.assertGreater(count.call_count, 1)
            self.assertLessEqual(count.call_count, 16)

    def test_inaccessible_or_late_observation_never_succeeds(self):
        now = [0.0]
        def late(*args, **kwargs):
            now[0] = 46
            return 2
        for observation in (RuntimeError('transport'), late):
            now[0] = 0
            with self.subTest(observation=observation), patch.object(steps, 'count_posts', side_effect=observation), patch('time.monotonic', side_effect=lambda: now[0]):
                self.assertIsNone(steps.verify_published(Browser(), 'p', 'caption', 1))

    def test_each_observation_refetches_and_uses_same_deadline(self):
        now = [0.0]
        class DelayedBrowser(Browser):
            def call(self, name, args, **kwargs):
                self.deadlines.append(kwargs.get('deadline'))
                result = super().call(name, args, **kwargs)
                if name == 'browser_evaluate':
                    n = sum(n == 'browser_navigate' for n, _ in self.calls)
                    return {'ready': True, 'count': int(n >= 3)}
                return result
        b = DelayedBrowser()
        b.deadlines = []
        def sleep(seconds): now[0] += seconds
        with patch('time.monotonic', side_effect=lambda: now[0]), patch('time.sleep', side_effect=sleep):
            self.assertIs(steps.verify_published(b, 'p', 'caption', 0), True)
        self.assertEqual(sum(n == 'browser_navigate' for n, _ in b.calls), 3)
        self.assertEqual(set(b.deadlines), {45})


class TransportDeadlineTests(unittest.TestCase):
    def clients(self):
        import importlib.util
        for folder in ('tiktok-scheduler', 'tiktok-upload-simple'):
            path = Path(__file__).resolve().parents[2] / folder / 'mcp_client.py'
            spec = importlib.util.spec_from_file_location(folder + '_mcp', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            yield module.MCP

    def test_partial_response_times_out_and_complete_lines_are_preserved(self):
        import os
        from types import SimpleNamespace
        for client in self.clients():
            read_fd, write_fd = os.pipe()
            try:
                with os.fdopen(read_fd, 'rb') as stream:
                    m = client.__new__(client)
                    m.proc = SimpleNamespace(stdout=stream)
                    os.write(write_fd, b'{"id":1')
                    with patch('select.select', side_effect=[([stream], [], []), ([], [], [])]), self.assertRaises(TimeoutError):
                        m.read(deadline=1000000000)
                    os.write(write_fd, b'}\n{"id":2}\n')
                    self.assertEqual(m.read()['id'], 1)
                    self.assertEqual(m.read()['id'], 2)
            finally:
                os.close(write_fd)

    def test_expired_deadline_sends_nothing(self):
        from unittest.mock import Mock
        for client in self.clients():
            m = client.__new__(client)
            m.send = Mock()
            with self.assertRaises(TimeoutError):
                m.request('tools/call', {}, deadline=0)
            m.send.assert_not_called()

    def test_blocked_request_pipe_respects_deadline(self):
        import os
        from types import SimpleNamespace
        for client in self.clients():
            read_fd, write_fd = os.pipe()
            try:
                with os.fdopen(write_fd, 'w') as stream:
                    m = client.__new__(client)
                    m.proc = SimpleNamespace(stdin=stream)
                    with patch('select.select', return_value=([], [], [])), self.assertRaises(TimeoutError):
                        m.send({'id': 1}, deadline=1000000000)
                    self.assertTrue(os.get_blocking(stream.fileno()))
            finally:
                os.close(read_fd)

    def test_buffered_notifications_cannot_extend_deadline(self):
        from unittest.mock import Mock
        for client in self.clients():
            m = client.__new__(client)
            m.next_id = 0
            m.send = Mock()
            m.read_buffer = b'{"method":"notice"}\n{"id":1}\n'
            with patch('time.monotonic', side_effect=[0, 0, 2]), self.assertRaises(TimeoutError):
                m.request('tools/call', {}, deadline=1)
