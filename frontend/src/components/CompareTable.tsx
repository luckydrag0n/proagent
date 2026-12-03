import React, { useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowUpDown,
  Database,
  Download,
  ExternalLink,
  FileText,
  FlaskConical,
  Search,
  Trash2,
} from 'lucide-react'
import { downloadCsvExport, getMarkdownExportUrl } from '../api/client'
import type { AdvisorReport, RecruitingStatus } from '../types/advisor'
import { AdvisorAvatar } from './AdvisorAvatar'

interface CompareTableProps {
  reports: AdvisorReport[]
  onSelectReport: (report: AdvisorReport) => void
  onDeleteReport: (reportId: string) => void
  onRunDemo?: () => void
  isRunning?: boolean
}

type SortKey = 'fit' | 'recent_papers' | 'funding' | 'citations' | 'generated_at'

const RECRUITING_META: Record<RecruitingStatus, { label: string; cls: string }> = {
  actively_recruiting: {
    label: '明确招生',
    cls: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  not_taking: {
    label: '暂不招生',
    cls: 'border-rose-200 bg-rose-50 text-rose-700',
  },
  limited_or_conditional: {
    label: '有限/有条件',
    cls: 'border-amber-200 bg-amber-50 text-amber-700',
  },
  unknown: {
    label: '未公开说明',
    cls: 'border-slate-200 bg-slate-50 text-slate-500',
  },
}

const AUTHORSHIP_META: Record<string, { label: string; cls: string }> = {
  diverse: { label: '百花齐放', cls: 'text-emerald-700 bg-emerald-50 border-emerald-200' },
  balanced: { label: '相对均衡', cls: 'text-blue-700 bg-blue-50 border-blue-200' },
  concentrated: { label: '高度集中', cls: 'text-amber-700 bg-amber-50 border-amber-200' },
  alphabetical_or_na: { label: '字母序(跳过)', cls: 'text-slate-600 bg-slate-100 border-slate-200' },
  insufficient_data: { label: '样本不足', cls: 'text-slate-500 bg-slate-50 border-slate-200' },
}

function formatUsd(amount: number): string {
  if (!amount) return '$0'
  if (amount >= 1_000_000) return `$${(amount / 1_000_000).toFixed(2)}M`
  if (amount >= 1_000) return `$${Math.round(amount / 1_000)}K`
  return `$${amount}`
}

function FitBadge({ score }: { score?: number | null }) {
  if (score == null) {
    return <span className="font-mono text-xs text-slate-400">—</span>
  }
  const cls =
    score >= 8
      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
      : score >= 6
        ? 'bg-blue-50 text-blue-700 border-blue-200'
        : 'bg-amber-50 text-amber-700 border-amber-200'
  return (
    <span className={`inline-flex items-center justify-center rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold tabular-nums ${cls}`}>
      {score} / 10
    </span>
  )
}

export const CompareTable: React.FC<CompareTableProps> = ({
  reports,
  onSelectReport,
  onDeleteReport,
  onRunDemo,
  isRunning,
}) => {
  const [searchQuery, setSearchQuery] = useState('')
  const [recruitingFilter, setRecruitingFilter] = useState<string>('all')
  const [sortKey, setSortKey] = useState<SortKey>('fit')
  const [sortAsc, setSortAsc] = useState(false)
  const [exportingCsv, setExportingCsv] = useState(false)

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc(!sortAsc)
    } else {
      setSortKey(key)
      setSortAsc(false)
    }
  }

  const filteredAndSorted = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    const filtered = reports.filter((r) => {
      if (recruitingFilter !== 'all' && r.synthesis.recruiting_status !== recruitingFilter) {
        return false
      }
      if (!q) return true
      return (
        r.name.toLowerCase().includes(q) ||
        r.institution_normalized.toLowerCase().includes(q) ||
        r.institution_input.toLowerCase().includes(q) ||
        r.synthesis.executive_summary.toLowerCase().includes(q)
      )
    })

    return [...filtered].sort((a, b) => {
      let va = 0
      let vb = 0
      if (sortKey === 'fit') {
        va = a.synthesis.research_fit_score ?? -1
        vb = b.synthesis.research_fit_score ?? -1
      } else if (sortKey === 'recent_papers') {
        va = a.raw_intel.academic.recent_papers_24m.length
        vb = b.raw_intel.academic.recent_papers_24m.length
      } else if (sortKey === 'funding') {
        va = a.raw_intel.funding.total_active_amount_usd
        vb = b.raw_intel.funding.total_active_amount_usd
      } else if (sortKey === 'citations') {
        va = a.raw_intel.academic.cited_by_count ?? -1
        vb = b.raw_intel.academic.cited_by_count ?? -1
      } else {
        va = new Date(a.generated_at).getTime()
        vb = new Date(b.generated_at).getTime()
      }
      return sortAsc ? va - vb : vb - va
    })
  }, [reports, searchQuery, recruitingFilter, sortKey, sortAsc])

  const handleCsvExport = async () => {
    try {
      setExportingCsv(true)
      await downloadCsvExport(filteredAndSorted.map((r) => r.report_id))
    } finally {
      setExportingCsv(false)
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            横向对比 Matrix
            <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-600">
              {filteredAndSorted.length}
            </span>
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            点击任意导师行展开完整证据链报告、近两年论文一作分布与套磁切入点
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              id="matrix-search-input"
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="搜索姓名、学校或方向..."
              className="w-48 rounded-lg border border-slate-200 bg-slate-50/70 py-1.5 pr-3 pl-8 text-xs text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none"
            />
          </div>

          <select
            id="recruiting-filter-select"
            value={recruitingFilter}
            onChange={(e) => setRecruitingFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            <option value="all">全部招生状态</option>
            <option value="actively_recruiting">仅看明确招生</option>
            <option value="limited_or_conditional">仅看有限/有条件</option>
            <option value="not_taking">仅看暂不招生</option>
            <option value="unknown">仅看未公开说明</option>
          </select>

          <button
            id="export-csv-btn"
            type="button"
            disabled={filteredAndSorted.length === 0 || exportingCsv}
            onClick={handleCsvExport}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5 text-blue-600" />
            {exportingCsv ? '导出中...' : '导出 CSV'}
          </button>
        </div>
      </div>

      {/* Table */}
      {filteredAndSorted.length === 0 ? (
        <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
          <Database className="h-8 w-8 text-slate-300" />
          <p className="mt-3 text-sm font-medium text-slate-700">暂无导师调研记录</p>
          <p className="mt-1 max-w-md text-xs text-slate-500">
            在上方输入导师姓名与学校，或直接点击下方按钮立即试跑两位真实教授的并发深度对比。
          </p>
          {onRunDemo && reports.length === 0 && (
            <button
              id="empty-state-demo-btn"
              type="button"
              disabled={isRunning}
              onClick={onRunDemo}
              className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              立即试跑示例（Aviral Kumar, CMU + Sergey Levine, UC Berkeley）
            </button>
          )}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
                <th className="px-5 py-3">导师 & 机构</th>
                <th className="px-3 py-3">
                  <button
                    type="button"
                    onClick={() => handleSort('fit')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Research Fit
                    <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3">招生状态</th>
                <th className="px-3 py-3">
                  <button
                    type="button"
                    onClick={() => handleSort('recent_papers')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    近 24 月论文 / h-index
                    <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3">学生一作结构</th>
                <th className="px-3 py-3">
                  <button
                    type="button"
                    onClick={() => handleSort('funding')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Active NSF 经费
                    <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-3">信号预警</th>
                <th className="px-4 py-3 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredAndSorted.map((r) => {
                const ac = r.raw_intel.academic
                const fu = r.raw_intel.funding
                const s = r.synthesis
                const recMeta = RECRUITING_META[s.recruiting_status] || RECRUITING_META.unknown
                const authMeta = AUTHORSHIP_META[ac.authorship.concentration_label] || AUTHORSHIP_META.insufficient_data

                return (
                  <tr
                    key={r.report_id}
                    onClick={() => onSelectReport(r)}
                    className="group cursor-pointer transition hover:bg-blue-50/40"
                  >
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <AdvisorAvatar
                          name={r.name}
                          avatarUrl={r.avatar_url || r.raw_intel.homepage.avatar_url}
                          size="sm"
                        />
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="text-sm font-semibold text-slate-900 group-hover:text-blue-700">
                              {r.name}
                            </span>
                            {r.homepage_url && (
                              <a
                                href={r.homepage_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={(e) => e.stopPropagation()}
                                title="个人主页"
                                className="text-slate-400 hover:text-blue-600"
                              >
                                <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                            {(r.links?.lab_url || r.raw_intel.homepage.links?.lab_url) && (
                              <a
                                href={(r.links?.lab_url || r.raw_intel.homepage.links?.lab_url) as string}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={(e) => e.stopPropagation()}
                                title="实验室主页"
                                className="text-slate-400 hover:text-indigo-600"
                              >
                                <FlaskConical className="h-3 w-3" />
                              </a>
                            )}
                          </div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                            <span>{r.institution_normalized}</span>
                            {s.career_stage_label && s.career_stage_label !== '未明确职级' && (
                              <span className="rounded bg-slate-100 px-1.5 py-0.2 text-[10px] text-slate-600">
                                {s.career_stage_label.split('·')[0].trim()}
                              </span>
                            )}
                            {r.from_cache && (
                              <span className="rounded bg-slate-100 px-1.5 py-0.2 text-[10px] text-slate-500">
                                缓存
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </td>

                    <td className="px-3 py-3.5">
                      <FitBadge score={s.research_fit_score} />
                    </td>

                    <td className="px-3 py-3.5">
                      <span className={`inline-flex rounded-md border px-2 py-0.5 text-[11px] font-medium ${recMeta.cls}`}>
                        {recMeta.label}
                      </span>
                    </td>

                    <td className="px-3 py-3.5 font-mono tabular-nums">
                      <div className="font-semibold text-slate-900">
                        {ac.recent_papers_24m.length} 篇
                      </div>
                      <div className="text-[11px] text-slate-500">
                        h={ac.h_index ?? 'N/A'} · 引={ac.cited_by_count != null ? ac.cited_by_count.toLocaleString() : 'N/A'}
                      </div>
                    </td>

                    <td className="px-3 py-3.5">
                      <span className={`inline-flex rounded-md border px-2 py-0.5 text-[11px] font-medium ${authMeta.cls}`}>
                        {authMeta.label}
                      </span>
                      {ac.authorship.unique_first_authors > 0 && (
                        <div className="mt-0.5 font-mono text-[11px] text-slate-500 tabular-nums">
                          {ac.authorship.unique_first_authors} 位一作 · Top2占 {ac.authorship.top_two_concentration_pct}%
                        </div>
                      )}
                    </td>

                    <td className="px-3 py-3.5 font-mono tabular-nums">
                      {fu.status === 'skipped' ? (
                        <>
                          <div className="font-medium text-slate-400">N/A</div>
                          <div className="text-[11px] text-slate-400">非美高校</div>
                        </>
                      ) : (
                        <>
                          <div className={`font-semibold ${fu.active_grants_count > 0 ? 'text-emerald-700' : 'text-slate-500'}`}>
                            {formatUsd(fu.total_active_amount_usd)}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {fu.active_grants_count > 0
                              ? `${fu.active_grants_count} 项 · 至 ${fu.latest_expiration_date ?? 'N/A'}`
                              : '无 NSF 公开记录'}
                          </div>
                        </>
                      )}
                    </td>

                    <td className="px-3 py-3.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-[11px] text-emerald-700">
                          +{s.green_flags.length} 绿灯
                        </span>
                        {s.red_flags.length > 0 && (
                          <span className="rounded bg-rose-50 px-1.5 py-0.5 font-mono text-[11px] text-rose-700">
                            {s.red_flags.length} 风险
                          </span>
                        )}
                        {s.has_dual_affiliation_signal && (
                          <span
                            title="检索到疑似工业界兼职或创业关联"
                            className="inline-flex items-center gap-0.5 rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-700"
                          >
                            <AlertCircle className="h-3 w-3" />
                            双聘线索
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="px-4 py-3.5 text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1">
                        <a
                          href={getMarkdownExportUrl(r.report_id)}
                          title="导出 Markdown 报告"
                          className="rounded-md p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                        >
                          <FileText className="h-3.5 w-3.5" />
                        </a>
                        <button
                          type="button"
                          title="删除记录"
                          onClick={() => onDeleteReport(r.report_id)}
                          className="rounded-md p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
