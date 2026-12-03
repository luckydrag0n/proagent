import React, { useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  Award,
  BookOpen,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  DollarSign,
  ExternalLink,
  FileDown,
  FlaskConical,
  Globe,
  Image as ImageIcon,
  Link2,
  Mail,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Users,
  X,
} from 'lucide-react'
import { getMarkdownExportUrl } from '../api/client'
import type { AdvisorInput, AdvisorReport, EvidenceItem, StarStudent } from '../types/advisor'
import { AdvisorAvatar } from './AdvisorAvatar'
import { ShareCardModal } from './ShareCardModal'

interface AdvisorDrawerProps {
  report: AdvisorReport | null
  onClose: () => void
  onRerun: (advisor: AdvisorInput) => void
  isRunning: boolean
}

type DrawerTab = 'overview' | 'papers' | 'funding_lab' | 'hooks' | 'evidence'

function SourceBadges({
  ids,
  urls,
  evidenceMap,
}: {
  ids?: string[]
  urls?: string[]
  evidenceMap: Map<string, EvidenceItem>
}) {
  const items: { label: string; url: string; title?: string }[] = []
  if (ids && ids.length > 0) {
    for (const id of ids) {
      const ev = evidenceMap.get(id.toUpperCase())
      if (ev) {
        items.push({ label: `[${ev.evidence_id}]`, url: ev.url, title: ev.title })
      }
    }
  } else if (urls && urls.length > 0) {
    urls.forEach((u, idx) => items.push({ label: `来源${idx + 1}`, url: u }))
  }

  if (items.length === 0) return null

  return (
    <span className="ml-1.5 inline-flex flex-wrap items-center gap-1 align-middle">
      {items.map((it) => (
        <a
          key={`${it.label}-${it.url}`}
          href={it.url}
          target="_blank"
          rel="noopener noreferrer"
          title={it.title || it.url}
          className="inline-flex items-center gap-0.5 rounded bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-blue-700 transition hover:bg-blue-100"
        >
          {it.label}
          <ExternalLink className="h-2.5 w-2.5" />
        </a>
      ))}
    </span>
  )
}

function StarStudentGrid({
  students,
  evidenceMap,
}: {
  students: StarStudent[]
  evidenceMap: Map<string, EvidenceItem>
}) {
  if (!students || students.length === 0) return null
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-slate-700 uppercase">
          <Award className="h-4 w-4 text-blue-600" />
          组内核心 / 明星学生（{students.length}）
        </h3>
        <span className="text-[11px] text-slate-400">结合近 24 月高频一作与 Lab People 页面交叉匹配</span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {students.map((st, idx) => (
          <div
            key={`${st.name}-${idx}`}
            className="flex flex-col justify-between rounded-lg border border-slate-200/80 bg-slate-50/50 p-3 transition hover:border-blue-200 hover:bg-white"
          >
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  {st.homepage_url ? (
                    <a
                      href={st.homepage_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-bold text-blue-700 hover:underline"
                    >
                      {st.name}
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  ) : (
                    <span className="text-xs font-bold text-slate-900">{st.name}</span>
                  )}
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                    <span className="rounded bg-slate-200/70 px-1.5 py-0.2 text-[10px] font-medium text-slate-700">
                      {st.role}
                    </span>
                    {st.recent_first_author_papers > 0 && (
                      <span className="rounded bg-blue-50 px-1.5 py-0.2 font-mono text-[10px] font-medium text-blue-700">
                        近24月一作 {st.recent_first_author_papers} 篇
                      </span>
                    )}
                  </div>
                </div>
              </div>
              {st.highlight && (
                <p className="mt-2 text-xs leading-relaxed text-slate-700">
                  {st.highlight}
                  <SourceBadges ids={st.evidence_ids} urls={st.urls} evidenceMap={evidenceMap} />
                </p>
              )}
            </div>
            {st.notable_work && (
              <div className="mt-2 border-t border-slate-200/60 pt-1.5 text-[11px] text-slate-500">
                <span className="font-medium text-slate-600">代表作：</span>
                {st.notable_work}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

export const AdvisorDrawer: React.FC<AdvisorDrawerProps> = ({
  report,
  onClose,
  onRerun,
  isRunning,
}) => {
  const [activeTab, setActiveTab] = useState<DrawerTab>('overview')
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)
  const [copiedEmail, setCopiedEmail] = useState(false)
  const [showRerunBox, setShowRerunBox] = useState(false)
  const [showShareModal, setShowShareModal] = useState(false)
  const [overrideUrl, setOverrideUrl] = useState('')
  const [overrideOpenAlexId, setOverrideOpenAlexId] = useState('')

  if (!report) return null

  const { synthesis: s, raw_intel: raw } = report
  const ac = raw.academic
  const fu = raw.funding
  const hp = raw.homepage
  const ws = raw.web_signals
  const avatarUrl = report.avatar_url || hp.avatar_url
  const links = report.links || hp.links || {}
  const homepageUrl = report.homepage_url || links.homepage_url
  const labUrl = links.lab_url
  const histTopics = s.historical_topics || []
  const recTopics = s.recent_topics || []
  const starStudents = s.star_students || []

  const evidenceMap = new Map<string, EvidenceItem>()
  for (const ev of report.evidence_pool) {
    evidenceMap.set(ev.evidence_id.toUpperCase(), ev)
  }

  const handleCopyHook = async (text: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx(null), 1800)
    } catch {
      // Clipboard fallback ignored
    }
  }

  const handleCopyEmail = async (email: string) => {
    try {
      await navigator.clipboard.writeText(email)
      setCopiedEmail(true)
      setTimeout(() => setCopiedEmail(false), 1600)
    } catch {
      // Ignore
    }
  }

  const handleSubmitRerun = (e: React.FormEvent) => {
    e.preventDefault()
    onRerun({
      name: report.name,
      institution: report.institution_input,
      homepage_url: overrideUrl.trim() || homepageUrl || undefined,
      openalex_id: overrideOpenAlexId.trim() || undefined,
    })
    setShowRerunBox(false)
  }

  const tabs: { id: DrawerTab; label: string }[] = [
    { id: 'overview', label: '情报总览' },
    { id: 'papers', label: `论文与一作 (${ac.recent_papers_24m.length})` },
    { id: 'funding_lab', label: `经费与生态 (${starStudents.length || fu.active_grants_count})` },
    { id: 'hooks', label: `套磁切入点 (${s.cold_email_hooks.length})` },
    { id: 'evidence', label: `完整证据池 (${report.evidence_pool.length})` },
  ]

  return (
    <>
      <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-[1px]">
        <div className="flex h-full w-full max-w-3xl flex-col bg-white shadow-2xl">
          {/* Sticky Drawer Header */}
          <div className="border-b border-slate-200 px-6 py-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex min-w-0 items-start gap-3.5">
                <AdvisorAvatar name={report.name} avatarUrl={avatarUrl} size="lg" />
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-bold text-slate-900">{report.name}</h2>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                      {report.institution_normalized}
                    </span>
                    {s.research_fit_score != null && (
                      <span className="rounded-md border border-blue-200 bg-blue-50 px-2 py-0.5 font-mono text-xs font-semibold text-blue-700">
                        Fit {s.research_fit_score}/10
                      </span>
                    )}
                  </div>

                  {/* Career Stage & Lab Size Pills */}
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                    {s.career_stage_label && s.career_stage_label !== '未明确职级' && (
                      <span className="rounded-md border border-indigo-100 bg-indigo-50/70 px-2 py-0.5 font-medium text-indigo-700">
                        {s.career_stage_label}
                      </span>
                    )}
                    {s.lab_size_estimate && s.lab_size_estimate !== '未检索到公开记录' && (
                      <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-slate-600">
                        规模：{s.lab_size_estimate}
                      </span>
                    )}
                    <span className="font-mono text-[10px] text-slate-400">
                      置信度: {ac.match_confidence} · {s.synthesis_mode === 'llm' ? 'LLM 深度汇总' : '规则兜底'}
                    </span>
                  </div>

                  {/* Full Academic Identity Links Bar */}
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                    {homepageUrl && (
                      <a
                        href={homepageUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 transition hover:border-blue-300 hover:text-blue-700"
                      >
                        <Globe className="h-3 w-3 text-blue-600" />
                        个人主页
                      </a>
                    )}
                    {labUrl && (
                      <a
                        href={labUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 transition hover:border-indigo-300 hover:text-indigo-700"
                      >
                        <FlaskConical className="h-3 w-3 text-indigo-600" />
                        Lab 主页
                      </a>
                    )}
                    {(links.google_scholar_url || ac.profile_url) && (
                      <a
                        href={(links.google_scholar_url || ac.profile_url) as string}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 transition hover:border-blue-300 hover:text-blue-700"
                      >
                        <BookOpen className="h-3 w-3 text-emerald-600" />
                        {links.google_scholar_url ? 'Google Scholar' : '学者档案'}
                      </a>
                    )}
                    {links.github_url && (
                      <a
                        href={links.github_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 transition hover:border-slate-400 hover:text-slate-900"
                      >
                        <Code2 className="h-3 w-3" />
                        GitHub
                      </a>
                    )}
                    {links.twitter_url && (
                      <a
                        href={links.twitter_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 transition hover:border-slate-400 hover:text-slate-900"
                      >
                        X / Twitter
                      </a>
                    )}
                    {links.email && (
                      <button
                        type="button"
                        onClick={() => handleCopyEmail(links.email as string)}
                        title="点击复制邮箱"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-600 transition hover:border-blue-300 hover:text-blue-700"
                      >
                        <Mail className="h-3 w-3" />
                        {copiedEmail ? '已复制邮箱' : links.email}
                      </button>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  id="open-share-card-btn"
                  type="button"
                  onClick={() => setShowShareModal(true)}
                  title="生成高清 PNG 情报卡片"
                  className="inline-flex items-center gap-1 rounded-lg border border-blue-200 bg-blue-50/70 px-2.5 py-1.5 text-xs font-medium text-blue-700 transition hover:bg-blue-100"
                >
                  <ImageIcon className="h-3.5 w-3.5" />
                  卡片图
                </button>
                <button
                  type="button"
                  onClick={() => setShowRerunBox((v) => !v)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 hover:text-slate-900"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  重跑
                </button>
                <a
                  href={getMarkdownExportUrl(report.report_id)}
                  title="导出 Markdown 报告"
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                >
                  <FileDown className="h-3.5 w-3.5 text-blue-600" />
                  MD
                </a>
                <button
                  id="close-drawer-btn"
                  type="button"
                  onClick={onClose}
                  className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Disambiguation Override Box */}
            {showRerunBox && (
              <form
                onSubmit={handleSubmitRerun}
                className="mt-3 grid gap-2 rounded-lg border border-blue-100 bg-blue-50/50 p-3 sm:grid-cols-12"
              >
                <input
                  type="url"
                  value={overrideUrl}
                  onChange={(e) => setOverrideUrl(e.target.value)}
                  placeholder="修正主页 URL (可选)"
                  className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs sm:col-span-5"
                />
                <input
                  type="text"
                  value={overrideOpenAlexId}
                  onChange={(e) => setOverrideOpenAlexId(e.target.value)}
                  placeholder="指定 OpenAlex Author ID (如 A5023888391)"
                  className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs sm:col-span-5"
                />
                <button
                  type="submit"
                  disabled={isRunning}
                  className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50 sm:col-span-2"
                >
                  强制重抓
                </button>
              </form>
            )}

            {/* Tabs */}
            <div className="mt-4 flex gap-1 overflow-x-auto border-b border-transparent">
              {tabs.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveTab(t.id)}
                  className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    activeTab === t.id
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          {/* Scrollable Content */}
          <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5 text-sm leading-relaxed text-slate-700">
            {activeTab === 'overview' && (
              <>
                {/* Executive Summary */}
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                  <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                    核心总评与 Research Fit
                  </h3>
                  <p className="mt-2 text-sm text-slate-900">{s.executive_summary}</p>
                  {s.research_fit_rationale && (
                    <p className="mt-2 border-t border-slate-200/70 pt-2 text-xs text-slate-600">
                      <span className="font-semibold text-slate-800">匹配理由：</span>
                      {s.research_fit_rationale}
                    </p>
                  )}
                </div>

                {/* Green / Red Flags */}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
                      <CheckCircle2 className="h-4 w-4" />
                      Green Flags（绿灯信号）
                    </h3>
                    {s.green_flags.length === 0 ? (
                      <p className="mt-2 text-xs text-slate-500">暂无显著绿灯记录</p>
                    ) : (
                      <ul className="mt-2 space-y-2 text-xs text-slate-800">
                        {s.green_flags.map((f, idx) => (
                          <li key={idx} className="leading-relaxed">
                            • {f.text}
                            <SourceBadges ids={f.evidence_ids} urls={f.urls} evidenceMap={evidenceMap} />
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div className="rounded-xl border border-rose-200/80 bg-rose-50/40 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-rose-800">
                      <ShieldAlert className="h-4 w-4" />
                      Red Flags（风险提示）
                    </h3>
                    {s.red_flags.length === 0 ? (
                      <p className="mt-2 text-xs text-slate-500">暂未发现显著公开风险</p>
                    ) : (
                      <ul className="mt-2 space-y-2 text-xs text-slate-800">
                        {s.red_flags.map((f, idx) => (
                          <li key={idx} className="leading-relaxed">
                            • {f.text}
                            <SourceBadges ids={f.evidence_ids} urls={f.urls} evidenceMap={evidenceMap} />
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                {/* Research Drift Visual + Summary */}
                <div className="rounded-xl border border-slate-200 p-4">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                    <Sparkles className="h-3.5 w-3.5 text-blue-600" />
                    研究方向漂移（Research Drift）
                  </h3>

                  {(histTopics.length > 0 || recTopics.length > 0) && (
                    <div className="mt-2.5 flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] font-semibold text-slate-400 uppercase">历史</span>
                        {histTopics.map((t) => (
                          <span
                            key={`h-${t}`}
                            className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600"
                          >
                            {t}
                          </span>
                        ))}
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" />
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] font-semibold text-blue-500 uppercase">近期</span>
                        {recTopics.map((t) => (
                          <span
                            key={`r-${t}`}
                            className="rounded-md border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700"
                          >
                            {t}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  <p className="mt-2.5 text-xs leading-relaxed text-slate-800">
                    {s.research_drift_summary}
                    <SourceBadges
                      ids={s.research_drift_evidence_ids}
                      urls={s.research_drift_urls}
                      evidenceMap={evidenceMap}
                    />
                  </p>
                </div>

                {/* Star Students Preview in Overview */}
                <StarStudentGrid students={starStudents} evidenceMap={evidenceMap} />

                {/* Recruiting + Industry Moves */}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 p-4">
                    <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                      显式招生状态
                    </h3>
                    <p className="mt-2 text-xs leading-relaxed text-slate-800">
                      {s.recruiting_summary}
                      <SourceBadges
                        ids={s.recruiting_evidence_ids}
                        urls={s.recruiting_urls}
                        evidenceMap={evidenceMap}
                      />
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                      暗流动态与双聘排查
                      {s.has_dual_affiliation_signal && (
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                      )}
                    </h3>
                    <p className="mt-2 text-xs leading-relaxed text-slate-800">
                      {s.industry_and_moves_summary}
                      <SourceBadges
                        ids={s.industry_evidence_ids}
                        urls={s.industry_urls}
                        evidenceMap={evidenceMap}
                      />
                    </p>
                  </div>
                </div>

                {/* Layer Status Diagnostics */}
                <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 text-[11px] text-slate-600">
                  <div className="font-semibold text-slate-700">四层数据源采集诊断</div>
                  <ul className="mt-1.5 space-y-1">
                    <li>
                      <span className="font-mono font-medium">L1 学术 [{ac.status}]:</span> {ac.message}
                    </li>
                    <li>
                      <span className="font-mono font-medium">L2 NSF [{fu.status}]:</span> {fu.message}
                    </li>
                    <li>
                      <span className="font-mono font-medium">L3 主页 [{hp.status}]:</span> {hp.message}
                    </li>
                    <li>
                      <span className="font-mono font-medium">L4 动态 [{ws.status}]:</span> {ws.message}
                    </li>
                  </ul>
                </div>
              </>
            )}

            {activeTab === 'papers' && (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg border border-slate-200 p-3">
                    <div className="text-[11px] text-slate-500">总引用</div>
                    <div className="mt-1 font-mono text-base font-bold text-slate-900 tabular-nums">
                      {ac.cited_by_count != null ? ac.cited_by_count.toLocaleString() : 'N/A'}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <div className="text-[11px] text-slate-500">h-index</div>
                    <div className="mt-1 font-mono text-base font-bold text-slate-900 tabular-nums">
                      {ac.h_index ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <div className="text-[11px] text-slate-500">近 24 月发文</div>
                    <div className="mt-1 font-mono text-base font-bold text-slate-900 tabular-nums">
                      {ac.recent_papers_24m.length}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <div className="text-[11px] text-slate-500">不同一作人数</div>
                    <div className="mt-1 font-mono text-base font-bold text-slate-900 tabular-nums">
                      {ac.authorship.unique_first_authors}
                    </div>
                  </div>
                </div>

                {/* First-author distribution bars */}
                <div className="rounded-xl border border-slate-200 p-4">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <Users className="h-4 w-4 text-blue-600" />
                    近 24 个月学生一作分布结构
                  </h3>
                  <p className="mt-1 text-xs text-slate-600">{ac.authorship.note}</p>
                  {ac.authorship.top_first_authors.length > 0 && (
                    <div className="mt-3 space-y-2">
                      {ac.authorship.top_first_authors.map((fa) => (
                        <div key={fa.author_name} className="space-y-1">
                          <div className="flex justify-between text-xs">
                            <span className="font-medium text-slate-800">{fa.author_name}</span>
                            <span className="font-mono text-slate-500 tabular-nums">
                              {fa.paper_count} 篇 ({fa.share_pct}%)
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                            <div
                              className="h-full rounded-full bg-blue-600"
                              style={{ width: `${Math.min(100, Math.max(6, fa.share_pct))}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Recent Papers List */}
                <div>
                  <h3 className="mb-2.5 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                    近 24 个月新论文（{ac.recent_papers_24m.length}）
                  </h3>
                  <div className="space-y-2">
                    {ac.recent_papers_24m.slice(0, 20).map((p, idx) => (
                      <div
                        key={`${p.url}-${idx}`}
                        className="rounded-lg border border-slate-200/80 p-3 transition hover:border-slate-300"
                      >
                        <a
                          href={p.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-start gap-1 text-xs font-semibold text-slate-900 hover:text-blue-700"
                        >
                          <span>{p.title}</span>
                          <ExternalLink className="mt-0.5 h-3 w-3 shrink-0 text-slate-400" />
                        </a>
                        <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-500">
                          <span>{p.publication_date || p.year || 'N/A'}</span>
                          <span>·</span>
                          <span>{p.venue || p.source}</span>
                          {p.first_author && (
                            <>
                              <span>·</span>
                              <span>一作: {p.first_author}</span>
                            </>
                          )}
                          {p.cited_by_count > 0 && (
                            <>
                              <span>·</span>
                              <span>引用 {p.cited_by_count}</span>
                            </>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}

            {activeTab === 'funding_lab' && (
              <>
                <StarStudentGrid students={starStudents} evidenceMap={evidenceMap} />

                {/* NSF Funding */}
                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                      <DollarSign className="h-4 w-4 text-emerald-600" />
                      NSF Active Grants & Funding Runway
                    </h3>
                    <span className="font-mono text-xs font-semibold text-emerald-700 tabular-nums">
                      {fu.status === 'skipped'
                        ? '非美高校 (N/A)'
                        : `Active: $${fu.total_active_amount_usd.toLocaleString()}`}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">{fu.scope_note}</p>
                  <p className="mt-2 text-xs text-slate-800">
                    {s.funding_assessment}
                    <SourceBadges ids={s.funding_evidence_ids} urls={s.funding_urls} evidenceMap={evidenceMap} />
                  </p>

                  {fu.active_grants.length > 0 && (
                    <div className="mt-3 space-y-2">
                      {fu.active_grants.map((g) => (
                        <div key={g.award_id} className="rounded-lg border border-emerald-100 bg-emerald-50/40 p-3">
                          <div className="flex items-start justify-between gap-2">
                            <a
                              href={g.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs font-semibold text-slate-900 hover:text-blue-700 hover:underline"
                            >
                              [{g.role}] {g.title}
                            </a>
                            <span className="shrink-0 font-mono text-xs font-bold text-emerald-700 tabular-nums">
                              ${g.estimated_total_amt.toLocaleString()}
                            </span>
                          </div>
                          <div className="mt-1 font-mono text-[11px] text-slate-500">
                            NSF #{g.award_id} · {g.start_date} ~ {g.exp_date} · {g.awardee_name}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Lab Ecosystem */}
                <div className="space-y-3 rounded-xl border border-slate-200 p-4">
                  <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                    实验室生态与毕业生去向
                  </h3>
                  <div className="text-xs">
                    <span className="font-semibold text-slate-900">生态总览：</span>
                    {s.lab_ecosystem_summary}
                    <SourceBadges ids={s.lab_evidence_ids} urls={s.lab_urls} evidenceMap={evidenceMap} />
                  </div>
                  <div className="text-xs">
                    <span className="font-semibold text-slate-900">在读学生画像：</span>
                    {s.student_background_profile}
                  </div>
                  <div className="text-xs">
                    <span className="font-semibold text-slate-900">毕业生去向：</span>
                    {s.alumni_placement_summary}
                  </div>

                  {hp.pages.length > 0 && (
                    <div className="border-t border-slate-100 pt-2.5">
                      <div className="mb-1.5 text-[11px] font-medium text-slate-500">已抓取页面</div>
                      <div className="flex flex-wrap gap-1.5">
                        {hp.pages.map((pg) => (
                          <a
                            key={pg.url}
                            href={pg.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] text-slate-700 hover:border-blue-300 hover:text-blue-700"
                          >
                            <Globe className="h-3 w-3" />
                            {pg.page_type} ({pg.extractor})
                          </a>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* Web Signals List */}
                <div className="rounded-xl border border-slate-200 p-4">
                  <h3 className="mb-2.5 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                    公开动态与社区讨论线索（{ws.signals.length}）
                  </h3>
                  {ws.signals.length === 0 ? (
                    <p className="text-xs text-slate-500">未检索到公开记录</p>
                  ) : (
                    <div className="space-y-2.5">
                      {ws.signals.map((sig, idx) => (
                        <div key={`${sig.url}-${idx}`} className="rounded-lg border border-slate-100 bg-slate-50/70 p-3">
                          <div className="flex items-center gap-2">
                            <span className="rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                              {sig.category}
                            </span>
                            <a
                              href={sig.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="truncate text-xs font-semibold text-blue-700 hover:underline"
                            >
                              {sig.title}
                            </a>
                          </div>
                          <p className="mt-1 text-xs text-slate-600">{sig.snippet}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}

            {activeTab === 'hooks' && (
              <div className="space-y-4">
                <div className="rounded-lg border border-blue-100 bg-blue-50/50 px-4 py-3 text-xs text-blue-900">
                  以下套磁切入点均严格锚定该导师近 12–24 个月内真实论文，可直接复制到套磁信正文并结合你的具体实验/论文微调。
                </div>

                {s.cold_email_hooks.length === 0 ? (
                  <p className="text-xs text-slate-500">未检索到足够的近期论文以生成套磁切入点。</p>
                ) : (
                  s.cold_email_hooks.map((hook, idx) => (
                    <div key={idx} className="rounded-xl border border-slate-200 p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-blue-700 uppercase">
                            <Mail className="h-3.5 w-3.5" />
                            Cold Email Hook #{idx + 1}
                          </div>
                          {hook.paper_url ? (
                            <a
                              href={hook.paper_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-slate-900 hover:text-blue-700 hover:underline"
                            >
                              {hook.paper_title}
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </a>
                          ) : (
                            <div className="mt-1 text-xs font-semibold text-slate-900">{hook.paper_title}</div>
                          )}
                        </div>

                        <button
                          type="button"
                          onClick={() => handleCopyHook(hook.hook_text, idx)}
                          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                        >
                          {copiedIdx === idx ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-emerald-600" />
                              已复制
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" />
                              复制英文
                            </>
                          )}
                        </button>
                      </div>

                      <blockquote className="mt-3 rounded-lg border-l-2 border-blue-500 bg-slate-50 px-3.5 py-2.5 text-xs leading-relaxed text-slate-800">
                        {hook.hook_text}
                      </blockquote>

                      <p className="mt-2.5 text-xs text-slate-500">
                        <span className="font-medium text-slate-700">切入逻辑：</span>
                        {hook.rationale}
                      </p>
                    </div>
                  ))
                )}
              </div>
            )}

            {activeTab === 'evidence' && (
              <div className="space-y-2.5">
                <p className="text-xs text-slate-500">
                  所有报告判断均严格引用以下编号证据池，后端已逐条校验 URL 真实性。
                </p>
                {report.evidence_pool.map((ev) => (
                  <div key={ev.evidence_id} className="rounded-lg border border-slate-200/80 p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-blue-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-blue-700">
                        {ev.evidence_id}
                      </span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                        {ev.layer}
                      </span>
                      <a
                        href={ev.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-semibold text-slate-900 hover:text-blue-700 hover:underline"
                      >
                        <Link2 className="h-3 w-3 text-slate-400" />
                        {ev.title}
                      </a>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-600">{ev.snippet}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {showShareModal && (
        <ShareCardModal report={report} onClose={() => setShowShareModal(false)} />
      )}
    </>
  )
}
