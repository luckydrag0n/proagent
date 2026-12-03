import React, { useRef, useState } from 'react'
import { toPng } from 'html-to-image'
import {
  ArrowRight,
  CheckCircle2,
  Download,
  GraduationCap,
  Loader2,
  ShieldAlert,
  Sparkles,
  Users,
  X,
} from 'lucide-react'
import type { AdvisorReport } from '../types/advisor'
import { AdvisorAvatar } from './AdvisorAvatar'

interface ShareCardModalProps {
  report: AdvisorReport | null
  onClose: () => void
}

export const ShareCardModal: React.FC<ShareCardModalProps> = ({ report, onClose }) => {
  const cardRef = useRef<HTMLDivElement | null>(null)
  const [exporting, setExporting] = useState(false)
  const [errMsg, setErrMsg] = useState<string | null>(null)

  if (!report) return null

  const { synthesis: s, raw_intel: raw } = report
  const ac = raw.academic
  const fu = raw.funding
  const avatarUrl = report.avatar_url || raw.homepage.avatar_url
  const histTopics = s.historical_topics || []
  const recTopics = s.recent_topics || []
  const starStudents = s.star_students || []

  const handleDownloadPng = async () => {
    if (!cardRef.current) return
    setErrMsg(null)
    setExporting(true)
    try {
      const dataUrl = await toPng(cardRef.current, {
        pixelRatio: 2,
        cacheBust: true,
        backgroundColor: '#FFFFFF',
      })
      const a = document.createElement('a')
      const safeName = `${report.name}_${report.institution_input}`
        .replace(/[^a-zA-Z0-9_-]+/g, '_')
        .replace(/^_|_$/g, '')
      a.download = `${safeName}_advisor_intel_card.png`
      a.href = dataUrl
      a.click()
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : '生成 PNG 失败，请重试')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-[1px]">
      <div className="flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl bg-slate-100 shadow-2xl">
        {/* Modal Top Bar */}
        <div className="flex items-center justify-between border-b border-slate-200 bg-white px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">导师情报卡片（PNG 分享图）</h3>
            <p className="text-[11px] text-slate-500">高清 2x 导出，适合小红书 / 朋友圈 / 个人申请笔记留存</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              id="download-share-png-btn"
              type="button"
              disabled={exporting}
              onClick={handleDownloadPng}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-blue-700 disabled:opacity-50"
            >
              {exporting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
              {exporting ? '生成中...' : '下载高清 PNG'}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {errMsg && (
          <div className="bg-rose-50 px-5 py-2 text-xs text-rose-700">{errMsg}</div>
        )}

        {/* Scrollable Card Preview */}
        <div className="flex-1 overflow-y-auto p-5">
          <div
            ref={cardRef}
            className="mx-auto w-full max-w-[480px] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
          >
            {/* Card Header */}
            <div className="border-b border-slate-100 bg-slate-900 px-6 py-5 text-white">
              <div className="flex items-center justify-between text-[10px] font-medium tracking-wider text-slate-400 uppercase">
                <span className="inline-flex items-center gap-1.5">
                  <GraduationCap className="h-3.5 w-3.5 text-blue-400" />
                  Advisor Intel Report
                </span>
                <span className="font-mono">{report.generated_at.slice(0, 10)}</span>
              </div>

              <div className="mt-4 flex items-center justify-between gap-4">
                <div className="flex min-w-0 items-center gap-3.5">
                  <AdvisorAvatar name={report.name} avatarUrl={avatarUrl} size="lg" />
                  <div className="min-w-0">
                    <h4 className="truncate text-lg font-bold tracking-tight text-white">
                      {report.name}
                    </h4>
                    <p className="truncate text-xs text-slate-300">{report.institution_normalized}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {s.career_stage_label && s.career_stage_label !== '未明确职级' && (
                        <span className="rounded bg-white/10 px-2 py-0.5 text-[10px] text-slate-200">
                          {s.career_stage_label}
                        </span>
                      )}
                      {s.lab_size_estimate && s.lab_size_estimate !== '未检索到公开记录' && (
                        <span className="rounded bg-white/10 px-2 py-0.5 text-[10px] text-slate-200">
                          {s.lab_size_estimate}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {s.research_fit_score != null && (
                  <div className="shrink-0 rounded-xl border border-blue-400/30 bg-blue-500/20 px-3 py-2 text-center">
                    <div className="font-mono text-xl font-bold leading-none text-white tabular-nums">
                      {s.research_fit_score}
                      <span className="text-xs font-normal text-blue-200">/10</span>
                    </div>
                    <div className="mt-1 text-[10px] font-medium text-blue-200">Fit Score</div>
                  </div>
                )}
              </div>
            </div>

            {/* Key Metrics Strip */}
            <div className="grid grid-cols-4 divide-x divide-slate-100 border-b border-slate-100 bg-slate-50/80 text-center">
              <div className="px-2 py-3">
                <div className="font-mono text-sm font-bold text-slate-900 tabular-nums">
                  {ac.recent_papers_24m.length}
                </div>
                <div className="mt-0.5 text-[10px] text-slate-500">近24月论文</div>
              </div>
              <div className="px-2 py-3">
                <div className="font-mono text-sm font-bold text-slate-900 tabular-nums">
                  {ac.h_index ?? '—'}
                </div>
                <div className="mt-0.5 text-[10px] text-slate-500">h-index</div>
              </div>
              <div className="px-2 py-3">
                <div className="font-mono text-sm font-bold text-slate-900 tabular-nums">
                  {ac.authorship.unique_first_authors || '—'}
                </div>
                <div className="mt-0.5 text-[10px] text-slate-500">活跃一作数</div>
              </div>
              <div className="px-2 py-3">
                <div className="font-mono text-sm font-bold text-emerald-700 tabular-nums">
                  {fu.status === 'skipped'
                    ? '非美'
                    : fu.total_active_amount_usd > 0
                      ? `$${Math.round(fu.total_active_amount_usd / 1000)}K`
                      : '$0'}
                </div>
                <div className="mt-0.5 text-[10px] text-slate-500">Active NSF</div>
              </div>
            </div>

            {/* Card Body */}
            <div className="space-y-4 px-6 py-5 text-xs text-slate-700">
              {/* Executive Summary */}
              <div>
                <p className="leading-relaxed text-slate-800">{s.executive_summary}</p>
              </div>

              {/* Research Drift Visual */}
              {(histTopics.length > 0 || recTopics.length > 0) && (
                <div className="rounded-xl border border-slate-100 bg-slate-50/80 p-3.5">
                  <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
                    <Sparkles className="h-3 w-3 text-blue-600" />
                    研究方向演变（Research Drift）
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {histTopics.slice(0, 3).map((t) => (
                      <span key={t} className="rounded-md bg-slate-200/80 px-2 py-0.5 text-[11px] text-slate-700">
                        {t}
                      </span>
                    ))}
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                    {recTopics.slice(0, 4).map((t) => (
                      <span key={t} className="rounded-md bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700">
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Green & Red Flags */}
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-emerald-100 bg-emerald-50/50 p-3">
                  <div className="flex items-center gap-1 text-[11px] font-semibold text-emerald-800">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Green Flags
                  </div>
                  <ul className="mt-1.5 space-y-1 text-[11px] leading-snug text-slate-700">
                    {s.green_flags.slice(0, 3).map((f, i) => (
                      <li key={i}>• {f.text}</li>
                    ))}
                    {s.green_flags.length === 0 && <li className="text-slate-400">暂无</li>}
                  </ul>
                </div>

                <div className="rounded-xl border border-rose-100 bg-rose-50/50 p-3">
                  <div className="flex items-center gap-1 text-[11px] font-semibold text-rose-800">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Red Flags
                  </div>
                  <ul className="mt-1.5 space-y-1 text-[11px] leading-snug text-slate-700">
                    {s.red_flags.slice(0, 3).map((f, i) => (
                      <li key={i}>• {f.text}</li>
                    ))}
                    {s.red_flags.length === 0 && <li className="text-slate-400">暂无显著风险</li>}
                  </ul>
                </div>
              </div>

              {/* Star Students */}
              {starStudents.length > 0 && (
                <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-3.5">
                  <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
                    <Users className="h-3 w-3 text-slate-700" />
                    组内核心 / 明星学生
                  </div>
                  <div className="space-y-1.5">
                    {starStudents.slice(0, 3).map((st, idx) => (
                      <div key={idx} className="flex items-baseline justify-between gap-2 text-[11px]">
                        <span className="font-semibold text-slate-900">
                          {st.name}
                          <span className="ml-1 font-normal text-slate-500">({st.role})</span>
                        </span>
                        <span className="truncate text-slate-600">{st.highlight}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Card Footer */}
            <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50 px-6 py-2.5 text-[10px] text-slate-400">
              <span>Advisor Intel Agent · {report.evidence_pool.length} 条验证证据链</span>
              <span className="font-mono">advisor-intel-agent</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
