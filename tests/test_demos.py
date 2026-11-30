import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/rental-mobil"


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


class DemoStaticTest(unittest.TestCase):
    def test_no_em_dash_in_demo_html(self):
        for path in sorted((ROOT / "demos").rglob("*.html")):
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertNotIn("\u2014", read(path))

    def test_rental_form_controls_keep_visible_focus(self):
        css = read(DEMO / "css/styles.css")
        self.assertNotIn("outline: none", css)
        self.assertIn(":focus-visible", css)
        self.assertIn("outline: 3px", css)

    def test_booking_escapes_user_input(self):
        js = read(DEMO / "js/booking.js")
        body = re.search(r"function showSuccess\(payload\) \{(.*?)\n  \}", js, re.S)
        self.assertIsNotNone(body)
        self.assertIn("escapeHtml(payload.name)", body.group(1))
        self.assertNotIn("${payload.name}", body.group(1))
        self.assertNotIn("${notes}", body.group(1))
        self.assertNotIn("${payload.message}", body.group(1))
        self.assertIn("getWhatsAppUrl", js)
        self.assertIn("encodeURIComponent(message)", read(DEMO / "js/data.js"))

    def test_duration_options_have_one_source(self):
        data = read(DEMO / "js/data.js")
        home = read(DEMO / "js/home.js")
        booking = read(DEMO / "js/booking.js")
        katalog = read(DEMO / "js/katalog.js")
        options = re.search(r"const DURATION_OPTIONS = \[([^\]]+)\]", data)
        self.assertIsNotNone(options)
        self.assertEqual(
            [int(value) for value in re.findall(r"\d+", options.group(1))],
            [1, 2, 3, 4, 5, 6, 7, 10, 14, 21, 30],
        )
        self.assertIn("diskon 10%", data)
        self.assertIn("normalizeDays", data)
        for label, source in (("home", home), ("booking", booking), ("katalog", katalog)):
            with self.subTest(source=label):
                self.assertIn("DURATION_OPTIONS" if label != "katalog" else "normalizeDays", source)
        for page in ("index.html", "booking.html"):
            html = read(DEMO / page)
            with self.subTest(page=page):
                self.assertIsNone(re.search(r'<option value="\d+">\d+ hari', html))

    def test_demo_probe_cleanup_survives_client_close_error(self):
        import sys
        import tempfile
        from unittest.mock import MagicMock

        sys.path.insert(0, str(ROOT / "tests"))
        import demo_smoke

        client = MagicMock()
        client.close.side_effect = RuntimeError("close failed")
        browser = MagicMock()
        server = MagicMock()
        with tempfile.TemporaryDirectory() as profile:
            with self.assertRaises(RuntimeError):
                demo_smoke.cleanup(client, browser, profile, server)
        browser.terminate.assert_called_once_with()
        server.shutdown.assert_called_once_with()
        server.server_close.assert_called_once_with()
