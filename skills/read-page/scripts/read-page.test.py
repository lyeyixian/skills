#!/usr/bin/env python3
"""Tests of read-page.py. Usage: python3 read-page.test.py

Every page comes from a server on this computer, so no test needs the network.
The intent: a crew reads a web page with its exact words, and gets a clear
warning when the page was not read.
"""
import os
import pathlib
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT = pathlib.Path(__file__).with_name("read-page.py")
HTML = "text/html; charset=utf-8"

PROSE = ("The free plan includes 10,000 series of metrics and 50 GB of logs each month. "
         "Data stays for 14 days. A paid plan starts when a team needs more users, "
         "longer retention or a support contract with a response time.")


def html(body, head="<title>Usage limits</title>"):
    return f"<!doctype html><html><head>{head}</head><body>{body}</body></html>".encode()


# path: status, content type, body, extra headers
PAGES = {
    "/limits": (200, HTML, html(
        "<nav>Pricing Docs Sign in</nav>"
        f"<main><h1>Usage limits</h1><p>{PROSE}</p><script>var hidden = 'tracker';</script></main>",
        '<title>Usage\n  limits</title><meta property="article:modified_time" content="2026-11-03">'), {}),
    # An error page with a full menu and footer, which handwritten code reads as the page.
    "/gone": (404, HTML, html(f"<h1>Page not found</h1><p>{PROSE}</p>"), {}),
    "/shell": (200, HTML, html('<div id="root"></div><p>Loading the evals.</p><script src="/app.js"></script>'), {}),
    "/report.pdf": (200, "application/pdf", b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n", {}),
    "/unnamed-pdf": (200, "application/octet-stream", b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n", {}),
    "/old": (200, HTML, html("<p>This page has moved.</p>",
                             '<meta http-equiv="refresh" content="0; url=/limits">'), {}),
    "/redirect-gone": (302, HTML, b"", {"Location": "/gone"}),
    # Source wrapped by hand: the reader sees "support contract", the file holds a line break.
    "/wrapped": (200, HTML, html(f"<p>{PROSE.replace('support contract', 'support' + chr(10) + '    contract')}</p>"), {}),
    "/latin": (200, "text/html", html(f"<p>{PROSE} Caf\u00e9 M\u00fcller.</p>", '<meta charset="iso-8859-1">')
               .decode().encode("iso-8859-1"), {}),
    "/logo.png": (200, "image/png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)) * 4, {}),
    "/notes.md": (200, "text/markdown; charset=utf-8", f"# Usage limits\n\n{PROSE}\n".encode(), {}),
}


class Site(BaseHTTPRequestHandler):
    release = threading.Event()

    def do_GET(self):
        if self.path == "/slow":
            self.release.wait(30)
            return
        status, kind, body, headers = PAGES[self.path]
        self.send_response(status)
        self.send_header("Content-Type", kind)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ReadPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.site = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        Site.release.set()
        cls.server.shutdown()
        cls.server.server_close()

    def run_script(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60,
                              env=os.environ | {"no_proxy": "127.0.0.1", "PYTHONIOENCODING": "utf-8"})
        return done.returncode, done.stdout + done.stderr

    def assert_not_read(self, path, status, reason, *args):
        code, out = self.run_script(f"{self.site}{path}", *args)
        self.assertEqual(code, 1, out)
        first, second = out.splitlines()[:2]
        self.assertEqual(first, f"== NOT READ {status} {self.site}{path}")
        self.assertIn(reason, second)
        return out

    def test_a_loaded_page_gives_its_header_and_exact_words(self):
        code, out = self.run_script(f"{self.site}/limits")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], f"== read 200 {self.site}/limits")
        self.assertRegex(lines[1], r"^   Usage limits; date 2026-11-03; \d+ characters$")
        self.assertIn(PROSE, out)
        self.assertNotIn("tracker", out)
        self.assertNotIn("Sign in", out)

    def test_find_gives_the_words_around_each_search_word(self):
        code, out = self.run_script(f"{self.site}/limits", "--find", "RETENTION", "--find", "Kubernetes")
        self.assertEqual(code, 0, out)
        self.assertIn("-- RETENTION: 1 passage\n", out)
        self.assertIn("longer retention or a support contract", out)
        self.assertIn("-- Kubernetes: 0 passages", out)

    def test_a_404_is_not_read_and_gives_no_passage_count(self):
        out = self.assert_not_read("/gone", 404, "the site answered 404", "--find", "Kubernetes")
        self.assertNotIn("passage", out)

    def test_a_404_after_a_redirect_names_the_address_it_ended_at(self):
        code, out = self.run_script(f"{self.site}/redirect-gone")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[0], f"== NOT READ 404 {self.site}/gone")

    def test_a_page_with_almost_no_text_is_not_read(self):
        out = self.assert_not_read("/shell", 200, "the page may need JavaScript", "--find", "evals")
        self.assertNotIn("passage", out)

    def test_a_timeout_is_not_read(self):
        out = self.assert_not_read("/slow", "-", "timed out", "--timeout", "0.5", "--find", "limits")
        self.assertNotIn("passage", out)

    def test_a_pdf_is_not_read(self):
        self.assert_not_read("/report.pdf", 200, "a PDF")
        self.assert_not_read("/unnamed-pdf", 200, "a PDF")

    def test_a_file_that_is_not_text_is_not_read(self):
        self.assert_not_read("/logo.png", 200, "not text")

    def test_a_meta_refresh_is_followed(self):
        code, out = self.run_script(f"{self.site}/old")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[0], f"== read 200 {self.site}/limits")
        self.assertIn(PROSE, out)

    def test_a_phrase_is_found_across_a_line_break_in_the_source(self):
        code, out = self.run_script(f"{self.site}/wrapped", "--find", "support contract")
        self.assertIn("-- support contract: 1 passage\n", out)

    def test_the_charset_a_page_declares_keeps_its_letters(self):
        code, out = self.run_script(f"{self.site}/latin", "--find", "Caf\u00e9 M\u00fcller")
        self.assertIn("-- Caf\u00e9 M\u00fcller: 1 passage\n", out)

    def test_a_markdown_page_keeps_its_text(self):
        code, out = self.run_script(f"{self.site}/notes.md")
        self.assertEqual(code, 0, out)
        self.assertIn(f"# Usage limits\n\n{PROSE}", out)

    def test_one_page_that_failed_sets_the_exit_code(self):
        code, out = self.run_script(f"{self.site}/limits", f"{self.site}/gone")
        self.assertEqual(code, 1, out)
        self.assertIn(f"== read 200 {self.site}/limits", out)
        self.assertIn(f"== NOT READ 404 {self.site}/gone", out)


if __name__ == "__main__":
    unittest.main()
