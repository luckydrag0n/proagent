from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agent.evidence import build_evidence_pool, hydrate_and_verify_urls
from app.collectors.normalizer import institution_similarity, normalize_institution
from app.collectors.openalex import analyze_authorship
from app.db import CacheDB
from app.exporters import report_to_markdown, reports_to_csv
from app.main import app
from app.schemas import (
    AcademicData,
    AdvisorReport,
    ColdEmailHook,
    EvidenceBackedClaim,
    FundingData,
    GrantRecord,
    PaperRecord,
    RawAdvisorIntel,
    SynthesisOutput,
)


def test_institution_normalization():
    assert normalize_institution("CMU") == "Carnegie Mellon University"
    assert normalize_institution("uc berkeley") == "University of California, Berkeley"
    assert institution_similarity("CMU", "Carnegie Mellon University") >= 0.9
    assert institution_similarity("UC Berkeley", "University of California-Berkeley") >= 0.9


def test_authorship_alphabetical_guard():
    alpha_papers = [
        PaperRecord(
            title=f"Theory Paper {i}",
            year=2025,
            authors=["Alice Adams", "Bob Brown", "Charlie Chen"],
            first_author="Alice Adams",
            url=f"https://example.org/p{i}",
        )
        for i in range(4)
    ]
    res = analyze_authorship("Charlie Chen", alpha_papers)
    assert res.suspected_alphabetical_ordering is True
    assert res.concentration_label == "alphabetical_or_na"


def test_authorship_concentrated_vs_diverse():
    concentrated = [
        PaperRecord(
            title=f"Paper {i}",
            year=2025,
            authors=["Star Student" if i < 4 else f"Student {i}", "Prof X"],
            first_author="Star Student" if i < 4 else f"Student {i}",
            url=f"https://example.org/c{i}",
        )
        for i in range(5)
    ]
    res_c = analyze_authorship("Prof X", concentrated)
    assert res_c.concentration_label == "concentrated"
    assert res_c.top_two_concentration_pct >= 80.0


def test_evidence_anti_hallucination_hydration():
    raw = RawAdvisorIntel(
        advisor_key="abc123",
        name="Test Prof",
        institution_input="CMU",
        institution_normalized="Carnegie Mellon University",
        academic=AcademicData(
            status="ok",
            recent_papers_24m=[
                PaperRecord(
                    title="World Models at Scale",
                    year=2026,
                    publication_date="2026-06-01",
                    url="https://arxiv.org/abs/2606.00001",
                )
            ],
        ),
        funding=FundingData(
            status="ok",
            active_grants_count=1,
            total_active_amount_usd=500000,
            active_grants=[
                GrantRecord(
                    award_id="2400001",
                    title="Scaling RL",
                    is_active=True,
                    estimated_total_amt=500000,
                    url="https://www.nsf.gov/awardsearch/showAward?AWD_ID=2400001",
                )
            ],
        ),
    )
    pool = build_evidence_pool(raw)
    assert len(pool) == 2

    syn = SynthesisOutput(
        green_flags=[EvidenceBackedClaim(text="Active NSF grant", evidence_ids=["E2", "E999"])],
        cold_email_hooks=[
            ColdEmailHook(
                paper_title="World Models at Scale",
                paper_url="https://hallucinated.example.com/fake",
                evidence_ids=["E1"],
                hook_text="Loved your paper.",
                rationale="Matches interest.",
            ),
            ColdEmailHook(
                paper_title="Fake Paper",
                paper_url="https://hallucinated.example.com/fake2",
                evidence_ids=["E999"],
                hook_text="Fake.",
                rationale="Fake.",
            ),
        ],
    )
    hydrated = hydrate_and_verify_urls(syn, pool)
    assert hydrated.green_flags[0].evidence_ids == ["E2"]
    assert hydrated.green_flags[0].urls == ["https://www.nsf.gov/awardsearch/showAward?AWD_ID=2400001"]
    assert hydrated.cold_email_hooks[0].paper_url == "https://arxiv.org/abs/2606.00001"
    assert hydrated.cold_email_hooks[1].paper_url is None


@pytest.mark.asyncio
async def test_sqlite_cache_and_exporters(tmp_path: Path):
    db = CacheDB(db_path=tmp_path / "test.db")
    await db.init()

    raw = RawAdvisorIntel(
        advisor_key="k1",
        name="Ada Lovelace",
        institution_input="MIT",
        institution_normalized="Massachusetts Institute of Technology",
    )
    await db.save_raw_intel(raw)
    loaded_raw = await db.get_raw_intel("k1")
    assert loaded_raw is not None
    assert loaded_raw.name == "Ada Lovelace"

    report = AdvisorReport(
        report_id="k1_bg1",
        advisor_key="k1",
        name="Ada Lovelace",
        institution_input="MIT",
        institution_normalized="Massachusetts Institute of Technology",
        raw_intel=raw,
        evidence_pool=[],
        synthesis=SynthesisOutput(executive_summary="Strong pioneer.", research_fit_score=9),
    )
    await db.save_report(report)
    reports = await db.list_reports()
    assert len(reports) == 1

    md = report_to_markdown(report)
    assert "Ada Lovelace" in md
    csv_out = reports_to_csv(reports)
    assert "Ada Lovelace" in csv_out
    assert "Massachusetts Institute of Technology" in csv_out


def test_health_endpoint():
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "llm_configured" in body
        assert "providers" in body
        assert "rate_limit_per_hour" in body


def test_rate_limiter_sliding_window():
    from app.rate_limit import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(window_seconds=3600)
    ok1, rem1 = limiter.check_and_consume("1.2.3.4", cost=3, limit=5)
    assert ok1 is True and rem1 == 2
    ok2, rem2 = limiter.check_and_consume("1.2.3.4", cost=3, limit=5)
    assert ok2 is False and rem2 == 2
    ok3, rem3 = limiter.check_and_consume("5.6.7.8", cost=2, limit=5)
    assert ok3 is True and rem3 == 3

