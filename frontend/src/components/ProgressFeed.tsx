import React from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  XCircle,
} from 'lucide-react'

export interface AdvisorProgressState {
  advisorKey: string
  advisorName: string
  institution: string
  overall: 'running' | 'done' | 'error'
  lastMessage: string
  layers: Record<string, string>
}

interface ProgressFeedProps {
  items: AdvisorProgressState[]
  isRunning: boolean
}

const LAYER_LABELS: { key: string; label: string }[] = [
  { key: 'academic', label: '学术与转向' },
  { key: 'funding', label: 'NSF 经费' },
  { key: 'homepage', label: '主页生态' },
  { key: 'web_signals', label: '暗流动态' },
  { key: 'synthesis', label: '证据汇总' },
]

function LayerPill({ label, status }: { label: string; status?: string }) {
  let cls = 'border-slate-200 bg-slate-50 text-slate-400'
  let icon = <Circle className="h-3 w-3" />

  if (status === 'running') {
    cls = 'border-blue-200 bg-blue-50 text-blue-700'
    icon = <Loader2 className="h-3 w-3 animate-spin" />
  } else if (status === 'ok') {
    cls = 'border-emerald-200 bg-emerald-50 text-emerald-700'
    icon = <CheckCircle2 className="h-3 w-3" />
  } else if (status === 'degraded' || status === 'empty') {
    cls = 'border-amber-200 bg-amber-50 text-amber-700'
    icon = <AlertTriangle className="h-3 w-3" />
  } else if (status === 'failed') {
    cls = 'border-rose-200 bg-rose-50 text-rose-700'
    icon = <XCircle className="h-3 w-3" />
  }

  return (
    <span className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${cls}`}>
      {icon}
      {label}
    </span>
  )
}

export const ProgressFeed: React.FC<ProgressFeedProps> = ({ items, isRunning }) => {
  if (items.length === 0) return null

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          {isRunning ? (
            <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
          ) : (
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          )}
          <h2 className="text-xs font-semibold tracking-wide text-slate-700 uppercase">
            实时采集进度流 (SSE)
          </h2>
        </div>
        <span className="font-mono text-xs text-slate-500">
          {items.filter((i) => i.overall === 'done').length} / {items.length} 已完成
        </span>
      </div>

      <div className="space-y-2.5">
        {items.map((item) => (
          <div
            key={item.advisorKey}
            className="flex flex-col gap-2 rounded-lg border border-slate-100 bg-slate-50/70 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="truncate text-sm font-semibold text-slate-900">
                  {item.advisorName}
                </span>
                <span className="truncate text-xs text-slate-500">{item.institution}</span>
              </div>
              <p className="mt-0.5 truncate text-xs text-slate-500">{item.lastMessage}</p>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {LAYER_LABELS.map(({ key, label }) => (
                <LayerPill key={key} label={label} status={item.layers[key]} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
