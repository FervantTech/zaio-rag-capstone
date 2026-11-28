"""Check website text cleaning with small sample pages; no internet needed."""

import unittest
from unittest.mock import patch

import httpx

from src.read_website import crawl_site, extract_page, normalize_url, read_page
from urllib.robotparser import RobotFileParser


class WebsiteTests(unittest.TestCase):
    def test_extracts_main_content_and_keeps_source(self):
        """Keep course text and its URL, without navigation, footer, or scripts."""
        html = '''<html><head><title>Courses &amp; learning</title></head><body>
        <nav>Menu links</nav><p>Outside the main section</p>
        <main><h1>Our courses</h1><p>Learn <strong>Python</strong> today.</p>
        <script>secret_script()</script><style>.example {color: red}</style>
        <svg><title>Social icon label</title></svg>
        <div role="group" aria-label="Interactive preview of the Zaio learning platform">
        <main><p>Sample dashboard student</p></main></div>
        <p hidden>Hidden message</p><div aria-hidden="true">Decorative text</div>
        <footer>Repeated footer</footer></main></body></html>'''
        page = extract_page(html, "https://www.zaio.io/courses")
        self.assertEqual(page["title"], "Courses & learning")
        self.assertEqual(page["text"], "Our courses\nLearn Python today.")
        self.assertEqual(page["url"], "https://www.zaio.io/courses")
        self.assertEqual(page["source_type"], "Website")

    def test_page_without_main_uses_visible_body_text(self):
        """Handle a page that does not mark its main section explicitly."""
        page = extract_page('<body><header>Menu</header><p>Contact us &amp; learn.</p><footer>Footer</footer></body>', "https://www.zaio.io/contact")
        self.assertEqual(page["text"], "Contact us & learn.")

    def test_empty_cleaned_page_is_rejected(self):
        """Avoid storing a page containing only menus and scripts."""
        with self.assertRaises(ValueError):
            extract_page('<nav>Menu</nav><script>code()</script>', "https://www.zaio.io")

    def test_download_extracts_html_without_real_network(self):
        """Exercise the download step with a fixed HTTP response."""
        def respond(request):
            return httpx.Response(200, headers={"content-type": "text/html"}, text='<main><p>Course details</p></main>')
        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch('src.read_website.httpx.Client', return_value=client):
            page = read_page()
        self.assertEqual(page["text"], "Course details")

    def test_redirect_to_another_site_is_not_followed(self):
        """Keep requests on the intended ZAIO website."""
        visited = []
        def respond(request):
            visited.append(str(request.url))
            return httpx.Response(302, headers={"location": "https://example.com"})
        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch('src.read_website.httpx.Client', return_value=client):
            with self.assertRaises(ValueError):
                read_page()
        self.assertEqual(len(visited), 1)


class CrawlTests(unittest.TestCase):
    def rules(self):
        """Supply sample crawler rules without downloading robots.txt."""
        rules = RobotFileParser()
        rules.parse(["User-agent: *", "Disallow: /private"])
        return rules

    def test_normalize_links(self):
        """Collapse duplicate URLs and exclude external sites and downloads."""
        self.assertEqual(normalize_url("/courses/?utm_source=test#fees"), "https://www.zaio.io/courses")
        self.assertEqual(normalize_url("https://zaio.io/courses"), "https://www.zaio.io/courses")
        for link in ("https://example.com", "mailto:hello@zaio.io", "/guide.pdf", "http://www.zaio.io"):
            self.assertIsNone(normalize_url(link))

    def test_crawl_keeps_pages_once_and_respects_limit(self):
        """Follow internal links once and stop after the requested number of pages."""
        seen = []
        def fake_read(url, before_request=None):
            seen.append(url)
            return {"url": url, "title": "Sample", "text": "Course information", "source_type": "Website",
                    "links": ["/courses", "/courses/#top", "https://example.com", "/contact"]}
        with patch('src.read_website.load_robots', return_value=self.rules()), patch('src.read_website.read_page', side_effect=fake_read):
            report = crawl_site(max_pages=3, delay=0)
        self.assertEqual(seen, ["https://www.zaio.io/", "https://www.zaio.io/courses", "https://www.zaio.io/contact"])
        self.assertEqual(len(report["pages"]), 3)

    def test_blocked_pages_are_not_requested(self):
        """Apply robots.txt before downloading a disallowed URL."""
        client = httpx.Client(transport=httpx.MockTransport(lambda request: self.fail("Blocked page was requested")))
        with patch('src.read_website.load_robots', return_value=self.rules()), patch('src.read_website.httpx.Client', return_value=client):
            report = crawl_site("https://www.zaio.io/private", max_pages=1, delay=0)
        self.assertEqual(report["pages"], [])
        self.assertIn("robots.txt", report["errors"][0]["error"])

    def test_broken_page_does_not_stop_other_pages(self):
        """Record failures and continue with another discovered link."""
        def fake_read(url, before_request=None):
            if url.endswith('/broken'):
                raise ValueError("No useful text")
            return {"url": url, "title": "Sample", "text": "Useful", "source_type": "Website", "links": ["/broken", "/contact"]}
        with patch('src.read_website.load_robots', return_value=self.rules()), patch('src.read_website.read_page', side_effect=fake_read):
            report = crawl_site(max_pages=2, delay=0)
        self.assertEqual(len(report["pages"]), 2)
        self.assertEqual(len(report["errors"]), 1)

    def test_crawl_waits_between_downloads(self):
        """Use a clock and mocked pages to verify the pause without real sleeping."""
        def fake_read(url, before_request=None):
            before_request(url)
            return {"url": url, "title": "Sample", "text": "Useful", "source_type": "Website", "links": ["/courses"]}
        with patch('src.read_website.load_robots', return_value=self.rules()), patch('src.read_website.read_page', side_effect=fake_read), patch('src.read_website.time.monotonic', return_value=10), patch('src.read_website.time.sleep') as sleep:
            crawl_site(max_pages=2, delay=1)
        sleep.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()