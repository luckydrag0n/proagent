from __future__ import annotations

import asyncio
import logging
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote, urljoin, urlparse

import html2text
import httpx
from bs4 import BeautifulSoup

from app.collectors.normalizer import (
    normalize_institution,
    person_name_matches,
    text_mentions_institution,
)
from app.collectors.web_signals import web_search
from app.config import get_settings
from app.schemas import AdvisorLinks, CrawledPage, ExtractedPersonHint, HomepageData

logger = logging.getLogger(__name__)

EXCLUDED_HOMEPAGE_DOMAINS = (
    "scholar.google.",
    "linkedin.com",
    "wikipedia.org",
    "wikimedia.org",
    "wikidata.org",
    "baike.baidu.com",
    "zhihu.com",
    "forbes.com",
    "crunchbase.com",
    "bloomberg.com",
    "techcrunch.com",
    "medium.com",
    "substack.com",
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
    "bilibili.com",
    "facebook.com",
    "instagram.com",
    "weibo.com",
    "sohu.com",
    "163.com",
    "sina.com",
    "qq.com",
    "csdn.net",
    "36kr.com",
    "qbitai.com",
    "aminer.cn",
    "aminer.org",
    "huggingface.co",
    "kaggle.com",
    "ratemyprofessors.com",
    "amazon.com",
    "acm.org",
    "ieee.org",
    "springer.com",
    "sciencedirect.com",
    "nature.com",
    "wiley.com",
    "pubmed.ncbi.nlm.nih.gov",
)

SUBPAGE_KEYWORDS: List[Tuple[str, Tuple[str, ...]]] = [
    ("prospective", ("prospective", "join", "openings", "apply", "recruiting", "admissions", "招生")),
    ("people", ("people", "team", "members", "students", "group", "成员")),
    ("alumni", ("alumni", "former", "graduated", "past-students")),
    ("lab", ("lab", "research-group", "group", "personal homepage", "personal website", "个人主页", "实验室")),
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

EMAIL_REGEX = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")

BAD_IMAGE_KEYWORDS = (
    "logo",
    "icon",
    "favicon",
    "badge",
    "banner",
    "sponsor",
    "university",
    "seal",
    "flag",
    "arrow",
    "button",
    "twitter",
    "github",
    "scholar",
    "orcid",
    "teaser",
    "paper",
    "figure",
    "diagram",
    "architecture",
)

GOOD_AVATAR_KEYWORDS = (
    "avatar",
    "portrait",
    "headshot",
    "profile",
    "photo",
    "me.",
    "bio",
    "face",
    "pic",
    "self",
    "author",
)

NON_PERSON_ANCHOR_WORDS = {
    "home", "homepage", "about", "research", "publications", "papers", "teaching", "courses",
    "blog", "news", "contact", "cv", "resume", "google scholar", "scholar", "github", "twitter",
    "linkedin", "email", "mail", "code", "pdf", "arxiv", "project", "demo", "video", "slides",
    "bibtex", "people", "team", "group", "lab", "alumni", "join", "openings", "prospective",
    "funding", "sponsors", "awards", "service", "misc", "talks", "press", "dataset", "website",
    "link", "here", "more", "read more", "top", "back", "next", "prev",
}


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


def _score_homepage_candidate(
    url: str,
    title: str,
    snippet: str,
    name: str,
    inst_input: str,
    inst_norm: str,
) -> float:
    score = 0.0
    dom = urlparse(url).netloc.lower()
    path = urlparse(url).path.lower()
    title_l = (title or "").lower()
    haystack = f"{dom} {path} {title_l} {(snippet or '').lower()}"
    parts = [p.lower() for p in name.split() if len(p) >= 2]
    surname = parts[-1] if parts else ""
    first = parts[0] if parts else ""

    is_academic_or_personal = (
        dom.endswith(".edu")
        or ".edu." in dom
        or ".ac." in dom
        or dom.endswith((".ethz.ch", ".epfl.ch", ".mpg.de", ".inria.fr"))
        or "github.io" in dom
        or "gitlab.io" in dom
        or "sites.google.com" in dom
        or "google.com/site" in f"{dom}{path}"
    )
    if is_academic_or_personal:
        score += 5.5
    if text_mentions_institution(haystack, inst_input, inst_norm):
        score += 4.0
    if surname and (surname in dom or surname in path):
        score += 3.5
    if first and (first in dom or first in path):
        score += 2.0
    if surname and surname in title_l:
        score += 2.5
    if any(k in title_l for k in ("homepage", "home", "faculty", "professor", "lab", "教师", "师资", "学院")):
        score += 1.5
    depth = len([seg for seg in path.split("/") if seg])
    score -= min(3.0, depth * 0.35)
    return score


async def _discover_homepage_candidates(
    name: str,
    institution: str,
    timeout: float,
    max_candidates: int = 4,
) -> List[str]:
    inst_norm = normalize_institution(institution)
    queries = [
        f"{name} {institution.strip()} homepage",
        f"{name} {inst_norm} faculty",
    ]
    seen_urls: Dict[str, float] = {}
    for query in queries:
        results, _, _ = await web_search(query, max_results=8, timeout=timeout)
        for item in results:
            url = (item.get("url") or "").strip()
            title = (item.get("title") or "").strip()
            snippet = (item.get("snippet") or "").strip()
            if not _is_valid_homepage_candidate(url):
                continue
            score = _score_homepage_candidate(url, title, snippet, name, institution, inst_norm)
            if url not in seen_urls or score > seen_urls[url]:
                seen_urls[url] = score

    if not seen_urls:
        return []
    ranked = sorted(seen_urls.items(), key=lambda x: x[1], reverse=True)
    return [u for u, _ in ranked[:max_candidates]]


def _extract_avatar_from_soup(soup: BeautifulSoup, base_url: str, advisor_name: str) -> Optional[str]:
    """Score candidate <img> and meta og:image tags to locate the professor's portrait photo."""
    name_parts = [p.lower() for p in advisor_name.split() if len(p) >= 2]
    scored: List[Tuple[float, str]] = []

    for idx, img in enumerate(soup.find_all("img", src=True)[:30]):
        raw_src = (img.get("src") or "").strip()
        if not raw_src or raw_src.startswith("data:"):
            continue
        abs_url = urljoin(base_url, raw_src)
        low_src = abs_url.lower()
        if any(low_src.endswith(ext) for ext in (".svg", ".ico", ".gif")):
            continue
        alt = (img.get("alt") or "").lower()
        cls_attr = " ".join(img.get("class") or []).lower() if isinstance(img.get("class"), list) else str(img.get("class") or "").lower()
        id_attr = (img.get("id") or "").lower()
        url_path = urlparse(abs_url).path.lower()
        meta_text = f"{url_path} {alt} {cls_attr} {id_attr}"

        if any(bad in meta_text for bad in BAD_IMAGE_KEYWORDS):
            continue

        # Skip tiny icons if explicit dimensions are given
        try:
            w = int(str(img.get("width") or "0").replace("px", ""))
            h = int(str(img.get("height") or "0").replace("px", ""))
            if (0 < w < 64) or (0 < h < 64):
                continue
        except ValueError:
            pass

        score = 1.0
        # Top-of-page images are strongly favored for faculty homepages
        if idx <= 4:
            score += 2.5
        elif idx <= 10:
            score += 1.0

        if any(good in meta_text for good in GOOD_AVATAR_KEYWORDS):
            score += 4.5
        if any(part in meta_text for part in name_parts):
            score += 5.0
        if "rounded" in cls_attr or "circle" in cls_attr:
            score += 2.0
        if any(low_src.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")):
            score += 1.0

        scored.append((score, abs_url))

    # Fallback: og:image / twitter:image if it doesn't look like a generic banner
    for prop in ("og:image", "twitter:image"):
        meta = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        if meta and meta.get("content"):
            cand = urljoin(base_url, str(meta.get("content")).strip())
            low_c = cand.lower()
            if not any(bad in low_c for bad in BAD_IMAGE_KEYWORDS) and not low_c.endswith((".svg", ".ico")):
                scored.append((2.2, cand))

    if not scored:
        return None
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1] if scored[0][0] >= 3.0 else None


def _extract_links_and_email(
    links: List[Tuple[str, str]],
    raw_text: str,
    homepage_url: str,
) -> AdvisorLinks:
    out = AdvisorLinks(homepage_url=homepage_url)
    base_host = urlparse(homepage_url).netloc.lower()

    for anchor_text, raw_url in links:
        u = (raw_url or "").strip()
        low_u = u.lower()
        low_a = (anchor_text or "").lower()

        if low_u.startswith("mailto:") and not out.email:
            candidate_email = unquote(u[7:]).split("?")[0].strip()
            if EMAIL_REGEX.fullmatch(candidate_email):
                out.email = candidate_email
            continue

        if "scholar.google." in low_u and not out.google_scholar_url:
            out.google_scholar_url = u
        elif "github.com/" in low_u and not out.github_url:
            # Prefer profile/org URL over deep repo file URL
            path_segs = [s for s in urlparse(u).path.split("/") if s]
            if len(path_segs) <= 2:
                out.github_url = u
        elif ("twitter.com/" in low_u or "x.com/" in low_u) and not out.twitter_url:
            if "/status/" not in low_u and "/share" not in low_u:
                out.twitter_url = u
        elif not out.lab_url:
            # Detect distinct Lab / Research Group page
            if any(k in low_a for k in ("lab", "group", "research group", "epic lab", "rail", "bair")) or any(
                k in urlparse(u).path.lower() for k in ("/lab", "/group")
            ):
                norm_u = u.split("#")[0].rstrip("/")
                if norm_u != homepage_url.rstrip("/") and _is_valid_homepage_candidate(norm_u):
                    # Avoid random unrelated external links unless anchor explicitly says lab/group
                    if urlparse(norm_u).netloc.lower() == base_host or any(k in low_a for k in ("lab", "group")):
                        out.lab_url = norm_u

    if not out.email and raw_text:
        m = EMAIL_REGEX.search(raw_text)
        if m:
            email = m.group(0)
            if not any(bad in email.lower() for bad in ("example.com", "noreply", "w3.org")):
                out.email = email

    return out


def _looks_like_person_name(text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) < 4 or len(cleaned) > 36:
        return False
    low = cleaned.lower()
    if low in NON_PERSON_ANCHOR_WORDS:
        return False
    if low.startswith(("prof.", "prof ", "dr.", "dr ", "mr.", "ms.")):
        return False
    if any(
        bad in low.split()
        for bad in ("join", "us", "gallery", "group", "lab", "research", "project", "center", "institute", "university", "school", "department", "news", "blog", "paper", "code", "model", "openings")
    ):
        return False
    if any(ch in cleaned for ch in ("http", "@", "/", ":", "?", "#", "[", "]", "(", ")", "{", "}", "|", "→", "↗")):
        return False
    # English 2-3 word capitalized name (e.g. "Zhiyuan Liu", "K. Chen") or 2-4 CJK characters
    if re.fullmatch(r"[\u4e00-\u9fff]{2,4}", cleaned):
        return True
    words = cleaned.split()
    if 2 <= len(words) <= 3:
        if all(re.fullmatch(r"[A-Z][a-zA-Z\-'\.]{0,18}", w) for w in words):
            return True
    return False


def _extract_people_hints_from_markdown(
    md: str,
    base_url: str,
    advisor_name: str,
    page_type: str,
) -> List[ExtractedPersonHint]:
    """Extract likely PhD/Postdoc/Alumni names, personal homepage URLs, and surrounding role context."""
    hints: List[ExtractedPersonHint] = []
    seen_names = set()
    current_role = "Alumni" if page_type == "alumni" else "Lab Member"

    for raw_line in md.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low_line = line.lower()

        # Track section headings for role context
        if line.startswith("#") or len(line) < 45:
            if any(k in low_line for k in ("postdoc", "post-doc")):
                current_role = "Postdoc"
            elif any(k in low_line for k in ("ph.d", "phd", "doctoral")):
                current_role = "PhD Student"
            elif any(k in low_line for k in ("master", "m.s.", "ms student")):
                current_role = "Master Student"
            elif any(k in low_line for k in ("alumni", "former", "graduated")):
                current_role = "Alumni"
            elif any(k in low_line for k in ("intern", "visiting", "undergrad")):
                current_role = "Research Intern / Undergrad"

        # Find markdown links [Person Name](url)
        for match in re.finditer(r"\[([^\]]{2,40})\]\((https?://[^)\s]+|/[^)\s]+)\)", line):
            label, href = match.group(1).strip(), match.group(2).strip()
            if not _looks_like_person_name(label):
                continue
            if person_name_matches(advisor_name, label):
                continue
            norm_key = label.lower()
            if norm_key in seen_names:
                continue
            abs_u = urljoin(base_url, href)
            if any(bad in abs_u.lower() for bad in ("arxiv.org", "doi.org", "pdf", "openreview.net", "youtube.com")):
                continue
            seen_names.add(norm_key)
            hints.append(
                ExtractedPersonHint(
                    name=label,
                    url=abs_u,
                    role_hint=current_role,
                    context=" ".join(line.split())[:180],
                )
            )
            if len(hints) >= 24:
                return hints

    return hints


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


async def _fetch_raw_html_soup(client: httpx.AsyncClient, url: str) -> Tuple[Optional[BeautifulSoup], str]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        resp = await client.get(url, headers=headers, timeout=12.0)
        if resp.status_code != 200:
            return None, url
        ctype = resp.headers.get("content-type", "").lower()
        if "text/html" not in ctype and "application/xhtml" not in ctype and "<html" not in resp.text[:500].lower():
            return None, url
        return BeautifulSoup(resp.text, "lxml"), str(resp.url)
    except Exception as exc:
        logger.debug("Raw HTML fetch failed for %s: %s", url, exc)
        return None, url


def _soup_to_markdown_and_links(soup: BeautifulSoup, base_url: str) -> Tuple[Optional[str], Optional[str], List[Tuple[str, str]]]:
    title = soup.title.string.strip() if soup.title and soup.title.string else None

    links: List[Tuple[str, str]] = []
    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "tel:")):
            continue
        abs_url = href if href.lower().startswith("mailto:") else urljoin(base_url, href)
        anchor_text = " ".join(a.get_text(" ", strip=True).split())
        links.append((anchor_text, abs_url))

    # Clone-free destructive cleanup only after extracting links
    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()

    converter = html2text.HTML2Text()
    converter.ignore_links = False
    converter.ignore_images = True
    converter.body_width = 0
    md = converter.handle(str(soup)).strip()
    md = re.sub(r"\n{3,}", "\n\n", md)
    if len(md) < 40:
        return None, title, links
    return md, title, links


def _extract_links_from_markdown(md: str, base_url: str) -> List[Tuple[str, str]]:
    links: List[Tuple[str, str]] = []
    for match in re.finditer(r"\[([^\]]{1,80})\]\((https?://[^)\s]+|/[^)\s]+|mailto:[^)\s]+)\)", md):
        text, href = match.group(1).strip(), match.group(2).strip()
        abs_u = href if href.lower().startswith("mailto:") else urljoin(base_url, href)
        links.append((text, abs_u))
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
            if url.lower().startswith("mailto:"):
                continue
            norm_u = url.split("#")[0].rstrip("/")
            if norm_u in seen_urls or not _is_valid_homepage_candidate(norm_u):
                continue
            parsed = urlparse(norm_u)
            same_host = parsed.netloc.lower() == base_parsed.netloc.lower()
            if not same_host and page_type not in ("lab", "people"):
                continue
            haystack = f"{anchor_text} {parsed.path}".lower()
            if any(bad in haystack for bad in ("administration", "admin", "staff", "login", "privacy", "sitemap")):
                continue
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
    advisor_name: str,
    max_chars: int = 4500,
    extract_avatar: bool = False,
) -> Tuple[Optional[CrawledPage], List[Tuple[str, str]], Optional[str]]:
    settings = get_settings()
    links: List[Tuple[str, str]] = []
    avatar_url: Optional[str] = None

    # Fetch lightweight raw HTML in parallel for homepage to reliably grab portrait <img> + mailto/social links
    raw_soup: Optional[BeautifulSoup] = None
    final_url = url
    if extract_avatar:
        raw_soup, final_url = await _fetch_raw_html_soup(client, url)
        if raw_soup is not None:
            avatar_url = _extract_avatar_from_soup(raw_soup, final_url, advisor_name)
            for a in raw_soup.find_all("a", href=True):
                href = (a.get("href") or "").strip()
                if not href or href.startswith(("#", "javascript:", "tel:")):
                    continue
                abs_u = href if href.lower().startswith("mailto:") else urljoin(final_url, href)
                links.append((" ".join(a.get_text(" ", strip=True).split()), abs_u))

    # 1. Firecrawl (if configured)
    if settings.firecrawl_api_key.strip():
        fc = await _fetch_via_firecrawl(client, url, settings.firecrawl_api_key.strip())
        if fc:
            md, title = fc
            links.extend(_extract_links_from_markdown(md, final_url))
            return (
                CrawledPage(
                    page_type=page_type,  # type: ignore[arg-type]
                    url=final_url,
                    title=title,
                    extractor="firecrawl",
                    markdown_excerpt=md[:max_chars],
                    char_count=len(md),
                ),
                links,
                avatar_url,
            )

    # 2. Jina Reader (primary free/keyed markdown extractor)
    jina = await _fetch_via_jina(client, url, settings.jina_api_key)
    if jina:
        md, title = jina
        links.extend(_extract_links_from_markdown(md, final_url))
        return (
            CrawledPage(
                page_type=page_type,  # type: ignore[arg-type]
                url=final_url,
                title=title,
                extractor="jina",
                markdown_excerpt=md[:max_chars],
                char_count=len(md),
            ),
            links,
            avatar_url,
        )

    # 3. Local HTML fallback (crucial for cloud IPs or Jina rate-limits)
    if raw_soup is None:
        raw_soup, final_url = await _fetch_raw_html_soup(client, url)
        if raw_soup is not None and extract_avatar and not avatar_url:
            avatar_url = _extract_avatar_from_soup(raw_soup, final_url, advisor_name)

    if raw_soup is not None:
        md, title, html_links = _soup_to_markdown_and_links(raw_soup, final_url)
        links.extend(html_links)
        if md:
            return (
                CrawledPage(
                    page_type=page_type,  # type: ignore[arg-type]
                    url=final_url,
                    title=title,
                    extractor="local_html",
                    markdown_excerpt=md[:max_chars],
                    char_count=len(md),
                ),
                links,
                avatar_url,
            )

    return None, links, avatar_url


async def collect_homepage(
    name: str,
    institution: str,
    homepage_url: Optional[str] = None,
    timeout: Optional[float] = None,
) -> HomepageData:
    settings = get_settings()
    eff_timeout = timeout or settings.collector_timeout_seconds

    explicit_url = (homepage_url or "").strip() or None
    if explicit_url and not explicit_url.startswith(("http://", "https://")):
        explicit_url = f"https://{explicit_url}"

    candidate_urls: List[str] = []
    if explicit_url:
        candidate_urls.append(explicit_url)
    else:
        candidate_urls = await _discover_homepage_candidates(name, institution, eff_timeout, max_candidates=4)

    if not candidate_urls:
        return HomepageData(
            status="empty",
            message="未能自动定位导师个人主页 URL（建议手动补充主页链接后重试）。",
        )

    try:
        async with httpx.AsyncClient(timeout=eff_timeout, follow_redirects=True) as client:
            main_page: Optional[CrawledPage] = None
            main_links: List[Tuple[str, str]] = []
            avatar_url: Optional[str] = None
            tried_urls: List[str] = []
            remaining_candidates: List[str] = []

            for idx, cand_url in enumerate(candidate_urls):
                tried_urls.append(cand_url)
                page, links, av = await _crawl_single_page(
                    client,
                    cand_url,
                    "homepage",
                    advisor_name=name,
                    max_chars=5200,
                    extract_avatar=True,
                )
                if page and page.char_count >= 100:
                    main_page = page
                    main_links = links
                    avatar_url = av
                    remaining_candidates = candidate_urls[idx + 1 :]
                    break

            if not main_page:
                return HomepageData(
                    status="failed",
                    discovered_homepage_url=tried_urls[0],
                    links=AdvisorLinks(homepage_url=tried_urls[0]),
                    message=f"已尝试抓取 {len(tried_urls)} 个候选主页（首候选: {tried_urls[0]}），均超时或被反爬拦截；建议手动填入精确主页 URL 重试。",
                )

            pages: List[CrawledPage] = [main_page]
            all_links: List[Tuple[str, str]] = list(main_links)
            subpages = _select_subpages(main_page.url, main_links, max_subpages=3)

            # If we have a distinct secondary discovered candidate (e.g., personal github.io + official faculty page), include it if slots remain
            if len(subpages) < 3 and remaining_candidates:
                main_host = urlparse(main_page.url).netloc.lower()
                for extra_u in remaining_candidates:
                    if len(subpages) >= 3:
                        break
                    if urlparse(extra_u).netloc.lower() != main_host:
                        subpages.append(("lab", extra_u))
                        break

            if subpages:
                sub_results = await asyncio.gather(
                    *[
                        _crawl_single_page(
                            client,
                            u,
                            pt,
                            advisor_name=name,
                            max_chars=3800,
                            extract_avatar=(avatar_url is None),
                        )
                        for pt, u in subpages
                    ],
                    return_exceptions=True,
                )
                for res in sub_results:
                    if isinstance(res, tuple) and res[0] is not None:
                        pages.append(res[0])
                        all_links.extend(res[1])
                        if not avatar_url and res[2]:
                            avatar_url = res[2]

            recruiting_snippets: List[str] = []
            funding_snippets: List[str] = []
            people_hints: List[ExtractedPersonHint] = []
            seen_people = set()

            combined_md = "\n\n".join(p.markdown_excerpt for p in pages)
            advisor_links = _extract_links_and_email(all_links, combined_md, main_page.url)
            if not advisor_links.lab_url:
                for p in pages:
                    if p.page_type in ("lab", "people") and p.url.rstrip("/") != main_page.url.rstrip("/"):
                        advisor_links.lab_url = p.url
                        break

            for p in pages:
                recruiting_snippets.extend(_extract_matching_lines(p.markdown_excerpt, RECRUITING_PATTERNS, max_items=3))
                funding_snippets.extend(_extract_matching_lines(p.markdown_excerpt, FUNDING_PATTERNS, max_items=3))
                if p.page_type in ("people", "lab", "alumni", "homepage"):
                    for h in _extract_people_hints_from_markdown(p.markdown_excerpt, p.url, name, p.page_type):
                        key = h.name.lower()
                        if key not in seen_people:
                            seen_people.add(key)
                            people_hints.append(h)

            extractors = sorted({p.extractor for p in pages})
            status = "ok"
            extras = []
            if avatar_url:
                extras.append("已提取头像")
            if advisor_links.lab_url:
                extras.append("已定位Lab主页")
            if people_hints:
                extras.append(f"解析到{len(people_hints)}位成员线索")
            extra_str = f"，{'、'.join(extras)}" if extras else ""
            msg = f"成功抓取 {len(pages)} 个页面（解析器: {', '.join(extractors)}{extra_str}）"

            return HomepageData(
                status=status,
                message=msg,
                discovered_homepage_url=main_page.url,
                avatar_url=avatar_url,
                links=advisor_links,
                people_hints=people_hints[:25],
                pages=pages,
                recruiting_snippets=recruiting_snippets[:6],
                funding_sponsor_snippets=funding_snippets[:6],
            )
    except Exception as exc:
        logger.warning("Homepage collector error for %s (%s): %s", name, candidate_urls[0], exc)
        return HomepageData(
            status="failed",
            discovered_homepage_url=candidate_urls[0],
            links=AdvisorLinks(homepage_url=candidate_urls[0]),
            message=f"主页采集异常: {exc}",
        )
