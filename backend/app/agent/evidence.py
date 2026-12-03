from __future__ import annotations

from typing import Dict, List, Optional

from app.schemas import EvidenceItem, RawAdvisorIntel, SynthesisOutput


def build_evidence_pool(raw: RawAdvisorIntel) -> List[EvidenceItem]:
    """Convert all collected 4-layer facts into a strictly numbered, URL-bound evidence pool."""
    pool: List[EvidenceItem] = []
    idx = 1

    def add(layer: str, title: str, url: str, snippet: str) -> None:
        nonlocal idx
        clean_url = (url or "").strip()
        if not clean_url or not clean_url.startswith(("http://", "https://")):
            return
        pool.append(
            EvidenceItem(
                evidence_id=f"E{idx}",
                layer=layer,  # type: ignore[arg-type]
                title=title.strip()[:200],
                url=clean_url,
                snippet=" ".join((snippet or "").split())[:520],
            )
        )
        idx += 1

    # Layer 1: Academic
    ac = raw.academic
    if ac.profile_url:
        add(
            "academic",
            f"Scholar Profile: {ac.author_display_name or raw.name}",
            ac.profile_url,
            (
                f"Matched institution: {ac.matched_institution or 'N/A'} (confidence={ac.match_confidence}); "
                f"works={ac.works_count}, citations={ac.cited_by_count}, h-index={ac.h_index}"
            ),
        )
    for p in ac.recent_papers_24m[:12]:
        authors_str = ", ".join(p.authors[:5]) + (" et al." if len(p.authors) > 5 else "")
        add(
            "academic",
            f"[Recent {p.publication_date or p.year or 'N/A'}] {p.title}",
            p.url,
            f"Venue: {p.venue or p.source}; Authors: {authors_str}; Citations: {p.cited_by_count}; "
            f"Topics: {', '.join(p.topics[:3])}; Abstract: {p.abstract_snippet or ''}",
        )
    seen_paper_urls = {e.url for e in pool}
    for p in ac.top_cited_papers[:5]:
        if p.url in seen_paper_urls:
            continue
        seen_paper_urls.add(p.url)
        add(
            "academic",
            f"[Classic Top-Cited {p.year or 'N/A'}] {p.title}",
            p.url,
            f"Citations: {p.cited_by_count}; Venue: {p.venue or p.source}; Topics: {', '.join(p.topics[:3])}",
        )

    # Layer 2: Funding (NSF)
    for g in raw.funding.active_grants[:8]:
        add(
            "funding",
            f"[Active NSF {g.role} #{g.award_id}] {g.title}",
            g.url,
            f"Amount: ${g.estimated_total_amt:,}; Dates: {g.start_date} to {g.exp_date}; "
            f"Awardee: {g.awardee_name or 'N/A'}; Program: {g.program_name or 'N/A'}; {g.abstract_snippet or ''}",
        )
    for g in raw.funding.historical_grants[:2]:
        add(
            "funding",
            f"[Historical NSF {g.role} #{g.award_id}] {g.title}",
            g.url,
            f"Amount: ${g.estimated_total_amt:,}; Dates: {g.start_date} to {g.exp_date}; Awardee: {g.awardee_name or 'N/A'}",
        )

    # Layer 3: Homepage & Lab
    for page in raw.homepage.pages[:4]:
        add(
            "homepage",
            f"[{page.page_type.upper()}] {page.title or page.url}",
            page.url,
            page.markdown_excerpt[:500],
        )

    # Layer 4: Web Signals
    for sig in raw.web_signals.signals[:10]:
        ver_tag = "已核实目标院校" if sig.institution_verified else "未直接出现目标院校名称-需警惕同名"
        add(
            "web_signals",
            f"[{sig.category} | {ver_tag}] {sig.title}",
            sig.url,
            f"Domain: {sig.source_domain or ''}; Date: {sig.published_date or 'N/A'}; {sig.snippet}",
        )

    return pool


def hydrate_and_verify_urls(
    synthesis: SynthesisOutput,
    evidence_pool: List[EvidenceItem],
    allowed_student_urls: Optional[Dict[str, str]] = None,
) -> SynthesisOutput:
    """
    Anti-hallucination enforcement:
    Validate every evidence_id referenced by the LLM against the real EvidencePool,
    drop fabricated IDs, and deterministically populate real verified URLs.
    """
    ev_map: Dict[str, EvidenceItem] = {e.evidence_id.upper(): e for e in evidence_pool}
    all_real_urls = {e.url for e in evidence_pool}
    student_url_by_name: Dict[str, str] = {}
    if allowed_student_urls:
        for k, v in allowed_student_urls.items():
            if v:
                student_url_by_name[k.strip().lower()] = v
                all_real_urls.add(v)

    def resolve(ids: List[str]) -> tuple[List[str], List[str]]:
        valid_ids: List[str] = []
        urls: List[str] = []
        seen_urls = set()
        for raw_id in ids:
            norm = raw_id.strip().upper().strip("[]")
            if norm in ev_map and norm not in valid_ids:
                valid_ids.append(norm)
                u = ev_map[norm].url
                if u not in seen_urls:
                    seen_urls.add(u)
                    urls.append(u)
        return valid_ids, urls

    synthesis.research_drift_evidence_ids, synthesis.research_drift_urls = resolve(
        synthesis.research_drift_evidence_ids
    )
    synthesis.recruiting_evidence_ids, synthesis.recruiting_urls = resolve(
        synthesis.recruiting_evidence_ids
    )
    synthesis.funding_evidence_ids, synthesis.funding_urls = resolve(
        synthesis.funding_evidence_ids
    )
    synthesis.lab_evidence_ids, synthesis.lab_urls = resolve(
        synthesis.lab_evidence_ids
    )
    synthesis.industry_evidence_ids, synthesis.industry_urls = resolve(
        synthesis.industry_evidence_ids
    )

    for claim in synthesis.green_flags:
        claim.evidence_ids, claim.urls = resolve(claim.evidence_ids)
    for claim in synthesis.red_flags:
        claim.evidence_ids, claim.urls = resolve(claim.evidence_ids)

    for hook in synthesis.cold_email_hooks:
        hook.evidence_ids, resolved_urls = resolve(hook.evidence_ids)
        if resolved_urls:
            hook.paper_url = resolved_urls[0]
        else:
            if hook.paper_url and hook.paper_url not in all_real_urls:
                hook.paper_url = None

    for st in synthesis.star_students:
        st.evidence_ids, st.urls = resolve(st.evidence_ids)
        matched_hint_url = student_url_by_name.get(st.name.strip().lower())
        if matched_hint_url:
            st.homepage_url = matched_hint_url
        elif st.homepage_url and st.homepage_url not in all_real_urls:
            st.homepage_url = None

    return synthesis
