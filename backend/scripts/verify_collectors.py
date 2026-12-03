#!/usr/bin/env python3
"""
Standalone verification script for all 4 async data collectors.
Usage:
    backend/.venv/bin/python backend/scripts/verify_collectors.py
    backend/.venv/bin/python backend/scripts/verify_collectors.py "Sergey Levine" "UC Berkeley" "https://people.eecs.berkeley.edu/~svlevine/"
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.collectors.homepage import collect_homepage  # noqa: E402
from app.collectors.nsf import collect_nsf_funding  # noqa: E402
from app.collectors.openalex import collect_academic  # noqa: E402
from app.collectors.web_signals import collect_web_signals  # noqa: E402


async def run_verify(name: str, institution: str, homepage_url: str | None = None) -> None:
    print(f"=== Verifying 4-Layer Collectors for: {name} ({institution}) ===\n")

    academic, funding, homepage, web_signals = await asyncio.gather(
        collect_academic(name, institution),
        collect_nsf_funding(name, institution),
        collect_homepage(name, institution, homepage_url=homepage_url),
        collect_web_signals(name, institution),
    )

    print(f"[1] Academic ({academic.status}) | providers={academic.provider_used}")
    print(f"    Message: {academic.message}")
    print(f"    Metrics: works={academic.works_count}, citations={academic.cited_by_count}, h-index={academic.h_index}")
    print(f"    Recent 24m papers: {len(academic.recent_papers_24m)} | Top cited: {len(academic.top_cited_papers)}")
    if academic.recent_papers_24m:
        p0 = academic.recent_papers_24m[0]
        print(f"    Latest paper: [{p0.publication_date}] {p0.title} ({p0.url})")
    print(f"    Authorship: {academic.authorship.concentration_label} — {academic.authorship.note}\n")

    print(f"[2] NSF Funding ({funding.status})")
    print(f"    Message: {funding.message}")
    print(f"    Active grants: {funding.active_grants_count} | Total Active USD: ${funding.total_active_amount_usd:,} | Runway: {funding.runway_years_estimate} yrs")
    for g in funding.active_grants[:2]:
        print(f"      - [{g.role}] {g.title} (${g.estimated_total_amt:,}, exp {g.exp_date}) -> {g.url}")
    print()

    print(f"[3] Homepage & Lab ({homepage.status})")
    print(f"    Message: {homepage.message}")
    print(f"    Homepage URL: {homepage.discovered_homepage_url}")
    print(f"    Crawled pages ({len(homepage.pages)}): {[(p.page_type, p.extractor, p.char_count) for p in homepage.pages]}")
    if homepage.recruiting_snippets:
        print(f"    Recruiting snippet: {homepage.recruiting_snippets[0][:160]}")
    if homepage.funding_sponsor_snippets:
        print(f"    Sponsor snippet: {homepage.funding_sponsor_snippets[0][:160]}")
    print()

    print(f"[4] Web Signals ({web_signals.status}) | provider={web_signals.provider_used}")
    print(f"    Message: {web_signals.message}")
    for s in web_signals.signals[:3]:
        print(f"      - [{s.category}] {s.title} -> {s.url}")
    print("\n=== Verification Done ===")


if __name__ == "__main__":
    arg_name = sys.argv[1] if len(sys.argv) > 1 else "Aviral Kumar"
    arg_inst = sys.argv[2] if len(sys.argv) > 2 else "CMU"
    arg_url = sys.argv[3] if len(sys.argv) > 3 else None
    asyncio.run(run_verify(arg_name, arg_inst, arg_url))
