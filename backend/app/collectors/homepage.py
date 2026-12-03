from __future__ import annotations

import asyncio
import logging
import re
from typing import List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import html2text
import httpx
from bs4 import BeautifulSoup

from app.collectors.normalizer import normalize_institution
from app.collectors.web_signals import web_search
from app.config import get_settings
from app.schemas import CrawledPage, HomepageData

logger = logging.getLogger(__name__)

EXCLUDED_HOMEPAGE_DOMAINS = (
    "scholar.google.",
    "linkedin.com",
    "wikipedia.org",
    "dblp.org",
    "semanticscholar.org",
    "openalex.org",
    "researchgate.net",
    "orcid.org",
    "arxiv.org",
    "openreview.net",
    "twitter.com",
    "x.com",
    "reddit.com",
    "youtube.com",
    "ratemyprofessors.com",
    "amazon.com",
    "acm.org",
    "ieee.org",
    "springer.com",
)

SUBPAGE_KEYWORDS: List[Tuple[str, Tuple[str, ...]]] = [
    ("prospective", ("prospective", "join", "openings", "apply", "recruiting", "admissions")),
    ("people", ("people", "team", "members", "students", "group")),
    ("alumni", ("alumni", "former", "graduated", "past-students")),
    ("lab", ("lab", "research-group", "group")),
    ("funding", ("funding", "sponsors", "grants", "support")),
]

RECRUITING_PATTERNS = re.compile(
    r"(looking for|recruiting|seeking|hiring|accepting|not taking|not accepting|"
    r"prospective (phd|students|applicants)|fall\s*202[5-9]|openings?\s+for\s+phd|"
    r"join (my|our) (lab|group)|phd (students?|positions?|openings?))",
    re.IGNORECASE,
)

FUNDING_PATTERNS = re.compile(
    r"(funded by|supported by|gratefully acknowledge|generous support|sponsors?|"
    r"\bNSF\b|\bDARPA\b|\bONR\b|\bNIH\b|\bCAREER\b|Google|OpenAI|Anthropic|NVIDIA|Amazon|Microsoft|Meta|gift|fellowship)",
    re.IGNORECASE,
)


def _is_valid_homepage_candidate(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        dom = parsed.netloc.lower()
        if any(bad in dom for bad in EXCLUDED_HOMEPAGE_DOMAINS):
            return False
        if parsed.path.lower().endswith((".pdf", ".doc", ".docx", ".ppt", ".pptx", ".zip")):
            return False
        return True
    except Exception:
        return False


def _score_homepage_candidate(url: str, title: str, name: str, institution: str) -> float:
    score = 0.0
    dom = urlparse(url).netloc.lower()
    path = urlparse(url).path.lower()
    title_l = title.lower()
    parts = [p.lower() for p in name.split() if len(p) >= 2]
    surname = parts[-1] if parts else ""
    first = parts[0] if parts else ""

    if dom.endswith(".edu") or ".ac." in dom or "github.io" in dom or "google.com/site" in f"{dom}{path}":
        score += 4.0
    if surname and (surname in dom or surname in path):
        score += 3.5
    if first and (first in dom or first in path):
        score += 1.5
    if surname and surname in title_l:
        score += 2.5
    if any(k in title_l for k in ("homepage", "home", "faculty", "professor", "lab")):
        score += 1.5
    if institution.lower().split()[0] in f"{dom} {title_l}":
        score += 1.0
    # Prefer shallow URLs over deep news articles
    depth = len([seg for seg in path.split("/") if seg])
    score -= min(3.0, depth * 0.4)
    return score


async def _discover_homepage_url(name: str, institution: str, timeout: float) -> Optional[str]:
    inst_norm = normalize_institution(institution)
    queries = [
        f"{name} {institution.strip()} homepage",
        f"{name} {inst_norm} faculty",
    ]
    candidates: List[Tuple[float, str]] = []
    for query in queries:
        results, _, _ = await web_search(query, max_results=8, timeout=timeout)
        for item in results:
            url = (item.get("url") or "").strip()
            title = (item.get("title") or "").strip()
            if not _is_valid_homepage_candidate(url):
                continue
            score = _score_homepage_candidate(url, title, name, inst_norm)
            candidates.append((score, url))
        if candidates:
            break
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


async def _fetch_via_firecrawl(client: httpx.AsyncClient, url: str, api_key: str) -> Optional[Tuple[str, Optional[str]]]:
    try:
        resp = await client.post(
            "https://api.firecrawl.dev/v1/scrape",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"url": url, "formats": ["markdown"]},
        )
        if resp.status_code != 200:
            return None
        data = (resp.json() or {}).get("data") or {}
        md = (data.get("markdown") or "").strip()
        title = (data.get("metadata") or {}).get("title")
        if len(md) >= 80:
            return md, title
    except Exception as exc:
        logger.debug("Firecrawl failed for %s: %s", url, exc)
    return None


async def _fetch_via_jina(client: httpx.AsyncClient, url: str, api_key: str = "") -> Optional[Tuple[str, Optional[str]]]:
    headers = {
        "User-Agent": "AdvisorIntelAgent/1.0",
        "Accept": "text/plain",
        "X-Return-Format": "markdown",
    }
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    try:
        resp = await client.get(f"https://r.jina.ai/{url}", headers=headers)
        if resp.status_code != 200:
            return None
        text = resp.text.strip()
        if len(text) < 80 or "AuthenticationRequiredError" in text:
            return None
        title: Optional[str] = None
        for line in text.splitlines()[:5]:
            if line.lower().startswith("title:"):
                title = line.split(":", 1)[1].strip()
                break
        return text, title
    except Exception as exc:
        logger.debug("Jina Reader failed for %s: %s", url, exc)
    return None


async def _fetch_via_local_html(
    client: httpx.AsyncClient,
    url: str,
) -> Tuple[Optional[str], Optional[str], List[Tuple[str, str]]]:
    """Direct HTTP fetch + BeautifulSoup cleanup + html2text + outbound link extraction."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            return None, None, []
        ctype = resp.headers.get("content-type", "").lower()
        if "text/html" not in ctype and "application/xhtml" not in ctype and "<html" not in resp.text[:500].lower():
            return None, None, []

        soup = BeautifulSoup(resp.text, "lxml")
        title = soup.title.string.strip() if soup.title and soup.title.string else None

        # Extract links BEFORE stripping nav/header (lab/people links are often in nav!)
        links: List[Tuple[str, str]] = []
        base_url = str(resp.url)
        for a in soup.find_all("a", href=True):
            href = (a.get("href") or "").strip()
            if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
                continue
            abs_url = urljoin(base_url, href)
            anchor_text = " ".join(a.get_text(" ", strip=True).split())
            links.append((anchor_text, abs_url))

        for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
            tag.decompose()

        converter = html2text.HTML2Text()
        converter.ignore_links = False
        converter.ignore_images = True
        converter.body_width = 0
        md = converter.handle(str(soup)).strip()
        # Collapse excessive blank lines
        md = re.sub(r"\n{3,}", "\n\n", md)
        if len(md) < 40:
            return None, title, links
        return md, title, links
    except Exception as exc:
        logger.debug("Local HTML fetch failed for %s: %s", url, exc)
        return None, None, []


def _extract_links_from_markdown(md: str, base_url: str) -> List[Tuple[str, str]]:
    links: List[Tuple[str, str]] = []
    for match in re.finditer(r"\[([^\]]{1,80})\]\((https?://[^)\s]+|/[^)\s]+)\)", md):
        text, href = match.group(1).strip(), match.group(2).strip()
        links.append((text, urljoin(base_url, href)))
    return links


def _select_subpages(homepage_url: str, links: List[Tuple[str, str]], max_subpages: int = 3) -> List[Tuple[str, str]]:
    """Pick up to 3 high-value subpages (prospective/people/alumni/lab/funding)."""
    base_parsed = urlparse(homepage_url)
    base_norm = homepage_url.rstrip("/")
    chosen: List[Tuple[str, str]] = []
    seen_urls = {base_norm}
    seen_types = set()

    for page_type, keywords in SUBPAGE_KEYWORDS:
        if len(chosen) >= max_subpages:
            break
        for anchor_text, url in links:
            norm_u = url.split("#")[0].rstrip("/")
            if norm_u in seen_urls or not _is_valid_homepage_candidate(norm_u):
                continue
            parsed = urlparse(norm_u)
            # Allow same domain OR external lab site (e.g. .edu or github.io) when keyword explicitly mentions lab/group
            same_host = parsed.netloc.lower() == base_parsed.netloc.lower()
            if not same_host and page_type not in ("lab", "people"):
                continue
            haystack = f"{anchor_text} {parsed.path}".lower()
            if any(kw in haystack for kw in keywords):
                if page_type not in seen_types:
                    chosen.append((page_type, norm_u))
                    seen_urls.add(norm_u)
                    seen_types.add(page_type)
                    break

    return chosen


def _extract_matching_lines(md: str, pattern: re.Pattern[str], max_items: int = 5) -> List[str]:
    snippets: List[str] = []
    seen = set()
    for para in re.split(r"\n{1,2}", md):
        cleaned = " ".join(para.strip().split())
        if len(cleaned) < 20 or len(cleaned) > 450:
            continue
        if pattern.search(cleaned):
            key = cleaned[:80].lower()
            if key not in seen:
                seen.add(key)
                snippets.append(cleaned)
                if len(snippets) >= max_items:
                    break
    return snippets


async def _crawl_single_page(
    client: httpx.AsyncClient,
    url: str,
    page_type: str,
    max_chars: int = 4500,
) -> Tuple[Optional[CrawledPage], List[Tuple[str, str]]]:
    settings = get_settings()
    links: List[Tuple[str, str]] = []

    # 1. Firecrawl (if configured)
    if settings.firecrawl_api_key.strip():
        fc = await _fetch_via_firecrawl(client, url, settings.firecrawl_api_key.strip())
        if fc:
            md, title = fc
            links = _extract_links_from_markdown(md, url)
            return (
                CrawledPage(
                    page_type=page_type,  # type: ignore[arg-type]
                    url=url,
                    title=title,
                    extractor="firecrawl",
                    markdown_excerpt=md[:max_chars],
                    char_count=len(md),
                ),
                links,
            )

    # 2. Jina Reader (primary free/keyed markdown extractor)
    jina = await _fetch_via_jina(client, url, settings.jina_api_key)
    if jina:
        md, title = jina
        links = _extract_links_from_markdown(md, url)
        return (
            CrawledPage(
                page_type=page_type,  # type: ignore[arg-type]
                url=url,
                title=title,
                extractor="jina",
                markdown_excerpt=md[:max_chars],
                char_count=len(md),
            ),
            links,
        )

    # 3. Local HTML fallback (crucial for cloud IPs or Jina rate-limits)
    md, title, html_links = await _fetch_via_local_html(client, url)
    if md:
        return (
            CrawledPage(
                page_type=page_type,  # type: ignore[arg-type]
                url=url,
                title=title,
                extractor="local_html",
                markdown_excerpt=md[:max_chars],
                char_count=len(md),
            ),
            html_links,
        )

    return None, []


async def collect_homepage(
    name: str,
    institution: str,
    homepage_url: Optional[str] = None,
    timeout: Optional[float] = None,
) -> HomepageData:
    settings = get_settings()
    eff_timeout = timeout or settings.collector_timeout_seconds

    target_url = (homepage_url or "").strip() or None
    if target_url and not target_url.startswith(("http://", "https://")):
        target_url = f"https://{target_url}"

    if not target_url:
        target_url = await _discover_homepage_url(name, institution, eff_timeout)

    if not target_url:
        return HomepageData(
            status="empty",
            message="未能自动定位导师个人主页 URL（建议手动补充主页链接后重试）。",
        )

    try:
        async with httpx.AsyncClient(timeout=eff_timeout, follow_redirects=True) as client:
            main_page, links = await _crawl_single_page(client, target_url, "homepage", max_chars=5000)
            if not main_page:
                return HomepageData(
                    status="failed",
                    discovered_homepage_url=target_url,
                    message=f"已定位主页 {target_url}，但抓取/解析失败（可能存在反爬或超时）。",
                )

            pages: List[CrawledPage] = [main_page]
            subpages = _select_subpages(target_url, links, max_subpages=3)
            if subpages:
                sub_results = await asyncio.gather(
                    *[_crawl_single_page(client, u, pt, max_chars=3500) for pt, u in subpages],
                    return_exceptions=True,
                )
                for res in sub_results:
                    if isinstance(res, tuple) and res[0] is not None:
                        pages.append(res[0])

            recruiting_snippets: List[str] = []
            funding_snippets: List[str] = []
            for p in pages:
                recruiting_snippets.extend(_extract_matching_lines(p.markdown_excerpt, RECRUITING_PATTERNS, max_items=3))
                funding_snippets.extend(_extract_matching_lines(p.markdown_excerpt, FUNDING_PATTERNS, max_items=3))

            extractors = sorted({p.extractor for p in pages})
            status = "ok" if "local_html" not in extractors or len(pages) >= 1 else "degraded"
            msg = f"成功抓取 {len(pages)} 个页面（解析器: {', '.join(extractors)}）"

            return HomepageData(
                status=status,
                message=msg,
                discovered_homepage_url=target_url,
                pages=pages,
                recruiting_snippets=recruiting_snippets[:6],
                funding_sponsor_snippets=funding_snippets[:6],
            )
    except Exception as exc:
        logger.warning("Homepage collector error for %s (%s): %s", name, target_url, exc)
        return HomepageData(
            status="failed",
            discovered_homepage_url=target_url,
            message=f"主页采集异常: {exc}",
        )
