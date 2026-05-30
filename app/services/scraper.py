from __future__ import annotations

import asyncio
import random
import re
import time
from difflib import SequenceMatcher
from typing import Iterable
from urllib.parse import urljoin, urlparse

import bs4
import requests
from bs4 import BeautifulSoup

from app.core.config import get_settings

settings = get_settings()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

TARGET_KEYWORDS = [
    "about", "contact", "services", "solutions", "team", "company",
    "who-we-are", "what-we-do", "products", "pricing", "support"
]

JS_HEAVY_DOMAINS = re.compile(
    r"(swiggy|zomato|amazon|flipkart|myntra|meesho|instagram|twitter|linkedin|facebook|youtube|netflix|hotstar|paytm|phonepe|razorpay)",
    re.IGNORECASE,
)

NOISE_PATTERN = re.compile(
    r"(cookie|consent|popup|modal|banner|overlay|gdpr|newsletter|subscribe|"
    r"login|sign\s*up|sign\s*in|accept all|privacy policy)",
    re.IGNORECASE,
)

EMAIL_PATTERN = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
PHONE_PATTERN = re.compile(
    r"(?:(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,6})"
)

CONTACT_TAGS = {"p", "h1", "h2", "h3", "address", "li", "section", "article"}


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def target_tags(tag) -> bool:
    if not hasattr(tag, "name") or tag.name is None:
        return False
    if tag.name in CONTACT_TAGS:
        if tag.name in {"p", "h1", "h2", "h3", "address"}:
            return True
        classes = " ".join(tag.get("class", []))
        return bool(NOISE_PATTERN.search(classes))
    return False


def fuzzy_match(url_path: str, keywords: Iterable[str]) -> float:
    path_lower = url_path.lower()
    best = 0.0
    for kw in keywords:
        if kw in path_lower:
            return 1.0
        best = max(best, SequenceMatcher(None, path_lower, kw).ratio())
    return best


def get_relevant_links(base_url: str, html: str, max_links: int = 4) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    base_domain = urlparse(base_url).netloc
    seen, scored = set(), []

    for tag in soup.find_all("a", href=True):
        full = urljoin(base_url, tag["href"].strip())
        parsed = urlparse(full)
        if parsed.netloc != base_domain:
            continue
        if parsed.fragment or len(parsed.query) > 30:
            continue
        path = parsed.path or "/"
        if path in seen or path == "/":
            continue
        seen.add(path)
        score = fuzzy_match(path, TARGET_KEYWORDS)
        if score > 0.3:
            scored.append((score, full))

    scored.sort(reverse=True)
    return [u for _, u in scored[:max_links]]


def extract_contacts(text: str) -> tuple[list[str], list[str]]:
    emails = sorted(set(EMAIL_PATTERN.findall(text)))
    phones = []
    for phone in PHONE_PATTERN.findall(text):
        cleaned = re.sub(r"\s+", " ", phone).strip()
        if len(re.sub(r"\D", "", cleaned)) >= 7:
            phones.append(cleaned)
    phones = sorted(set(phones))
    return emails, phones


def clean_html(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(
        ["script", "style", "nav", "footer", "header", "aside", "noscript", "form", "svg", "img", "button", "input", "select", "iframe", "meta", "link"]
    ):
        tag.decompose()

    for tag in soup.find_all(True):
        if NOISE_PATTERN.search(" ".join([str(tag.get("class", "")), str(tag.get("id", ""))])):
            tag.decompose()

    full_text = soup.get_text("\n", strip=True)
    emails, phones = extract_contacts(full_text)

    # Keep compact text but preserve useful contact data.
    pieces = [line.strip() for line in full_text.splitlines() if line.strip()]
    compact = "\n".join(pieces)
    suffix = []
    if emails:
        suffix.append("Emails: " + ", ".join(emails))
    if phones:
        suffix.append("Phones: " + ", ".join(phones))

    if suffix:
        compact = compact + "\n\n" + "\n".join(suffix)

    return compact


def fetch_url(url: str, timeout: int | None = None) -> str | None:
    timeout = timeout or settings.request_timeout
    try:
        time.sleep(random.uniform(0.2, 0.8))
        response = _session().get(url, timeout=timeout)
        if response.ok and response.text:
            return response.text
    except Exception:
        return None
    return None


def scrape_static(url: str) -> str:
    combined = []
    base_url = url.rstrip("/")

    homepage_html = fetch_url(base_url)
    if homepage_html is None:
        homepage_html = fetch_url(base_url + "/")

    if homepage_html:
        combined.append(f"[Homepage: {url}]")
        combined.append(clean_html(homepage_html))

        for link in get_relevant_links(base_url, homepage_html, max_links=settings.max_pages):
            page_html = fetch_url(link)
            if page_html:
                combined.append(f"[Page: {link}]")
                combined.append(clean_html(page_html))

    return "\n\n".join(combined)[: settings.max_chars]


async def _fetch_with_playwright(url: str, context) -> str:
    page = await context.new_page()
    try:
        async def route_handler(route):
            if route.request.resource_type in {"image", "media", "font", "stylesheet"}:
                await route.abort()
            else:
                await route.continue_()

        await page.route("**/*", route_handler)
        await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await page.wait_for_selector("body", timeout=10000)
        await asyncio.sleep(1.5)
        html = await page.content()
        return clean_html(html)
    finally:
        await page.close()


async def scrape_js_site(url: str) -> str:
    try:
        from playwright.async_api import async_playwright
    except Exception:
        return ""

    combined = []
    base_url = url.rstrip("/")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
            ],
        )
        context = await browser.new_context(
            user_agent=HEADERS["User-Agent"],
            viewport={"width": 1280, "height": 800},
            java_script_enabled=True,
            extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
        )

        try:
            homepage_text = await _fetch_with_playwright(base_url, context)
            if homepage_text:
                combined.append(f"[Homepage: {url}]")
                combined.append(homepage_text)

            # Only fetch a few likely links to keep this fast.
            homepage_html = await page_html_for_links(base_url, context)
            for link in get_relevant_links(base_url, homepage_html, max_links=settings.max_pages):
                page_text = await _fetch_with_playwright(link, context)
                if page_text:
                    combined.append(f"[Page: {link}]")
                    combined.append(page_text)

        finally:
            await context.close()
            await browser.close()

    return "\n\n".join(combined)[: settings.max_chars]


async def page_html_for_links(url: str, context) -> str:
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        return await page.content()
    finally:
        await page.close()


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    if loop.is_running():
        new_loop = asyncio.new_event_loop()
        try:
            return new_loop.run_until_complete(coro)
        finally:
            new_loop.close()
    return loop.run_until_complete(coro)


def scrape_company(url: str) -> str:
    domain = urlparse(url).netloc.lower()
    if settings.use_playwright and JS_HEAVY_DOMAINS.search(domain):
        js_text = _run_async(scrape_js_site(url))
        if js_text.strip():
            return js_text

    static_text = scrape_static(url)
    if len(static_text.strip()) < 200 and settings.use_playwright:
        js_text = _run_async(scrape_js_site(url))
        if js_text.strip():
            return js_text

    return static_text
