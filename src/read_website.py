"""Read useful text from one public ZAIO webpage without changing the index."""

import argparse
from html.parser import HTMLParser
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx


class PageTextParser(HTMLParser):
    """Use Python's HTML reader to collect text and skip menus and page furniture."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.frames = []
        self.all_text = []
        self.main_text = []
        self.title_text = []
        self.links = []
        self.ignored_tags = {"head", "nav", "header", "footer", "script", "style", "noscript", "svg", "form"}
        self.void_tags = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
        self.block_tags = {"p", "div", "section", "article", "main", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br"}

    def add_text(self, text):
        """Keep visible text, with a separate list for the main page content."""
        if self.frames and self.frames[-1][1]:
            return
        self.all_text.append(text)
        if self.frames and self.frames[-1][2]:
            self.main_text.append(text)

    def handle_starttag(self, tag, attrs):
        """Track which HTML section we are inside and whether it should be skipped."""
        attributes = dict(attrs)
        # Menu links help discover pages, even though menu text is excluded.
        if tag == "a" and attributes.get("href"):
            self.links.append(attributes["href"])
        ignored = tag in self.ignored_tags or "hidden" in attributes
        ignored = ignored or attributes.get("aria-hidden", "").lower() == "true"
        # The homepage embeds a sample dashboard, not real course information.
        ignored = ignored or attributes.get("aria-label") == "Interactive preview of the Zaio learning platform"
        in_main = tag == "main" or attributes.get("role") == "main"
        if self.frames:
            ignored = ignored or self.frames[-1][1]
            in_main = in_main or self.frames[-1][2]
        if tag not in self.void_tags:
            self.frames.append((tag, ignored, in_main))
        if tag in self.block_tags:
            self.add_text("\n")

    def handle_startendtag(self, tag, attrs):
        """Handle an HTML tag that closes itself."""
        self.handle_starttag(tag, attrs)
        if tag not in self.void_tags:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        """Finish a section, keeping paragraph boundaries in the extracted text."""
        if tag in self.block_tags:
            self.add_text("\n")
        for index in range(len(self.frames) - 1, -1, -1):
            if self.frames[index][0] == tag:
                del self.frames[index:]
                break

    def handle_data(self, data):
        """Collect ordinary words between the HTML tags."""
        tags = []
        for frame in self.frames:
            tags.append(frame[0])
        if "head" in tags and "title" in tags and "svg" not in tags:
            self.title_text.append(data)
        # Separate adjacent labels and words even when HTML has no spaces.
        self.add_text(data + " ")


def extract_page(html, url):
    """Turn HTML into a title, cleaned text, and its original source URL."""
    parser = PageTextParser()
    parser.feed(html)
    parser.close()
    pieces = parser.main_text
    if not "".join(pieces).strip():
        pieces = parser.all_text

    lines = []
    for line in "".join(pieces).splitlines():
        cleaned_line = " ".join(line.split())
        if cleaned_line:
            lines.append(cleaned_line)
    text = "\n".join(lines)
    if not text:
        raise ValueError("No useful text was found on this page.")
    return {
        "source_type": "Website",
        "url": url,
        "title": " ".join("".join(parser.title_text).split()),
        "text": text,
        "links": parser.links,
    }


def read_page(url="https://www.zaio.io", before_request=None):
    """Download one public ZAIO HTML page, then extract its main text."""
    with httpx.Client(timeout=30, headers={"User-Agent": "ZaioStudentRAG/1.0"}) as client:
        for attempt in range(6):
            parts = urlsplit(url)
            if parts.scheme != "https" or parts.hostname not in ("zaio.io", "www.zaio.io"):
                raise ValueError("Use an HTTPS page on zaio.io or www.zaio.io.")
            if parts.username or parts.password or parts.port not in (None, 443):
                raise ValueError("Use a public ZAIO URL without credentials or a custom port.")
            if before_request is not None:
                before_request(url)
            response = client.get(url)
            if response.is_redirect:
                url = str(response.url.join(response.headers["location"]))
                continue
            response.raise_for_status()
            if "text/html" not in response.headers.get("content-type", "").lower():
                raise ValueError("The URL did not return an HTML webpage.")
            return extract_page(response.text, str(response.url))
    raise ValueError("The page redirected too many times.")



def normalize_url(link, base_url="https://www.zaio.io/"):
    """Keep ZAIO HTML links and give duplicate URL variations one spelling."""
    url = urljoin(base_url, link)
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ("zaio.io", "www.zaio.io"):
        return None
    if parts.username or parts.password or parts.port not in (None, 443):
        return None
    path = parts.path or "/"
    suffix = Path(path).suffix.lower()
    if suffix and suffix not in (".html", ".htm"):
        return None
    # Tracking queries, page fragments, and trailing slashes are not new pages.
    path = path.rstrip("/") or "/"
    return urlunsplit(("https", "www.zaio.io", path, "", ""))


def load_robots():
    """Read the website's instructions about which paths crawlers may visit."""
    url = "https://www.zaio.io/robots.txt"
    response = httpx.get(url, timeout=30, headers={"User-Agent": "ZaioStudentRAG/1.0"})
    rules = RobotFileParser(url)
    if response.status_code == 404:
        rules.parse([])
    elif response.status_code in (401, 403):
        rules.parse(["User-agent: *", "Disallow: /"])
    else:
        response.raise_for_status()
        if response.is_redirect:
            raise ValueError("robots.txt redirected; check the crawler rules before continuing.")
        rules.parse(response.text.splitlines())
    return rules


def crawl_site(start_url="https://www.zaio.io/", max_pages=5, delay=1.0):
    """Follow a limited number of public links and keep each cleaned page's URL."""
    if max_pages <= 0:
        raise ValueError("max_pages must be greater than zero.")
    if delay < 0:
        raise ValueError("delay cannot be negative.")
    start_url = normalize_url(start_url)
    if start_url is None:
        raise ValueError("Start with an HTTPS webpage on ZAIO's website.")

    rules = load_robots()
    robot_delay = rules.crawl_delay("ZaioStudentRAG")
    if robot_delay is not None:
        delay = max(delay, robot_delay)
    pending = [start_url]
    scheduled = {start_url}
    visited = set()
    saved_urls = set()
    pages = []
    errors = []
    last_request = None

    def before_request(url):
        """Check permission and leave a pause before every HTML request."""
        nonlocal last_request
        if not rules.can_fetch("ZaioStudentRAG", url):
            raise ValueError("The website's robots.txt excludes this page.")
        if last_request is not None:
            remaining = delay - (time.monotonic() - last_request)
            if remaining > 0:
                time.sleep(remaining)
        last_request = time.monotonic()

    # Limit failed attempts too, so broken links cannot produce an endless crawl.
    while pending and len(pages) < max_pages and len(visited) < max_pages * 3:
        url = pending.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            page = read_page(url, before_request=before_request)
        except (httpx.HTTPError, ValueError) as error:
            errors.append({"url": url, "error": str(error)})
            continue

        final_url = normalize_url(page["url"])
        if final_url in saved_urls:
            continue
        saved_urls.add(final_url)
        visited.add(final_url)
        pages.append(page)

        for link in page["links"]:
            next_url = normalize_url(link, page["url"])
            if next_url is not None and next_url not in scheduled:
                scheduled.add(next_url)
                pending.append(next_url)
    return {"pages": pages, "errors": errors}


def main():
    """Preview one page or a small crawl, without changing the vector database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://www.zaio.io/")
    parser.add_argument("--crawl", action="store_true", help="Follow links to other ZAIO pages.")
    parser.add_argument("--max-pages", type=int, default=5)
    args = parser.parse_args()
    try:
        if args.crawl:
            report = crawl_site(args.url, max_pages=args.max_pages)
            for page in report["pages"]:
                print(f"{page['title']} | {len(page['text'])} characters")
                print(f"  {page['url']}")
            for error in report["errors"]:
                print(f"Skipped {error['url']}: {error['error']}")
            print(f"Read {len(report['pages'])} pages; skipped {len(report['errors'])}.")
            if not report["pages"]:
                parser.exit(1, "No useful pages were downloaded.\n")
        else:
            page = read_page(args.url)
            print(f"Title: {page['title']}")
            print(f"URL: {page['url']}")
            print(f"Extracted characters: {len(page['text'])}")
            print("\nPreview:\n" + page["text"][:600])
    except (httpx.HTTPError, ValueError) as error:
        parser.exit(1, f"Could not read website: {error}\n")


if __name__ == "__main__":
    main()
