# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The reads of the host: asked once more after a timeout or a 5xx, a write never twice; the errors quoted as text; a
# timeout of the archives check is a note, not an error of the job.
import socket, urllib.error

from support.bot import BotTest, FakeHost


class Reads(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()
        self.calls = 0

    def flaky(self, error, times=1):
        def fetch(req, most, opener=None):
            self.calls += 1
            if self.calls <= times:
                raise error
            return b'{"ok": 1}'
        return fetch

    def test_a_read_is_asked_again_after_a_pause(self):
        for what, error in (("the deadline", TimeoutError("no whole answer in 60 seconds")),
                            ("a socket timeout in urllib", urllib.error.URLError(socket.timeout("timed out")))):
            with self.subTest(what):
                self.calls = 0
                self.r.time.slept.clear()
                self.r.fetch = self.flaky(error)
                self.assertEqual(self.r.api("GET", "/x"), {"ok": 1})
                self.assertEqual(self.calls, 2)
                self.assertEqual(self.r.time.slept, [self.r.READ_PAUSE])

    def test_a_second_timeout_fails_the_read(self):
        self.r.fetch = self.flaky(TimeoutError("no whole answer in 60 seconds"), times=2)
        with self.assertRaises(TimeoutError):
            self.r.api("GET", "/x")
        self.assertEqual(self.calls, 2)

    def test_a_write_is_sent_once(self):
        self.r.fetch = self.flaky(TimeoutError("no whole answer in 60 seconds"))
        with self.assertRaises(TimeoutError):
            self.r.api("POST", "/x", {"a": 1})
        self.assertEqual(self.calls, 1)

    def test_another_network_error_is_not_asked_again(self):
        self.r.fetch = self.flaky(urllib.error.URLError(ConnectionRefusedError("refused")))
        with self.assertRaises(urllib.error.URLError):
            self.r.api("GET", "/x")
        self.assertEqual(self.calls, 1)

    def test_the_bytes_of_an_asset_are_asked_again(self):
        self.r.fetch = self.flaky(TimeoutError("no whole answer in 60 seconds"))
        self.assertEqual(self.r.asset_bytes("arc", {"tag_name": "t"}, {"uuid": "u"}), b'{"ok": 1}')
        self.assertEqual(self.calls, 2)

    def test_a_5xx_read_asked_again_on_the_host(self):
        host = FakeHost().install(self.r)
        host.fail("GET", r"^/user$", 502)
        self.assertEqual(self.r.api("GET", "/user"), {"login": "bot"})
        host.fail("POST", r"/labels$", 502)
        with self.assertRaises(self.r.HostError):
            self.r.api("POST", "/repos/acme/reg/labels", {"name": "waiting", "color": "#fff"})
        self.assertEqual(host.labels, [], "a write that failed is not sent again")

    def test_an_error_is_quoted_as_text(self):
        def fetch(request, most, opener=None):
            e = urllib.error.HTTPError(request.full_url, 405, "x", {}, None)
            e.start = '{"message":"repo is not owned by an organization: caffè"}\n'.encode()
            raise e
        self.r.fetch = fetch
        with self.assertRaises(self.r.HostError) as caught:
            self.r.api("GET", "/repos/a/b/teams")
        self.assertEqual(str(caught.exception),
                         'GET /repos/a/b/teams: 405 {"message":"repo is not owned by an organization: caffè"}')
        self.assertEqual(caught.exception.code, 405)

    def test_a_timeout_of_the_site_is_a_quiet_skip(self):
        self.r.fetch = lambda req, most, opener=None: (_ for _ in ()).throw(TimeoutError("no whole answer in 60 seconds"))
        self.r.ERRORS.clear()
        self.r.refresh_pages(1)
        self.assertEqual(self.r.ERRORS, [])

    def test_a_timeout_of_the_archives_check_is_a_note(self):
        self.r.ERRORS.clear()
        for error in (TimeoutError("no whole answer in 60 seconds"), urllib.error.URLError(socket.timeout("timed out"))):
            self.r.current_archive = lambda first=True, e=error: (_ for _ in ()).throw(e)
            self.r.check_archives()
            self.assertEqual(self.r.ERRORS, [])
        self.r.current_archive = lambda first=True: (_ for _ in ()).throw(self.r.HostError("GET x: 500 boom", 500))
        self.r.check_archives()
        self.assertEqual(len(self.r.ERRORS), 1)
        self.assertIn("cannot be checked", self.r.ERRORS[0])
