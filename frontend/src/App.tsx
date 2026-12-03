import { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  GraduationCap,
  KeyRound,
  Layers,
} from 'lucide-react'
import {
  deleteReport,
  fetchHealth,
  fetchReports,
  streamAnalyzeBatch,
} from './api/client'
import { AdvisorDrawer } from './components/AdvisorDrawer'
import { CompareTable } from './components/CompareTable'
import { InputPanel } from './components/InputPanel'
import {
  ProgressFeed,
  type AdvisorProgressState,
} from './components/ProgressFeed'
import type {
  AdvisorInput,
  AdvisorReport,
  HealthStatus,
  ProgressEvent,
} from './types/advisor'

const BG_STORAGE_KEY = 'advisor_intel_user_background'

export function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [reports, setReports] = useState<AdvisorReport[]>([])
  const [selectedReport, setSelectedReport] = useState<AdvisorReport | null>(null)
  const [userBackground, setUserBackground] = useState<string>(() => {
    try {
      return localStorage.getItem(BG_STORAGE_KEY) || ''
    } catch {
      return ''
    }
  })
  const [isRunning, setIsRunning] = useState(false)
  const [progressMap, setProgressMap] = useState<Record<string, AdvisorProgressState>>({})
  const [globalError, setGlobalError] = useState<string | null>(null)

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => setHealth(null))
    fetchReports()
      .then(setReports)
      .catch((err) => setGlobalError(`加载历史报告失败：${err.message}`))
  }, [])

  const handleBackgroundChange = (val: string) => {
    setUserBackground(val)
    try {
      localStorage.setItem(BG_STORAGE_KEY, val)
    } catch {
      // Ignore storage quota error
    }
  }

  const upsertReport = (report: AdvisorReport) => {
    setReports((prev) => {
      const idx = prev.findIndex((r) => r.report_id === report.report_id)
      if (idx === -1) return [report, ...prev]
      const next = [...prev]
      next[idx] = report
      return next
    })
    setSelectedReport((curr) => (curr && curr.report_id === report.report_id ? report : curr))
  }

  const handleProgressEvent = (ev: ProgressEvent) => {
    if (ev.event_type === 'batch_complete') {
      return
    }
    const key = ev.advisor_key || ev.advisor_name || 'unknown'

    setProgressMap((prev) => {
      const existing = prev[key] || {
        advisorKey: key,
        advisorName: ev.advisor_name || '未知导师',
        institution: ev.institution || '',
        overall: 'running' as const,
        lastMessage: ev.message,
        layers: {},
      }

      const nextLayers = { ...existing.layers }
      if (ev.event_type === 'layer_update' && ev.layer && ev.status) {
        nextLayers[ev.layer] = ev.status
      } else if (ev.event_type === 'synthesis_start') {
        nextLayers.synthesis = 'running'
      } else if (ev.event_type === 'advisor_complete') {
        nextLayers.synthesis = 'ok'
      }

      return {
        ...prev,
        [key]: {
          ...existing,
          advisorName: ev.advisor_name || existing.advisorName,
          institution: ev.institution || existing.institution,
          overall:
            ev.event_type === 'advisor_complete'
              ? 'done'
              : ev.event_type === 'advisor_error'
                ? 'error'
                : 'running',
          lastMessage: ev.message || existing.lastMessage,
          layers: nextLayers,
        },
      }
    })

    if (ev.event_type === 'advisor_complete' && ev.report) {
      upsertReport(ev.report)
    }
  }

  const handleStartBatch = async (advisors: AdvisorInput[], forceRefresh: boolean) => {
    setGlobalError(null)
    setIsRunning(true)
    setProgressMap({})

    try {
      await streamAnalyzeBatch(
        {
          advisors,
          user_background: userBackground,
          force_refresh: forceRefresh,
        },
        handleProgressEvent,
      )
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : '分析请求异常，请确认后端服务已启动。')
    } finally {
      setIsRunning(false)
    }
  }

  const handleRerunSingle = (advisor: AdvisorInput) => {
    void handleStartBatch([advisor], true)
  }

  const handleRunDemo = () => {
    const sampleBg =
      userBackground.trim() ||
      '做过 RLHF data mixing、离线强化学习与长程信用分配，关注 World Model、推理时扩展与具身决策底层架构。'
    if (!userBackground.trim()) {
      handleBackgroundChange(sampleBg)
    }
    void handleStartBatch(
      [
        {
          name: 'Aviral Kumar',
          institution: 'CMU',
          homepage_url: 'https://aviralkumar2907.github.io/',
        },
        {
          name: 'Sergey Levine',
          institution: 'UC Berkeley',
          homepage_url: 'https://people.eecs.berkeley.edu/~svlevine/',
        },
      ],
      false,
    )
  }

  const handleDeleteReport = async (reportId: string) => {
    try {
      await deleteReport(reportId)
      setReports((prev) => prev.filter((r) => r.report_id !== reportId))
      setSelectedReport((curr) => (curr && curr.report_id === reportId ? null : curr))
    } catch (err) {
      setGlobalError(err instanceof Error ? err.message : '删除失败')
    }
  }

  const progressItems = Object.values(progressMap)

  return (
    <div className="min-h-screen bg-[#F8F9FB] text-slate-900">
      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <GraduationCap className="h-4.5 w-4.5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-slate-900">
                Advisor Intel Agent
              </h1>
              <p className="text-[11px] text-slate-500">
                PhD 导师四层并发情报搜集与横向对比工作台
              </p>
            </div>
          </div>

          {/* Backend Provider Status Indicators */}
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {health ? (
              <>
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 font-mono ${
                    health.llm_configured
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-amber-200 bg-amber-50 text-amber-700'
                  }`}
                >
                  {health.llm_configured ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : (
                    <KeyRound className="h-3 w-3" />
                  )}
                  {health.llm_configured ? `AI 就绪 (${health.llm_model})` : '规则兜底模式'}
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 font-mono ${
                    health.providers.openalex_api_key
                      ? 'border-slate-200 bg-white text-slate-700'
                      : 'border-slate-200 bg-slate-50 text-slate-400'
                  }`}
                >
                  <Layers className="h-3 w-3" />
                  OpenAlex {health.providers.openalex_api_key ? 'Pro' : 'Free'}
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 font-mono ${
                    health.providers.tavily_api_key
                      ? 'border-slate-200 bg-white text-slate-700'
                      : 'border-slate-200 bg-slate-50 text-slate-400'
                  }`}
                >
                  Search: {health.providers.tavily_api_key ? 'Tavily' : 'ddgs'}
                </span>
              </>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-2 py-1 text-rose-700">
                <AlertCircle className="h-3 w-3" />
                服务连接中...
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl space-y-5 px-4 py-6 sm:px-6">
        {health && !health.llm_configured && (
          <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
            <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <span className="font-semibold">当前处于基础规则模式：</span>
              四层真实学术/NSF/主页/动态数据源正常运行，管理员在后台环境变量填入{' '}
              <code className="rounded bg-amber-100/80 px-1 py-0.5 font-mono">LLM_API_KEY</code>{' '}
              即可解锁深度 AI 研究转向对比、学生画像抽取与定制英文套磁切入点。
            </div>
          </div>
        )}

        {globalError && (
          <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {globalError}
          </div>
        )}

        <InputPanel
          userBackground={userBackground}
          onUserBackgroundChange={handleBackgroundChange}
          isRunning={isRunning}
          onStartBatch={handleStartBatch}
        />

        <ProgressFeed items={progressItems} isRunning={isRunning} />

        <CompareTable
          reports={reports}
          onSelectReport={setSelectedReport}
          onDeleteReport={handleDeleteReport}
          onRunDemo={handleRunDemo}
          isRunning={isRunning}
        />
      </main>

      <AdvisorDrawer
        report={selectedReport}
        onClose={() => setSelectedReport(null)}
        onRerun={handleRerunSingle}
        isRunning={isRunning}
      />
    </div>
  )
}

export default App
