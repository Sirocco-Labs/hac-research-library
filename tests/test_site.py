#!/usr/bin/env python3
"""Automated checks for the built site. Run `python build.py` first.

  1. Every link and file reference inside the site points to something that exists.
  2. axe-core finds no WCAG 2.0, 2.1 or 2.2 Level A or AA problems on each kind of
     page, at desktop and phone sizes.
  3. No page scrolls sideways at 320 CSS pixels wide (WCAG 1.4.10 Reflow).
  4. Search, filters and page buttons work from the keyboard, and results are announced.
  5. The demo request form lists errors, marks the fields and moves focus correctly.
  6. No page loads anything from another website, and no page logs an error,
     including Content Security Policy errors.
  7. House style: no em dashes in the site's text.

Exits with status 1 if anything fails.
"""
from __future__ import annotations

import http.server
import json
import re
import sys
import threading
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
AXE = ROOT / "node_modules" / "axe-core" / "axe.min.js"
sys.path.insert(0, str(ROOT))
from build import SITE_BASE  # noqa: E402

WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
failures: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    print(("  ok    " if ok else "  FAIL  ") + label + ("" if ok or not detail else f"\n          {detail}"))
    if not ok:
        failures.append(label)


# ---------------------------------------------------------------- server
class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves _site at SITE_BASE and answers missing pages with 404.html, like GitHub Pages."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE), **kwargs)

    def translate_path(self, path):
        p = urlsplit(path).path
        p = "/" + p[len(SITE_BASE):] if p.startswith(SITE_BASE) else "/__outside_site__/"
        return super().translate_path(p)

    def send_error(self, code, message=None, explain=None):
        page = SITE / "404.html"
        if code != 404 or not page.exists():
            return super().send_error(code, message, explain)
        body = page.read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, *args):
        pass


# ---------------------------------------------------------------- 1. links
class Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs, self.ids, self.text = [], set(), []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
        if "id" in a:
            self.ids.add(a["id"])
        for key in ("href", "src"):
            if a.get(key) is not None and not (tag == "use"):
                self.refs.append(a[key])

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def parse(path: Path) -> Refs:
    r = Refs()
    r.feed(path.read_text(encoding="utf-8"))
    return r


def check_links() -> None:
    print("\n1. Links and files")
    pages = sorted(SITE.rglob("*.html"))
    parsed = {p: parse(p) for p in pages}
    broken, dashes = [], []
    for page, r in parsed.items():
        if "—" in "".join(r.text):
            dashes.append(str(page.relative_to(SITE)))
        for ref in r.refs:
            if re.match(r"^(https?:|mailto:|tel:|data:)", ref):
                continue
            parts = urlsplit(ref)
            if not parts.path:  # same-page link like #main
                if parts.fragment and parts.fragment not in r.ids:
                    broken.append(f"{page.relative_to(SITE)} -> {ref}")
                continue
            if parts.path.startswith("/"):
                target = SITE / unquote(parts.path[len(SITE_BASE):]) if parts.path.startswith(SITE_BASE) else None
            else:
                target = (page.parent / unquote(parts.path)).resolve()
            if target is None:
                broken.append(f"{page.relative_to(SITE)} -> {ref}")
                continue
            if target.is_dir():
                target = target / "index.html"
            if not target.exists() or SITE.resolve() not in target.resolve().parents:
                broken.append(f"{page.relative_to(SITE)} -> {ref}")
            elif parts.fragment and target.suffix == ".html" and parts.fragment not in parsed[target].ids:
                broken.append(f"{page.relative_to(SITE)} -> {ref} (missing #{parts.fragment})")
    check(not broken, f"all internal links in {len(pages)} pages resolve", "; ".join(broken[:8]))
    check(not dashes, "no em dashes in page text", ", ".join(dashes[:8]))
    one_h1 = [str(p.relative_to(SITE)) for p in pages if p.read_text(encoding="utf-8").count("<h1") != 1]
    check(not one_h1, "every page has exactly one h1", ", ".join(one_h1[:8]))


# ---------------------------------------------------------------- browser checks
def launch(p):
    try:
        return p.chromium.launch()
    except Exception:
        return p.chromium.launch(channel="chrome")


def wait_ready(page):
    if page.query_selector("#library"):
        page.wait_for_selector("#library.is-ready", timeout=10000)


def wait_until(page, js: str, timeout: float = 6.0) -> bool:
    """Poll a JavaScript expression. page.wait_for_function needs eval, which our CSP blocks."""
    end = time.time() + timeout
    while time.time() < end:
        if page.evaluate(js):
            return True
        page.wait_for_timeout(100)
    return False


def run_axe(page) -> list[str]:
    page.add_script_tag(path=str(AXE))
    found = page.evaluate(
        """async (tags) => {
            const r = await axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
            return r.violations.map(v => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(', ')}`);
        }""",
        WCAG_TAGS,
    )
    return found


def main() -> int:
    if not SITE.exists():
        print("No _site folder. Run `python build.py` first.")
        return 1
    check_links()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    base = origin + SITE_BASE

    pubs = {p["id"]: p for p in json.loads((ROOT / "src/data/publications.json").read_text(encoding="utf-8"))["publications"]}
    pages = [
        ("home", ""),
        ("library", "library/"),
        ("library with a search", "library/?q=section+515"),
        ("library with filters", "library/?topic=homelessness&type=report"),
        ("library with no results", "library/?q=zzzzqqq"),
        ("all publications", "library/all/"),
        ("publication", f"library/{pubs[27826]['slug']}/"),
        ("Spanish publication", f"library/{pubs[563]['slug']}/"),
        ("publication without a PDF", f"library/{pubs[27224]['slug']}/"),
        ("publication with a large PDF", f"library/{pubs[15136]['slug']}/"),
        ("topics", "topics/"),
        ("one topic", "topics/homelessness/"),
        ("tour", "try-it/"),
        ("accessibility statement", "accessibility/"),
        ("about", "about/"),
        ("page not found", "no-such-page/"),
    ]

    with sync_playwright() as p:
        browser = launch(p)

        print("\n2. axe-core WCAG 2.2 A and AA checks")
        for width, height, size in ((1280, 900, "desktop"), (390, 844, "phone")):
            ctx = browser.new_context(viewport={"width": width, "height": height}, bypass_csp=True)
            page = ctx.new_page()
            for name, path in pages:
                page.goto(base + path)
                wait_ready(page)
                found = run_axe(page)
                check(not found, f"{name} ({size})", "; ".join(found))
            ctx.close()

        print("\n3. Reflow at 320 pixels")
        ctx = browser.new_context(viewport={"width": 320, "height": 720})
        page = ctx.new_page()
        for name, path in pages:
            page.goto(base + path)
            wait_ready(page)
            if page.query_selector("#filters-toggle"):
                page.click("#filters-toggle")
            over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check(over <= 0, f"{name} fits at 320 px", f"{over}px too wide")
        ctx.close()

        print("\n4 and 6. Keyboard use, announcements, outside requests and errors")
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        outside, errors = [], []
        ctx.on("request", lambda r: outside.append(r.url) if not r.url.startswith(origin) else None)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"{page.url}: {m.text}") if m.type == "error" and "no-such-page" not in page.url else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url}: {e}"))
        for name, path in pages:
            page.goto(base + path)
            wait_ready(page)
            page.wait_for_load_state("networkidle")

        page.goto(base + "library/")
        wait_ready(page)
        page.keyboard.press("Tab")
        check(page.evaluate("document.activeElement.textContent.trim()") == "Skip to main content", "first Tab reaches the skip link")
        page.keyboard.press("Enter")
        check(page.evaluate("document.activeElement.id") == "main", "skip link moves focus to the main content")
        for _ in range(20):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement.id") == "q":
                break
        check(page.evaluate("document.activeElement.id") == "q", "Tab reaches the search box")
        ring = page.evaluate("(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2; })()")
        check(ring, "focused search box shows a focus outline")
        page.keyboard.type("section 515", delay=30)
        wait_until(page, "document.getElementById('status').textContent.includes('515')")
        first = page.text_content("#results li h3") or ""
        check("515" in first, "typing a search updates the results", first)
        check(page.query_selector("#results mark") is not None, "matching words are highlighted")
        check("q=section+515" in page.url, "the search is kept in the page address", page.url)

        page.fill("#q", "")
        wait_until(page, "!document.getElementById('results-heading').textContent.includes('for')")
        page.focus("#f-lang-es")
        page.keyboard.press("Space")
        wait_until(page, "document.getElementById('status').textContent.startsWith('4 ')")
        langs = page.eval_on_selector_all("#results li h3", "els => els.map(e => e.lang)")
        check(len(langs) == 4 and set(langs) == {"es"}, "Space ticks the Español filter and shows the 4 Spanish fact sheets", str(langs))
        page.keyboard.press("Space")
        wait_until(page, "document.getElementById('results-heading').textContent.startsWith('131')")

        page.focus('#pager button[data-page="2"]')
        page.keyboard.press("Enter")
        wait_until(page, "document.activeElement.id === 'results-heading'")
        check("13 to 24" in (page.text_content("#results-range") or ""), "page 2 shows results 13 to 24 and focus moves to the results heading")

        print("\n5. Request form")
        page.goto(base + f"library/{pubs[27826]['slug']}/")
        page.focus("details summary")
        page.keyboard.press("Enter")
        page.click("#request-form button[type=submit]")
        check(page.evaluate("document.activeElement.id") == "error-summary", "sending an empty form moves focus to the error summary")
        check(page.get_attribute("#r-name", "aria-invalid") == "true", "the name field is marked invalid")
        check("r-email-error" in (page.get_attribute("#r-email", "aria-describedby") or ""), "the email error is tied to the email field")
        check(page.eval_on_selector_all("#error-list a", "a => a.length") == 3, "the summary lists all three problems")
        page.click("#error-list a[href='#r-email']")
        check(page.evaluate("document.activeElement.id") == "r-email", "an error link moves focus to its field")
        page.fill("#r-name", "Test Person")
        page.fill("#r-email", "test@example.org")
        page.check("#r-format-1")
        page.click("#request-form button[type=submit]")
        check(page.evaluate("document.activeElement.id") == "request-done", "a complete form shows the confirmation and moves focus to it")

        check(not outside, "no requests to other websites", "; ".join(sorted(set(outside))[:5]))
        check(not errors, "no console errors or Content Security Policy errors", "; ".join(errors[:5]))
        ctx.close()
        browser.close()
    server.shutdown()

    print(f"\n{'All checks passed.' if not failures else str(len(failures)) + ' check(s) failed.'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
