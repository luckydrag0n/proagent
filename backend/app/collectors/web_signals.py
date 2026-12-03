from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from app.collectors.normalizer import (
    normalize_institution,
    text_mentions_institution,
)
from app.config import get_settings
from app.schemas import WebSignalItem, WebSignalsData

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def _extract_domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().lstrip("www.")
    except Exception:
        return ""


async def _tavily_search(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
) -> List[Dict[str, Any]]:
    settings = get_settings()
    payload = {
        "api_key": settings.tavily_api_key.strip(),
        "query": query,
        "max_results": max_results,
        "search_depth": search_depth,
        "include_answer": False,
    }
    resp = await client.post(TAVILY_SEARCH_URL, json=payload)
    resp.raise_for_status()
    data = resp.json() or {}
    results = []
    for item in data.get("results") or []:
        results.append(
            {
                "title": item.get("title") or "",
                "url": item.get("url") or "",
                "snippet": item.get("content") or "",
                "published_date": item.get("published_date"),
            }
        )
    return results


def _ddgs_search_sync(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    from ddgs import DDGS

    results: List[Dict[str, Any]] = []
    with DDGS() as ddgs:
        raw = ddgs.text(query, max_results=max_results) or []
        for item in raw:
            results.append(
                {
                    "title": item.get("title") or "",
                    "url": item.get("href") or item.get("url") or "",
                    "snippet": item.get("body") or item.get("snippet") or "",
                    "published_date": None,
                }
            )
    return results


async def web_search(
    query: str,
    max_results: int = 5,
    timeout: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], str, Optional[str]]:
    """
    Unified web search helper.
    Uses Tavily when TAVILY_API_KEY is configured; otherwise falls back to ddgs (DuckDuckGo metasearch).
    Returns: (results, provider_name, error_message_if_any)
    """
    settings = get_settings()
    eff_timeout = timeout or settings.collector_timeout_seconds

    if settings.tavily_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=eff_timeout, follow_redirects=True) as client:
                items = await _tavily_search(client, query, max_results=max_results)
                return items, "tavily", None
        except Exception as exc:
            logger.warning("Tavily search failed for '%s': %s; falling back to ddgs", query, exc)

    try:
        items = await asyncio.wait_for(
            asyncio.to_thread(_ddgs_search_sync, query, max_results),
            timeout=eff_timeout,
        )
        return items, "ddgs", None
    except Exception as exc:
        logger.warning("ddgs search failed for '%s': %s", query, exc)
        return [], "ddgs", str(exc)


LOW_SIGNAL_DOMAINS = (
    "scholar.google.",
    "dl.acm.org",
    "dblp.org",
    "orcid.org",
    "semanticscholar.org",
    "openalex.org",
    "researchgate.net",
    "ieeexplore.ieee.org",
    "arxiv.org",
)


def _classify_signal(url: str, title: str, snippet: str, default_cat: str) -> str:
    combined = f"{title} {snippet} {url}".lower()
    domain = _extract_domain(url)
    if "reddit.com" in domain or "thegradcafe" in domain:
        return "community_chatter"
    if any(k in combined for k in ("co-founder", "cofounder", "cto", "chief scientist", "vice president", "vp of", "joins ", "joined ", "startup", "sabbatical", "physical intelligence", "deepmind", "openai", "anthropic", "meta ai", "nvidia")):
        return "industry_dual_role"
    if any(k in combined for k in ("looking for phd", "recruiting phd", "hiring phd", "apply to work with me", "prospective phd")):
        return "social_recruiting"
    if any(k in combined for k in ("moving to", "joining the faculty", "new faculty", "appointed professor", "leaves ")):
        return "career_move"
    return default_cat


async def collect_web_signals(
    name: str,
    institution: str,
    timeout: Optional[float] = None,
) -> WebSignalsData:
    settings = get_settings()
    eff_timeout = timeout or settings.collector_timeout_seconds
    inst_norm = normalize_institution(institution)
    short_inst = institution.strip()
    use_tavily = bool(settings.tavily_api_key.strip())

    if use_tavily:
        queries = [
            (
                "industry_dual_role",
                f'"{name}" "{inst_norm}" (CTO OR "Chief Scientist" OR co-founder OR startup OR sabbatical OR industry OR joined)',
            ),
            (
                "career_move",
                f'"{name}" ("{short_inst}" OR "{inst_norm}") (faculty OR professor OR lab OR award OR recruiting) 2025 OR 2026',
            ),
            (
                "community_chatter",
                f'"{name}" ("{short_inst}" OR "{inst_norm}") (site:reddit.com OR site:x.com OR site:twitter.com OR "PhD students" OR "recruiting")',
            ),
        ]
    else:
        # Plain natural-language queries without boolean OR work far more reliably on ddgs
        queries = [
            ("industry_dual_role", f"{name} {short_inst} startup co-founder industry"),
            ("career_move", f"{name} {short_inst} professor news 2025 2026"),
            ("community_chatter", f"{name} {short_inst} PhD students recruiting reddit"),
        ]

    all_raw: List[Tuple[str, Dict[str, Any]]] = []
    providers_used: List[str] = []
    errors: List[str] = []

    if use_tavily:
        tasks = [web_search(q, max_results=5, timeout=eff_timeout) for _, q in queries]
        results_list = await asyncio.gather(*tasks, return_exceptions=True)
        for (cat, _), res in zip(queries, results_list):
            if isinstance(res, Exception):
                errors.append(str(res))
                continue
            items, prov, err = res
            if prov not in providers_used:
                providers_used.append(prov)
            if err:
                errors.append(err)
            for item in items:
                all_raw.append((cat, item))
    else:
        for idx, (cat, q) in enumerate(queries):
            if idx > 0:
                await asyncio.sleep(0.5)
            items, prov, err = await web_search(q, max_results=5, timeout=eff_timeout)
            if prov not in providers_used:
                providers_used.append(prov)
            if err:
                errors.append(err)
            for item in items:
                all_raw.append((cat, item))

    seen_urls = set()
    signals: List[WebSignalItem] = []
    filtered_namesakes = 0
    name_parts = [p.lower() for p in name.strip().split() if len(p) >= 2]
    surname = name_parts[-1] if name_parts else ""

    for default_cat, item in all_raw:
        url = (item.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        domain = _extract_domain(url)
        if any(bad in domain for bad in LOW_SIGNAL_DOMAINS):
            continue
        title = (item.get("title") or "").strip()
        snippet = (item.get("snippet") or "").strip()
        haystack = f"{title} {snippet} {url}"
        # Filter obvious noise that does not even mention the professor's last name
        if surname and surname not in haystack.lower():
            continue

        inst_ok = text_mentions_institution(haystack, short_inst, inst_norm)
        cat = _classify_signal(url, title, snippet, default_cat)

        # Anti-namesake guard:
        # Industry dual-role / startup / career-move hits MUST explicitly connect to the target institution;
        # otherwise famous namesakes (e.g. startup CEOs sharing a common Romanized name) contaminate the profile.
        if not inst_ok and cat in ("industry_dual_role", "career_move", "general_news"):
            filtered_namesakes += 1
            continue

        seen_urls.add(url)
        signals.append(
            WebSignalItem(
                category=cat,  # type: ignore[arg-type]
                title=title or url,
                url=url,
                snippet=" ".join(snippet.split())[:500],
                published_date=item.get("published_date"),
                source_domain=domain,
                institution_verified=inst_ok,
            )
        )

    # Prioritize institution-verified signals first
    signals.sort(key=lambda s: (not s.institution_verified, s.category))

    provider_str = "+".join(providers_used) if providers_used else None
    filter_note = f"（已自动过滤 {filtered_namesakes} 条未关联目标院校的疑似同名人物动态）" if filtered_namesakes > 0 else ""
    if signals:
        status = "ok" if not errors else "degraded"
        msg = f"通过 {provider_str} 检索到 {len(signals)} 条公开动态/舆情线索{filter_note}"
        if errors:
            msg += f"（部分子查询降级: {errors[0][:80]}）"
    elif errors:
        status = "failed"
        msg = f"搜索引擎请求受限或失败 ({provider_str}): {errors[0][:120]}"
    else:
        status = "empty"
        msg = f"通过 {provider_str or 'search'} 未检索到与 {inst_norm} 明确关联的近期动态{filter_note}"

    return WebSignalsData(
        status=status,
        provider_used=provider_str,
        message=msg,
        signals=signals[:15],
    )
