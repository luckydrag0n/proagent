from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


LayerState = Literal["ok", "degraded", "empty", "failed", "skipped"]
ConfidenceLevel = Literal["high", "medium", "low", "unknown"]
RecruitingStatus = Literal["actively_recruiting", "not_taking", "limited_or_conditional", "unknown"]


# ---------------------------------------------------------------------------
# Request / Input Schemas
# ---------------------------------------------------------------------------

class AdvisorInput(BaseModel):
    name: str = Field(..., min_length=2, description="Professor full name, e.g. 'Aviral Kumar'")
    institution: str = Field(..., min_length=2, description="University or institution, e.g. 'CMU'")
    homepage_url: Optional[str] = Field(default=None, description="Optional personal or lab homepage URL")
    openalex_id: Optional[str] = Field(default=None, description="Optional OpenAlex Author ID override for disambiguation")


class BatchAnalyzeRequest(BaseModel):
    advisors: List[AdvisorInput] = Field(..., min_length=1, max_length=50)
    user_background: str = Field(
        default="",
        description="Optional applicant research background and interests for fit scoring and cold email hooks",
    )
    force_refresh: bool = Field(default=False, description="Bypass local SQLite raw-intel cache")


# ---------------------------------------------------------------------------
# Layer 1: Academic Activity & Research Drift
# ---------------------------------------------------------------------------

class PaperRecord(BaseModel):
    title: str
    year: Optional[int] = None
    publication_date: Optional[str] = None
    venue: Optional[str] = None
    cited_by_count: int = 0
    authors: List[str] = Field(default_factory=list)
    first_author: Optional[str] = None
    last_author: Optional[str] = None
    url: str
    source: Literal["openalex", "arxiv", "semantic_scholar"] = "openalex"
    topics: List[str] = Field(default_factory=list)
    abstract_snippet: Optional[str] = None


class FirstAuthorStat(BaseModel):
    author_name: str
    paper_count: int
    share_pct: float


class AuthorshipAnalysis(BaseModel):
    total_recent_papers_analyzed: int = 0
    unique_first_authors: int = 0
    top_first_authors: List[FirstAuthorStat] = Field(default_factory=list)
    top_two_concentration_pct: float = 0.0
    suspected_alphabetical_ordering: bool = False
    concentration_label: Literal["diverse", "balanced", "concentrated", "alphabetical_or_na", "insufficient_data"] = "insufficient_data"
    note: str = ""


class AcademicData(BaseModel):
    status: LayerState = "empty"
    provider_used: List[str] = Field(default_factory=list)
    message: str = ""
    author_id: Optional[str] = None
    author_display_name: Optional[str] = None
    matched_institution: Optional[str] = None
    match_confidence: ConfidenceLevel = "unknown"
    profile_url: Optional[str] = None
    orcid: Optional[str] = None
    works_count: Optional[int] = None
    cited_by_count: Optional[int] = None
    h_index: Optional[int] = None
    i10_index: Optional[int] = None
    recent_papers_24m: List[PaperRecord] = Field(default_factory=list)
    top_cited_papers: List[PaperRecord] = Field(default_factory=list)
    authorship: AuthorshipAnalysis = Field(default_factory=AuthorshipAnalysis)


# ---------------------------------------------------------------------------
# Layer 2: Funding & Grant Runway (NSF)
# ---------------------------------------------------------------------------

class GrantRecord(BaseModel):
    award_id: str
    title: str
    agency: str = "NSF"
    role: Literal["PI", "Co-PI", "Other"] = "PI"
    awardee_name: Optional[str] = None
    program_name: Optional[str] = None
    start_date: Optional[str] = None
    exp_date: Optional[str] = None
    is_active: bool = False
    estimated_total_amt: int = 0
    funds_obligated_amt: int = 0
    url: str
    abstract_snippet: Optional[str] = None


class FundingData(BaseModel):
    status: LayerState = "empty"
    message: str = ""
    scope_note: str = (
        "仅检索美国国家科学基金会 (NSF) 公开记录；不含大厂 Gift/Fellowship、DARPA/ONR、NIH 或非美国科研基金。"
    )
    active_grants_count: int = 0
    total_active_amount_usd: int = 0
    latest_expiration_date: Optional[str] = None
    runway_years_estimate: Optional[float] = None
    active_grants: List[GrantRecord] = Field(default_factory=list)
    historical_grants: List[GrantRecord] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Layer 3: Lab Ecosystem & Homepage Crawling
# ---------------------------------------------------------------------------

class CrawledPage(BaseModel):
    page_type: Literal["homepage", "lab", "people", "alumni", "prospective", "funding", "other"] = "homepage"
    url: str
    title: Optional[str] = None
    extractor: Literal["firecrawl", "jina", "local_html"] = "jina"
    markdown_excerpt: str = ""
    char_count: int = 0


class AdvisorLinks(BaseModel):
    homepage_url: Optional[str] = None
    lab_url: Optional[str] = None
    google_scholar_url: Optional[str] = None
    github_url: Optional[str] = None
    twitter_url: Optional[str] = None
    email: Optional[str] = None


class ExtractedPersonHint(BaseModel):
    name: str
    url: Optional[str] = None
    role_hint: Optional[str] = None
    context: Optional[str] = None


class HomepageData(BaseModel):
    status: LayerState = "empty"
    message: str = ""
    discovered_homepage_url: Optional[str] = None
    avatar_url: Optional[str] = None
    links: AdvisorLinks = Field(default_factory=AdvisorLinks)
    people_hints: List[ExtractedPersonHint] = Field(default_factory=list)
    pages: List[CrawledPage] = Field(default_factory=list)
    recruiting_snippets: List[str] = Field(default_factory=list)
    funding_sponsor_snippets: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Layer 4: Undercurrent Signals, Dual Affiliations & Community Chatter
# ---------------------------------------------------------------------------

class WebSignalItem(BaseModel):
    category: Literal["industry_dual_role", "career_move", "social_recruiting", "community_chatter", "general_news"] = "general_news"
    title: str
    url: str
    snippet: str
    published_date: Optional[str] = None
    source_domain: Optional[str] = None
    institution_verified: bool = False


class WebSignalsData(BaseModel):
    status: LayerState = "empty"
    provider_used: Optional[str] = None
    message: str = ""
    signals: List[WebSignalItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Evidence Pool & LLM Structured Synthesis
# ---------------------------------------------------------------------------

class EvidenceItem(BaseModel):
    evidence_id: str  # e.g., "E1", "E2"
    layer: Literal["academic", "funding", "homepage", "web_signals"]
    title: str
    url: str
    snippet: str


class EvidenceBackedClaim(BaseModel):
    text: str
    evidence_ids: List[str] = Field(default_factory=list)
    urls: List[str] = Field(default_factory=list)


class ColdEmailHook(BaseModel):
    paper_title: str
    paper_url: Optional[str] = None
    evidence_ids: List[str] = Field(default_factory=list)
    hook_text: str
    rationale: str


class StarStudent(BaseModel):
    name: str
    role: str = "PhD Student"
    homepage_url: Optional[str] = None
    recent_first_author_papers: int = 0
    highlight: str = ""
    notable_work: Optional[str] = None
    evidence_ids: List[str] = Field(default_factory=list)
    urls: List[str] = Field(default_factory=list)


CareerStage = Literal["junior_faculty", "mid_career", "senior_leader", "unknown"]


class SynthesisOutput(BaseModel):
    synthesis_mode: Literal["llm", "deterministic_fallback"] = "llm"
    executive_summary: str = ""
    research_fit_score: Optional[int] = Field(default=None, ge=1, le=10)
    research_fit_rationale: str = ""

    career_stage: CareerStage = "unknown"
    career_stage_label: str = "未明确职级"
    lab_size_estimate: str = "未检索到公开记录"
    historical_topics: List[str] = Field(default_factory=list)
    recent_topics: List[str] = Field(default_factory=list)

    research_drift_summary: str = ""
    research_drift_evidence_ids: List[str] = Field(default_factory=list)
    research_drift_urls: List[str] = Field(default_factory=list)

    recruiting_status: RecruitingStatus = "unknown"
    recruiting_summary: str = "未检索到公开记录"
    recruiting_evidence_ids: List[str] = Field(default_factory=list)
    recruiting_urls: List[str] = Field(default_factory=list)

    funding_assessment: str = "未检索到公开记录"
    funding_evidence_ids: List[str] = Field(default_factory=list)
    funding_urls: List[str] = Field(default_factory=list)

    lab_ecosystem_summary: str = "未检索到公开记录"
    student_background_profile: str = "未检索到公开记录"
    alumni_placement_summary: str = "未检索到公开记录"
    lab_evidence_ids: List[str] = Field(default_factory=list)
    lab_urls: List[str] = Field(default_factory=list)
    star_students: List[StarStudent] = Field(default_factory=list)

    industry_and_moves_summary: str = "未检索到公开记录"
    has_dual_affiliation_signal: bool = False
    industry_evidence_ids: List[str] = Field(default_factory=list)
    industry_urls: List[str] = Field(default_factory=list)

    green_flags: List[EvidenceBackedClaim] = Field(default_factory=list)
    red_flags: List[EvidenceBackedClaim] = Field(default_factory=list)
    cold_email_hooks: List[ColdEmailHook] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Full Report & Caching Envelope
# ---------------------------------------------------------------------------

class RawAdvisorIntel(BaseModel):
    advisor_key: str
    name: str
    institution_input: str
    institution_normalized: str
    homepage_url_input: Optional[str] = None
    collected_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    academic: AcademicData = Field(default_factory=AcademicData)
    funding: FundingData = Field(default_factory=FundingData)
    homepage: HomepageData = Field(default_factory=HomepageData)
    web_signals: WebSignalsData = Field(default_factory=WebSignalsData)


class AdvisorReport(BaseModel):
    report_id: str
    advisor_key: str
    name: str
    institution_input: str
    institution_normalized: str
    homepage_url: Optional[str] = None
    avatar_url: Optional[str] = None
    links: AdvisorLinks = Field(default_factory=AdvisorLinks)
    user_background: str = ""
    from_cache: bool = False
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    layer_statuses: Dict[str, LayerState] = Field(default_factory=dict)
    raw_intel: RawAdvisorIntel
    evidence_pool: List[EvidenceItem] = Field(default_factory=list)
    synthesis: SynthesisOutput = Field(default_factory=SynthesisOutput)


class ProgressEvent(BaseModel):
    event_type: Literal["advisor_start", "layer_update", "synthesis_start", "advisor_complete", "advisor_error", "batch_complete"]
    advisor_key: Optional[str] = None
    advisor_name: Optional[str] = None
    institution: Optional[str] = None
    layer: Optional[str] = None
    status: Optional[str] = None
    message: str = ""
    report: Optional[AdvisorReport] = None
    data: Optional[Dict[str, Any]] = None
