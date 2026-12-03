export type LayerState = 'ok' | 'degraded' | 'empty' | 'failed' | 'skipped'
export type ConfidenceLevel = 'high' | 'medium' | 'low' | 'unknown'
export type RecruitingStatus = 'actively_recruiting' | 'not_taking' | 'limited_or_conditional' | 'unknown'

export interface AdvisorInput {
  name: string
  institution: string
  homepage_url?: string | null
  openalex_id?: string | null
}

export interface PaperRecord {
  title: string
  year?: number | null
  publication_date?: string | null
  venue?: string | null
  cited_by_count: number
  authors: string[]
  first_author?: string | null
  last_author?: string | null
  url: string
  source: 'openalex' | 'arxiv' | 'semantic_scholar'
  topics: string[]
  abstract_snippet?: string | null
}

export interface FirstAuthorStat {
  author_name: string
  paper_count: number
  share_pct: number
}

export interface AuthorshipAnalysis {
  total_recent_papers_analyzed: number
  unique_first_authors: number
  top_first_authors: FirstAuthorStat[]
  top_two_concentration_pct: number
  suspected_alphabetical_ordering: boolean
  concentration_label: 'diverse' | 'balanced' | 'concentrated' | 'alphabetical_or_na' | 'insufficient_data'
  note: string
}

export interface AcademicData {
  status: LayerState
  provider_used: string[]
  message: string
  author_id?: string | null
  author_display_name?: string | null
  matched_institution?: string | null
  match_confidence: ConfidenceLevel
  profile_url?: string | null
  orcid?: string | null
  works_count?: number | null
  cited_by_count?: number | null
  h_index?: number | null
  i10_index?: number | null
  recent_papers_24m: PaperRecord[]
  top_cited_papers: PaperRecord[]
  authorship: AuthorshipAnalysis
}

export interface GrantRecord {
  award_id: string
  title: string
  agency: string
  role: 'PI' | 'Co-PI' | 'Other'
  awardee_name?: string | null
  program_name?: string | null
  start_date?: string | null
  exp_date?: string | null
  is_active: boolean
  estimated_total_amt: number
  funds_obligated_amt: number
  url: string
  abstract_snippet?: string | null
}

export interface FundingData {
  status: LayerState
  message: string
  scope_note: string
  active_grants_count: number
  total_active_amount_usd: number
  latest_expiration_date?: string | null
  runway_years_estimate?: number | null
  active_grants: GrantRecord[]
  historical_grants: GrantRecord[]
}

export interface CrawledPage {
  page_type: 'homepage' | 'lab' | 'people' | 'alumni' | 'prospective' | 'funding' | 'other'
  url: string
  title?: string | null
  extractor: 'firecrawl' | 'jina' | 'local_html'
  markdown_excerpt: string
  char_count: number
}

export interface AdvisorLinks {
  homepage_url?: string | null
  lab_url?: string | null
  google_scholar_url?: string | null
  github_url?: string | null
  twitter_url?: string | null
  email?: string | null
}

export interface ExtractedPersonHint {
  name: string
  url?: string | null
  role_hint?: string | null
  context?: string | null
}

export interface HomepageData {
  status: LayerState
  message: string
  discovered_homepage_url?: string | null
  avatar_url?: string | null
  links?: AdvisorLinks
  people_hints?: ExtractedPersonHint[]
  pages: CrawledPage[]
  recruiting_snippets: string[]
  funding_sponsor_snippets: string[]
}

export interface WebSignalItem {
  category: 'industry_dual_role' | 'career_move' | 'social_recruiting' | 'community_chatter' | 'general_news'
  title: string
  url: string
  snippet: string
  published_date?: string | null
  source_domain?: string | null
  institution_verified?: boolean
}

export interface WebSignalsData {
  status: LayerState
  provider_used?: string | null
  message: string
  signals: WebSignalItem[]
}

export interface EvidenceItem {
  evidence_id: string
  layer: 'academic' | 'funding' | 'homepage' | 'web_signals'
  title: string
  url: string
  snippet: string
}

export interface EvidenceBackedClaim {
  text: string
  evidence_ids: string[]
  urls: string[]
}

export interface ColdEmailHook {
  paper_title: string
  paper_url?: string | null
  evidence_ids: string[]
  hook_text: string
  rationale: string
}

export interface StarStudent {
  name: string
  role: string
  homepage_url?: string | null
  recent_first_author_papers: number
  highlight: string
  notable_work?: string | null
  evidence_ids: string[]
  urls: string[]
}

export type CareerStage = 'junior_faculty' | 'mid_career' | 'senior_leader' | 'unknown'

export interface SynthesisOutput {
  synthesis_mode: 'llm' | 'deterministic_fallback'
  executive_summary: string
  research_fit_score?: number | null
  research_fit_rationale: string
  career_stage?: CareerStage
  career_stage_label?: string
  lab_size_estimate?: string
  historical_topics?: string[]
  recent_topics?: string[]
  research_drift_summary: string
  research_drift_evidence_ids: string[]
  research_drift_urls: string[]
  recruiting_status: RecruitingStatus
  recruiting_summary: string
  recruiting_evidence_ids: string[]
  recruiting_urls: string[]
  funding_assessment: string
  funding_evidence_ids: string[]
  funding_urls: string[]
  lab_ecosystem_summary: string
  student_background_profile: string
  alumni_placement_summary: string
  lab_evidence_ids: string[]
  lab_urls: string[]
  star_students?: StarStudent[]
  industry_and_moves_summary: string
  has_dual_affiliation_signal: boolean
  industry_evidence_ids: string[]
  industry_urls: string[]
  green_flags: EvidenceBackedClaim[]
  red_flags: EvidenceBackedClaim[]
  cold_email_hooks: ColdEmailHook[]
}

export interface RawAdvisorIntel {
  advisor_key: string
  name: string
  institution_input: string
  institution_normalized: string
  homepage_url_input?: string | null
  collected_at: string
  academic: AcademicData
  funding: FundingData
  homepage: HomepageData
  web_signals: WebSignalsData
}

export interface AdvisorReport {
  report_id: string
  advisor_key: string
  name: string
  institution_input: string
  institution_normalized: string
  homepage_url?: string | null
  avatar_url?: string | null
  links?: AdvisorLinks
  user_background: string
  from_cache: boolean
  generated_at: string
  layer_statuses: Record<string, LayerState>
  raw_intel: RawAdvisorIntel
  evidence_pool: EvidenceItem[]
  synthesis: SynthesisOutput
}

export interface ProgressEvent {
  event_type: 'advisor_start' | 'layer_update' | 'synthesis_start' | 'advisor_complete' | 'advisor_error' | 'batch_complete'
  advisor_key?: string | null
  advisor_name?: string | null
  institution?: string | null
  layer?: string | null
  status?: string | null
  message: string
  report?: AdvisorReport | null
  data?: Record<string, unknown> | null
}

export interface HealthStatus {
  status: string
  llm_configured: boolean
  llm_model?: string | null
  providers: {
    openalex_api_key: boolean
    tavily_api_key: boolean
    jina_api_key: boolean
    firecrawl_api_key: boolean
    semantic_scholar_api_key: boolean
  }
}
