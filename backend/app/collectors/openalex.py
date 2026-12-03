from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.collectors.normalizer import (
    institution_similarity,
    is_unexpanded_abbreviation,
    normalize_institution,
    person_name_matches,
)
from app.config import get_settings
from app.schemas import (
    AcademicData,
    AuthorshipAnalysis,
    ConfidenceLevel,
    FirstAuthorStat,
    PaperRecord,
)

logger = logging.getLogger(__name__)

OPENALEX_BASE = "https://api.openalex.org"
ARXIV_API_URL = "https://export.arxiv.org/api/query"
SEMANTIC_SCHOLAR_BASE = "https://api.semanticscholar.org/graph/v1"


def _reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]], max_chars: int = 420) -> Optional[str]:
    if not inverted_index or not isinstance(inverted_index, dict):
        return None
    positions: List[Tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        if not isinstance(idxs, list):
            continue
        for idx in idxs:
            if isinstance(idx, int) and idx < 250:
                positions.append((idx, word))
    if not positions:
        return None
    positions.sort(key=lambda x: x[0])
    text = " ".join(w for _, w in positions)
    return text[:max_chars].strip()


def _is_alphabetical_by_surname(authors: List[str]) -> bool:
    if len(authors) < 3:
        return False
    surnames = []
    for a in authors:
        parts = re.findall(r"[a-zA-Z]+", a)
        if parts:
            surnames.append(parts[-1].lower())
    if len(surnames) < 3:
        return False
    return surnames == sorted(surnames)


def analyze_authorship(advisor_name: str, recent_papers: List[PaperRecord]) -> AuthorshipAnalysis:
    """Analyze first-author distribution on recent 24-month papers with alphabetical-order guard."""
    multi_author_papers = [p for p in recent_papers if len(p.authors) >= 2]
    if len(multi_author_papers) < 3:
        return AuthorshipAnalysis(
            total_recent_papers_analyzed=len(multi_author_papers),
            concentration_label="insufficient_data",
            note="近 24 个月多作者论文不足 3 篇，暂无法评估学生一作分布结构。",
        )

    # Guard against alphabetical ordering (common in Theory CS / Math)
    three_plus = [p for p in multi_author_papers if len(p.authors) >= 3]
    if len(three_plus) >= 3:
        alpha_count = sum(1 for p in three_plus if _is_alphabetical_by_surname(p.authors))
        if alpha_count / len(three_plus) >= 0.65:
            return AuthorshipAnalysis(
                total_recent_papers_analyzed=len(multi_author_papers),
                suspected_alphabetical_ordering=True,
                concentration_label="alphabetical_or_na",
                note=(
                    f"检测到 {alpha_count}/{len(three_plus)} 篇三作及以上论文按姓氏字母排序"
                    "（理论 CS/数学常见惯例），跳过一作集中度评估以免误判。"
                ),
            )

    # Filter out papers where the advisor themselves is first author (keep student/collaborator first authors)
    first_authors: List[str] = []
    for p in multi_author_papers:
        fa = p.first_author or (p.authors[0] if p.authors else None)
        if not fa:
            continue
        if person_name_matches(advisor_name, fa):
            continue
        first_authors.append(fa.strip())

    if len(first_authors) < 2:
        return AuthorshipAnalysis(
            total_recent_papers_analyzed=len(multi_author_papers),
            unique_first_authors=len(set(first_authors)),
            concentration_label="insufficient_data",
            note="近 24 个月非导师一作论文样本较少，暂无法可靠评估一作分布。",
        )

    counts = Counter(first_authors)
    total = len(first_authors)
    top_items = counts.most_common(6)
    stats = [
        FirstAuthorStat(
            author_name=name,
            paper_count=cnt,
            share_pct=round(cnt / total * 100.0, 1),
        )
        for name, cnt in top_items
    ]
    top_two_count = sum(cnt for _, cnt in top_items[:2])
    top_two_pct = round(top_two_count / total * 100.0, 1)
    unique_cnt = len(counts)

    if unique_cnt >= 5 and top_two_pct <= 40.0:
        label = "diverse"
        note = f"近 24 个月 {total} 篇论文由 {unique_cnt} 位不同一作领衔（前两名占比 {top_two_pct}%），组内产出较为百花齐放。"
    elif top_two_pct >= 60.0 and total >= 4:
        label = "concentrated"
        note = f"近 24 个月前两名一作占 {top_two_pct}%（共 {unique_cnt} 位不同一作），产出高度集中在少数核心学生/博后。"
    else:
        label = "balanced"
        note = f"近 24 个月 {total} 篇论文分布在 {unique_cnt} 位一作手中（前两名占比 {top_two_pct}%），结构相对均衡。"

    return AuthorshipAnalysis(
        total_recent_papers_analyzed=total,
        unique_first_authors=unique_cnt,
        top_first_authors=stats,
        top_two_concentration_pct=top_two_pct,
        suspected_alphabetical_ordering=False,
        concentration_label=label,
        note=note,
    )


def _parse_openalex_work(w: Dict[str, Any]) -> PaperRecord:
    authorships = w.get("authorships") or []
    authors: List[str] = []
    for a in authorships:
        disp = (a.get("author") or {}).get("display_name")
        if disp:
            authors.append(disp)

    primary_loc = w.get("primary_location") or {}
    source_obj = primary_loc.get("source") or {}
    venue = source_obj.get("display_name")
    url = (
        primary_loc.get("landing_page_url")
        or w.get("doi")
        or w.get("id")
        or "https://openalex.org"
    )
    topics = [
        t.get("display_name")
        for t in (w.get("topics") or [])[:4]
        if isinstance(t, dict) and t.get("display_name")
    ]
    return PaperRecord(
        title=(w.get("display_name") or w.get("title") or "Untitled").strip(),
        year=w.get("publication_year"),
        publication_date=w.get("publication_date"),
        venue=venue,
        cited_by_count=int(w.get("cited_by_count") or 0),
        authors=authors,
        first_author=authors[0] if authors else None,
        last_author=authors[-1] if authors else None,
        url=str(url),
        source="openalex",
        topics=topics,
        abstract_snippet=_reconstruct_abstract(w.get("abstract_inverted_index")),
    )


def _score_openalex_author(candidate: Dict[str, Any], name: str, institution_norm: str) -> Tuple[float, Optional[str], ConfidenceLevel]:
    score = 0.0
    disp_name = candidate.get("display_name") or ""
    if disp_name.lower() == name.strip().lower():
        score += 4.0
    elif person_name_matches(name, disp_name):
        score += 2.5

    best_inst_name: Optional[str] = None
    best_inst_sim = 0.0

    # Check last_known_institutions first (dominant disambiguation signal)
    for inst in candidate.get("last_known_institutions") or []:
        iname = inst.get("display_name") or ""
        sim = institution_similarity(institution_norm, iname)
        if sim > best_inst_sim:
            best_inst_sim = sim
            best_inst_name = iname

    # Check full affiliations history (handles recent faculty moves)
    hist_sim = 0.0
    hist_name: Optional[str] = None
    for aff in candidate.get("affiliations") or []:
        iname = (aff.get("institution") or {}).get("display_name") or ""
        sim = institution_similarity(institution_norm, iname)
        if sim > hist_sim:
            hist_sim = sim
            hist_name = iname

    if best_inst_sim >= 0.7:
        score += 18.0 * best_inst_sim
    elif hist_sim >= 0.7:
        score += 10.0 * hist_sim
        if not best_inst_name:
            best_inst_name = hist_name
    elif not best_inst_name:
        last_list = candidate.get("last_known_institutions") or []
        if last_list:
            best_inst_name = last_list[0].get("display_name")

    # Small tie-breaker by scholarly prominence (capped tightly so a famous namesake at another school NEVER overrides an institution match)
    cited = int(candidate.get("cited_by_count") or 0)
    works = int(candidate.get("works_count") or 0)
    score += min(1.0, (cited / 8000.0)) + min(0.5, (works / 150.0))

    if best_inst_sim >= 0.7 and person_name_matches(name, disp_name):
        conf: ConfidenceLevel = "high"
    elif hist_sim >= 0.7 and person_name_matches(name, disp_name):
        conf = "medium"
    elif person_name_matches(name, disp_name):
        conf = "low"
    else:
        conf = "unknown"

    return score, best_inst_name, conf


async def _fetch_openalex(
    client: httpx.AsyncClient,
    name: str,
    institution_norm: str,
    openalex_id: Optional[str] = None,
) -> Tuple[Optional[AcademicData], Optional[str]]:
    settings = get_settings()
    params_auth: Dict[str, str] = {}
    headers: Dict[str, str] = {"User-Agent": "AdvisorIntelAgent/1.0"}

    if settings.openalex_api_key.strip():
        params_auth["api_key"] = settings.openalex_api_key.strip()
    elif settings.openalex_email.strip():
        params_auth["mailto"] = settings.openalex_email.strip()

    try:
        chosen: Optional[Dict[str, Any]] = None
        matched_inst: Optional[str] = None
        confidence: ConfidenceLevel = "unknown"

        if openalex_id and openalex_id.strip():
            oid = openalex_id.strip().split("/")[-1]
            resp = await client.get(
                f"{OPENALEX_BASE}/authors/{oid}",
                params=params_auth,
                headers=headers,
            )
            if resp.status_code == 429:
                return None, "OpenAlex 限流 (429)：建议在 .env 配置免费的 OPENALEX_API_KEY"
            resp.raise_for_status()
            chosen = resp.json()
            last_insts = chosen.get("last_known_institutions") or []
            matched_inst = last_insts[0].get("display_name") if last_insts else None
            confidence = "high"
        else:
            search_params = {**params_auth, "search": name, "per-page": "25"}
            resp = await client.get(f"{OPENALEX_BASE}/authors", params=search_params, headers=headers)
            if resp.status_code == 429:
                return None, "OpenAlex 限流 (429)：无 Key 共享 IP 额度已耗尽，建议免费注册 OPENALEX_API_KEY"
            resp.raise_for_status()
            results = (resp.json() or {}).get("results") or []
            if not results:
                return None, "OpenAlex 未检索到匹配学者"

            scored: List[Tuple[float, Dict[str, Any], Optional[str], ConfidenceLevel]] = []
            for cand in results:
                sc, minst, conf = _score_openalex_author(cand, name, institution_norm)
                scored.append((sc, cand, minst, conf))
            scored.sort(key=lambda x: x[0], reverse=True)
            _, chosen, matched_inst, confidence = scored[0]

        author_full_id = str(chosen.get("id") or "")
        author_short_id = author_full_id.split("/")[-1] if author_full_id else ""
        summary_stats = chosen.get("summary_stats") or {}

        since_date = (datetime.now(timezone.utc) - timedelta(days=730)).strftime("%Y-%m-%d")

        recent_params = {
            **params_auth,
            "filter": f"author.id:{author_short_id},from_publication_date:{since_date}",
            "sort": "publication_date:desc",
            "per-page": "35",
        }
        top_params = {
            **params_auth,
            "filter": f"author.id:{author_short_id}",
            "sort": "cited_by_count:desc",
            "per-page": "10",
        }

        r_recent, r_top = await client.get(
            f"{OPENALEX_BASE}/works", params=recent_params, headers=headers
        ), await client.get(
            f"{OPENALEX_BASE}/works", params=top_params, headers=headers
        )

        recent_papers: List[PaperRecord] = []
        if r_recent.status_code == 200:
            for w in (r_recent.json() or {}).get("results") or []:
                recent_papers.append(_parse_openalex_work(w))

        top_papers: List[PaperRecord] = []
        if r_top.status_code == 200:
            for w in (r_top.json() or {}).get("results") or []:
                top_papers.append(_parse_openalex_work(w))

        data = AcademicData(
            status="ok",
            provider_used=["openalex"],
            message=f"OpenAlex 匹配成功（置信度: {confidence}）",
            author_id=author_short_id or None,
            author_display_name=chosen.get("display_name"),
            matched_institution=matched_inst,
            match_confidence=confidence,
            profile_url=author_full_id or None,
            orcid=chosen.get("orcid"),
            works_count=chosen.get("works_count"),
            cited_by_count=chosen.get("cited_by_count"),
            h_index=summary_stats.get("h_index"),
            i10_index=summary_stats.get("i10_index"),
            recent_papers_24m=recent_papers,
            top_cited_papers=top_papers,
        )
        return data, None
    except Exception as exc:
        logger.warning("OpenAlex collector error for %s: %s", name, exc)
        return None, f"OpenAlex 请求异常: {exc}"


async def _fetch_arxiv_recent(
    client: httpx.AsyncClient,
    name: str,
    max_results: int = 25,
) -> List[PaperRecord]:
    """Fetch recent arXiv preprints by exact author query (free, no key required)."""
    query = f'au:"{name.strip()}"'
    params = {
        "search_query": query,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
        "max_results": str(max_results),
    }
    try:
        resp = await client.get(
            ARXIV_API_URL,
            params=params,
            headers={"User-Agent": "AdvisorIntelAgent/1.0 (academic research)"},
        )
        if resp.status_code != 200:
            return []

        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        cutoff = datetime.now(timezone.utc) - timedelta(days=730)

        papers: List[PaperRecord] = []
        for entry in root.findall("atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            pub_el = entry.find("atom:published", ns)
            id_el = entry.find("atom:id", ns)
            summary_el = entry.find("atom:summary", ns)

            authors = [
                (a.find("atom:name", ns).text or "").strip()
                for a in entry.findall("atom:author", ns)
                if a.find("atom:name", ns) is not None and (a.find("atom:name", ns).text or "").strip()
            ]
            # Strict author match check to filter arXiv fuzzy hits
            if not any(person_name_matches(name, a) for a in authors):
                continue

            pub_str = (pub_el.text or "").strip() if pub_el is not None else ""
            pub_date_short: Optional[str] = None
            pub_year: Optional[int] = None
            if pub_str:
                try:
                    dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                    if dt < cutoff:
                        continue
                    pub_date_short = dt.strftime("%Y-%m-%d")
                    pub_year = dt.year
                except ValueError:
                    pass

            title = re.sub(r"\s+", " ", (title_el.text or "").strip()) if title_el is not None else "Untitled"
            url = (id_el.text or "").strip() if id_el is not None else ""
            summary = re.sub(r"\s+", " ", (summary_el.text or "").strip())[:420] if summary_el is not None else None
            categories = [
                c.attrib.get("term", "")
                for c in entry.findall("atom:category", ns)
                if c.attrib.get("term")
            ][:4]

            papers.append(
                PaperRecord(
                    title=title,
                    year=pub_year,
                    publication_date=pub_date_short,
                    venue="arXiv",
                    cited_by_count=0,
                    authors=authors,
                    first_author=authors[0] if authors else None,
                    last_author=authors[-1] if authors else None,
                    url=url or "https://arxiv.org",
                    source="arxiv",
                    topics=categories,
                    abstract_snippet=summary,
                )
            )
        return papers
    except Exception as exc:
        logger.warning("arXiv collector error for %s: %s", name, exc)
        return []


async def _fetch_semantic_scholar_fallback(
    client: httpx.AsyncClient,
    name: str,
    institution_norm: str,
) -> Optional[AcademicData]:
    """Optional Semantic Scholar fallback when OpenAlex is unavailable."""
    settings = get_settings()
    headers = {"User-Agent": "AdvisorIntelAgent/1.0"}
    if settings.semantic_scholar_api_key.strip():
        headers["x-api-key"] = settings.semantic_scholar_api_key.strip()

    try:
        resp = await client.get(
            f"{SEMANTIC_SCHOLAR_BASE}/author/search",
            params={
                "query": name,
                "limit": "5",
                "fields": "name,affiliations,url,paperCount,citationCount,hIndex,papers.title,papers.year,papers.publicationDate,papers.venue,papers.citationCount,papers.url,papers.authors",
            },
            headers=headers,
        )
        if resp.status_code != 200:
            return None
        items = (resp.json() or {}).get("data") or []
        if not items:
            return None

        def _score_s2(item: Dict[str, Any]) -> Tuple[float, Optional[str], float]:
            sc = 0.0
            iname = item.get("name") or ""
            if iname.lower() == name.strip().lower():
                sc += 3.0
            elif person_name_matches(name, iname):
                sc += 1.5
            best_sim_local = 0.0
            matched_aff: Optional[str] = None
            for aff in item.get("affiliations") or []:
                sim = institution_similarity(institution_norm, aff)
                if sim > best_sim_local:
                    best_sim_local = sim
                    matched_aff = aff
            sc += best_sim_local * 8.0
            cites = int(item.get("citationCount") or 0)
            pcnt = int(item.get("paperCount") or 0)
            sc += min(5.0, cites / 1000.0) + min(2.0, pcnt / 40.0)
            return sc, matched_aff, best_sim_local

        scored_s2 = [(_score_s2(it), it) for it in items]
        scored_s2.sort(key=lambda x: x[0][0], reverse=True)
        (_, matched_inst, best_sim), best_item = scored_s2[0]

        cutoff_year = datetime.now(timezone.utc).year - 2
        all_papers: List[PaperRecord] = []
        for p in best_item.get("papers") or []:
            authors = [a.get("name", "") for a in (p.get("authors") or []) if a.get("name")]
            all_papers.append(
                PaperRecord(
                    title=p.get("title") or "Untitled",
                    year=p.get("year"),
                    publication_date=p.get("publicationDate"),
                    venue=p.get("venue") or None,
                    cited_by_count=int(p.get("citationCount") or 0),
                    authors=authors,
                    first_author=authors[0] if authors else None,
                    last_author=authors[-1] if authors else None,
                    url=p.get("url") or best_item.get("url") or "https://www.semanticscholar.org",
                    source="semantic_scholar",
                )
            )

        recent = sorted(
            [p for p in all_papers if (p.year or 0) >= cutoff_year],
            key=lambda x: (x.publication_date or f"{x.year or 0}-01-01"),
            reverse=True,
        )[:30]
        top_cited = sorted(all_papers, key=lambda x: x.cited_by_count, reverse=True)[:10]

        return AcademicData(
            status="degraded",
            provider_used=["semantic_scholar"],
            message="OpenAlex 不可用，已自动降级为 Semantic Scholar 数据",
            author_id=str(best_item.get("authorId") or "") or None,
            author_display_name=best_item.get("name"),
            matched_institution=matched_inst,
            match_confidence="high" if best_sim >= 0.7 else "low",
            profile_url=best_item.get("url"),
            works_count=best_item.get("paperCount"),
            cited_by_count=best_item.get("citationCount"),
            h_index=best_item.get("hIndex"),
            recent_papers_24m=recent,
            top_cited_papers=top_cited,
        )
    except Exception as exc:
        logger.warning("Semantic Scholar fallback error for %s: %s", name, exc)
        return None


def _filter_arxiv_for_profile(
    arxiv_papers: List[PaperRecord],
    advisor_name: str,
    profile_papers: List[PaperRecord],
) -> List[PaperRecord]:
    """
    Guard against Romanized/common-name collisions on arXiv:
    When we already have a verified OpenAlex/S2 profile, only merge arXiv preprints
    that share at least one co-author OR >=2 domain keywords with the verified profile.
    """
    if not profile_papers or not arxiv_papers:
        return arxiv_papers

    known_coauthors = set()
    profile_keywords = set()
    stop = {
        "learning", "model", "models", "neural", "network", "networks", "using", "based",
        "method", "methods", "towards", "large", "efficient", "deep", "analysis", "system",
        "systems", "framework", "approach", "study", "via", "for", "with", "from", "and",
        "the", "that", "this", "data", "training", "performance", "optimization",
    }

    for p in profile_papers:
        for a in p.authors:
            if not person_name_matches(advisor_name, a):
                norm_a = re.sub(r"[^a-z\s]", "", a.lower()).strip()
                if len(norm_a) >= 4:
                    known_coauthors.add(norm_a)
        text = f"{p.title} {' '.join(p.topics)}".lower()
        for tok in re.findall(r"[a-z]{4,}", text):
            if tok not in stop:
                profile_keywords.add(tok)

    filtered: List[PaperRecord] = []
    for ap in arxiv_papers:
        ap_coauthors = {
            re.sub(r"[^a-z\s]", "", a.lower()).strip()
            for a in ap.authors
            if not person_name_matches(advisor_name, a)
        }
        if known_coauthors and (ap_coauthors & known_coauthors):
            filtered.append(ap)
            continue
        ap_tokens = {
            tok for tok in re.findall(r"[a-z]{4,}", f"{ap.title} {ap.abstract_snippet or ''}".lower())
            if tok not in stop
        }
        if len(ap_tokens & profile_keywords) >= 2:
            filtered.append(ap)

    return filtered


def _merge_papers(primary: List[PaperRecord], supplemental: List[PaperRecord]) -> List[PaperRecord]:
    seen_titles = {re.sub(r"[^a-z0-9]", "", p.title.lower()) for p in primary}
    merged = list(primary)
    for p in supplemental:
        norm = re.sub(r"[^a-z0-9]", "", p.title.lower())
        if norm and norm not in seen_titles:
            seen_titles.add(norm)
            merged.append(p)
    merged.sort(key=lambda x: x.publication_date or f"{x.year or 0}-01-01", reverse=True)
    return merged[:40]


async def collect_academic(
    name: str,
    institution: str,
    openalex_id: Optional[str] = None,
    timeout: Optional[float] = None,
) -> AcademicData:
    settings = get_settings()
    eff_timeout = timeout or settings.collector_timeout_seconds
    inst_norm = normalize_institution(institution)

    async with httpx.AsyncClient(timeout=eff_timeout, follow_redirects=True) as client:
        oa_data, oa_err = await _fetch_openalex(client, name, inst_norm, openalex_id=openalex_id)
        arxiv_papers = await _fetch_arxiv_recent(client, name)

        abbr_tip = (
            "；提示：检测到输入的学校名称可能为未收录简称/中文名，建议改用学校英文全称重新检索以提升精准度"
            if is_unexpanded_abbreviation(institution, inst_norm)
            else ""
        )

        if oa_data is not None:
            profile_anchor = oa_data.recent_papers_24m + oa_data.top_cited_papers
            safe_arxiv = _filter_arxiv_for_profile(arxiv_papers, name, profile_anchor)
            if safe_arxiv:
                oa_data.recent_papers_24m = _merge_papers(oa_data.recent_papers_24m, safe_arxiv)
                if "arxiv" not in oa_data.provider_used:
                    oa_data.provider_used.append("arxiv")
            if len(arxiv_papers) > len(safe_arxiv):
                oa_data.message += f"（已过滤 {len(arxiv_papers) - len(safe_arxiv)} 篇疑似同名学者 arXiv 论文）"
            if oa_data.match_confidence in ("low", "unknown") and abbr_tip:
                oa_data.message += abbr_tip
            oa_data.authorship = analyze_authorship(name, oa_data.recent_papers_24m)
            return oa_data

        # Fallback 1: Semantic Scholar
        s2_data = await _fetch_semantic_scholar_fallback(client, name, inst_norm)
        if s2_data is not None:
            profile_anchor = s2_data.recent_papers_24m + s2_data.top_cited_papers
            safe_arxiv = _filter_arxiv_for_profile(arxiv_papers, name, profile_anchor)
            if safe_arxiv:
                s2_data.recent_papers_24m = _merge_papers(s2_data.recent_papers_24m, safe_arxiv)
                s2_data.provider_used.append("arxiv")
            s2_data.message = f"{oa_err or 'OpenAlex 降级'}；已使用 Semantic Scholar + arXiv 补充"
            if s2_data.match_confidence in ("low", "unknown") and abbr_tip:
                s2_data.message += abbr_tip
            s2_data.authorship = analyze_authorship(name, s2_data.recent_papers_24m)
            return s2_data

        # Fallback 2: arXiv only
        if arxiv_papers:
            authorship = analyze_authorship(name, arxiv_papers)
            return AcademicData(
                status="degraded",
                provider_used=["arxiv"],
                message=f"{oa_err or 'OpenAlex 暂不可用'}；已降级使用 arXiv 近 24 个月预印本数据（注意：重名学者可能混入，建议核对论文机构）{abbr_tip}",
                author_display_name=name,
                match_confidence="low",
                recent_papers_24m=arxiv_papers,
                top_cited_papers=[],
                authorship=authorship,
            )

        return AcademicData(
            status="failed" if oa_err else "empty",
            provider_used=[],
            message=(oa_err or "未从 OpenAlex / Semantic Scholar / arXiv 检索到该学者公开记录") + abbr_tip,
        )
