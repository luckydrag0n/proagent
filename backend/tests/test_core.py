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
    from app.collectors.normalizer import is_unexpanded_abbreviation

    assert normalize_institution("CMU") == "Carnegie Mellon University"
    assert normalize_institution("uc berkeley") == "University of California, Berkeley"
    assert normalize_institution("UMass") == "University of Massachusetts Amherst"
    assert normalize_institution("西湖大学") == "Westlake University"
    assert normalize_institution("爱丁堡") == "University of Edinburgh"
    assert institution_similarity("CMU", "Carnegie Mellon University") >= 0.9
    assert institution_similarity("UC Berkeley", "University of California-Berkeley") >= 0.9
    assert is_unexpanded_abbreviation("XYZU", "XYZU") is True
    assert is_unexpanded_abbreviation("CMU", "Carnegie Mellon University") is False
    assert is_unexpanded_abbreviation("University of Utah", "University of Utah") is False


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


def test_namesake_disambiguation_and_non_us_detection():
    from app.collectors.normalizer import is_likely_non_us_institution, text_mentions_institution
    from app.collectors.openalex import _filter_arxiv_for_profile

    assert is_likely_non_us_institution("Shanghai Jiao Tong University") is True
    assert is_likely_non_us_institution("Carnegie Mellon University") is False

    # DP Technology CEO snippet mentioning city 'Shanghai' does NOT mention SJTU -> rejected as namesake
    dp_snippet = "Linfeng Zhang, Chief Scientist and co-founder of DP Technology (深势科技) based in Beijing and Shanghai, creator of DeePMD."
    sjtu_snippet = "张林峰，上海交通大学人工智能学院助理教授，EPIC Lab 负责人。"
    assert text_mentions_institution(dp_snippet, "SJTU", "Shanghai Jiao Tong University") is False
    assert text_mentions_institution(sjtu_snippet, "SJTU", "Shanghai Jiao Tong University") is True

    # arXiv filter keeps distillation/video paper and drops unrelated molecular dynamics paper
    profile = [
        PaperRecord(
            title="Be Your Own Teacher: Improve the Performance of Convolutional Neural Networks via Self Distillation",
            authors=["Linfeng Zhang", "Jiebo Song", "Kaisheng Ma"],
            topics=["Knowledge Distillation", "Computer Vision"],
            url="https://example.org/1",
        )
    ]
    arxiv_cands = [
        PaperRecord(
            title="Self Distillation for Video Generation Models",
            authors=["Alice Li", "Linfeng Zhang", "Kaisheng Ma"],
            url="https://arxiv.org/abs/2601.00001",
        ),
        PaperRecord(
            title="DeePMD-kit v3: Quantum Molecular Dynamics Force Fields",
            authors=["Bob Wu", "Linfeng Zhang", "Weinan E"],
            url="https://arxiv.org/abs/2601.00002",
        ),
    ]
    kept = _filter_arxiv_for_profile(arxiv_cands, "Linfeng Zhang", profile)
    assert len(kept) == 1
    assert "Distillation" in kept[0].title


def test_v2_avatar_links_people_and_ssrf_guard():
    from bs4 import BeautifulSoup
    from app.collectors.homepage import (
        _extract_avatar_from_soup,
        _extract_links_and_email,
        _extract_people_hints_from_markdown,
    )
    from app.schemas import StarStudent

    html = """
    <html><body>
      <img src="/assets/logo-cmu.png" alt="CMU Logo" />
      <img src="/images/aviral_portrait.jpg" alt="Aviral Kumar" class="rounded-full" />
      <a href="https://scholar.google.com/citations?user=abc">Google Scholar</a>
      <a href="https://github.com/aviralkumar2907">GitHub</a>
      <a href="https://x.com/aviral_kumar2">Twitter</a>
      <a href="/lab/">CMU AIRe Lab</a>
      <a href="mailto:aviralku@andrew.cmu.edu">Email</a>
    </body></html>
    """
    soup = BeautifulSoup(html, "lxml")
    avatar = _extract_avatar_from_soup(soup, "https://aviralkumar2907.github.io/", "Aviral Kumar")
    assert avatar == "https://aviralkumar2907.github.io/images/aviral_portrait.jpg"

    links_raw = [(a.get_text(strip=True), a["href"] if a["href"].startswith(("http", "mailto:")) else f"https://aviralkumar2907.github.io{a['href']}") for a in soup.find_all("a", href=True)]
    links = _extract_links_and_email(links_raw, "", "https://aviralkumar2907.github.io/")
    assert links.google_scholar_url == "https://scholar.google.com/citations?user=abc"
    assert links.github_url == "https://github.com/aviralkumar2907"
    assert links.twitter_url == "https://x.com/aviral_kumar2"
    assert links.lab_url == "https://aviralkumar2907.github.io/lab"
    assert links.email == "aviralku@andrew.cmu.edu"

    people_md = """
    ## PhD Students
    - [Zhiyuan Liu](https://zhiyuan.github.io/) — working on World Models
    - [Alice Chen](https://alicechen.dev) — NeurIPS Oral
    """
    hints = _extract_people_hints_from_markdown(people_md, "https://example.edu/people", "Test Prof", "people")
    assert len(hints) == 2
    assert hints[0].name == "Zhiyuan Liu"
    assert hints[0].role_hint == "PhD Student"
    assert hints[0].url == "https://zhiyuan.github.io/"

    # Verify star student URL anti-hallucination
    syn = SynthesisOutput(
        star_students=[
            StarStudent(name="Zhiyuan Liu", role="PhD", homepage_url="https://fake.bad/url"),
            StarStudent(name="Unknown Bob", role="PhD", homepage_url="https://hallucinated.site/bob"),
        ]
    )
    hydrated = hydrate_and_verify_urls(
        syn,
        [],
        allowed_student_urls={"zhiyuan liu": "https://zhiyuan.github.io/"},
    )
    assert hydrated.star_students[0].homepage_url == "https://zhiyuan.github.io/"
    assert hydrated.star_students[1].homepage_url is None

    # Verify SSRF protection blocks localhost
    with TestClient(app) as client:
        resp = client.get("/api/avatar-proxy", params={"url": "http://127.0.0.1:8000/secret.png"})
        assert resp.status_code == 400

    # Verify Baidu Baike / Forbes are rejected and .edu.cn SJTU faculty page is prioritized
    from app.collectors.homepage import _is_valid_homepage_candidate, _score_homepage_candidate

    assert _is_valid_homepage_candidate("https://baike.baidu.com/en/item/Linfeng+Zhang/39946") is False
    assert _is_valid_homepage_candidate("https://www.forbes.com/profile/zhang-linfeng-1/") is False
    assert _is_valid_homepage_candidate("https://sai.sjtu.edu.cn/cn/facultydetails/zzjs/zhanglinfeng") is True

    sjtu_score = _score_homepage_candidate(
        "https://sai.sjtu.edu.cn/cn/facultydetails/zzjs/zhanglinfeng",
        "专职教师 - 上海交通大学人工智能学院",
        "",
        "Linfeng Zhang",
        "SJTU",
        "Shanghai Jiao Tong University",
    )
    random_blog_score = _score_homepage_candidate(
        "https://example.org/blog/linfeng-zhang",
        "Random post about Zhang",
        "",
        "Linfeng Zhang",
        "SJTU",
        "Shanghai Jiao Tong University",
    )
    assert sjtu_score > random_blog_score + 6.0


@pytest.mark.asyncio
async def test_search_logs_and_admin_guard(tmp_path: Path):
    db = CacheDB(db_path=tmp_path / "logs.db")
    await db.init()
    await db.log_search(
        client_ip="1.2.3.4",
        advisor_name="Kaiming He",
        institution_input="MIT",
        institution_normalized="Massachusetts Institute of Technology",
        from_cache=False,
        duration_ms=4200,
    )
    await db.log_search(
        client_ip="5.6.7.8",
        advisor_name="Kaiming He",
        institution_input="MIT",
        institution_normalized="Massachusetts Institute of Technology",
        from_cache=True,
        duration_ms=50,
    )
    analytics = await db.get_search_analytics()
    assert analytics["summary"]["total_searches"] == 2
    assert analytics["summary"]["unique_ips"] == 2
    assert analytics["summary"]["cache_hits"] == 1
    assert analytics["top_advisors"][0]["advisor_name"] == "Kaiming He"
    assert analytics["top_advisors"][0]["count"] == 2

    # Admin endpoints MUST return 403 when ADMIN_TOKEN is unset or invalid
    with TestClient(app) as client:
        assert client.get("/api/admin/search-logs").status_code == 403
        assert client.get("/api/admin/dashboard?token=wrong").status_code == 403





