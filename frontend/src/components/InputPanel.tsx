import React, { useRef, useState } from 'react'
import {
  FileSpreadsheet,
  Play,
  RefreshCw,
  Sparkles,
  UserPlus,
  Users,
  Wand2,
} from 'lucide-react'
import type { AdvisorInput } from '../types/advisor'

interface InputPanelProps {
  userBackground: string
  onUserBackgroundChange: (val: string) => void
  isRunning: boolean
  onStartBatch: (advisors: AdvisorInput[], forceRefresh: boolean) => void
}

const SAMPLE_BATCH_TEXT = `Kaiming He, MIT
Fei-Fei Li, Stanford`

const SAMPLE_BACKGROUND =
  '格式示例：做过计算机视觉与多模态表征学习，有图像生成与高效微调相关项目经验，关注视觉基础模型与通用智能体方向，计划申请 Fall 2027 PhD。'

function parseBatchLines(text: string): AdvisorInput[] {
  const results: AdvisorInput[] = []
  const lines = text.split(/\r?\n/)
  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line || line.startsWith('#')) continue
    // Support comma, Chinese comma, tab, or pipe separators
    const parts = line.split(/[,，\t|]/).map((p) => p.trim())
    if (parts.length < 2) continue
    const [name, institution, homepage] = parts
    // Skip CSV header row if present
    if (
      name.toLowerCase() === 'name' ||
      name.toLowerCase() === 'advisor' ||
      name === '姓名'
    ) {
      continue
    }
    if (name.length >= 2 && institution.length >= 2) {
      results.push({
        name,
        institution,
        homepage_url: homepage || undefined,
      })
    }
  }
  return results
}

export const InputPanel: React.FC<InputPanelProps> = ({
  userBackground,
  onUserBackgroundChange,
  isRunning,
  onStartBatch,
}) => {
  const [mode, setMode] = useState<'single' | 'batch'>('single')
  const [singleName, setSingleName] = useState('')
  const [singleInst, setSingleInst] = useState('')
  const [singleUrl, setSingleUrl] = useState('')
  const [batchText, setBatchText] = useState('')
  const [forceRefresh, setForceRefresh] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const handleCsvUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      const content = typeof reader.result === 'string' ? reader.result : ''
      setBatchText(content)
      setMode('batch')
      setErrorMsg(null)
    }
    reader.readAsText(file, 'utf-8')
    e.target.value = ''
  }

  const handleLoadSample = () => {
    setMode('batch')
    setBatchText(SAMPLE_BATCH_TEXT)
    if (!userBackground.trim()) {
      onUserBackgroundChange(SAMPLE_BACKGROUND)
    }
    setErrorMsg(null)
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)

    let advisors: AdvisorInput[] = []
    if (mode === 'single') {
      if (singleName.trim().length < 2 || singleInst.trim().length < 2) {
        setErrorMsg('请填写完整的导师姓名和学校名称（例如：Aviral Kumar / CMU）。')
        return
      }
      advisors = [
        {
          name: singleName.trim(),
          institution: singleInst.trim(),
          homepage_url: singleUrl.trim() || undefined,
        },
      ]
    } else {
      advisors = parseBatchLines(batchText)
      if (advisors.length === 0) {
        setErrorMsg('未解析到有效名单，请按每行「姓名, 学校, [可选主页URL]」格式输入。')
        return
      }
    }

    onStartBatch(advisors, forceRefresh)
  }

  const parsedCount = mode === 'batch' ? parseBatchLines(batchText).length : singleName.trim() && singleInst.trim() ? 1 : 0

  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
        <div className="flex items-center gap-1.5 rounded-lg bg-slate-100 p-1">
          <button
            id="mode-single-btn"
            type="button"
            onClick={() => setMode('single')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              mode === 'single'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <UserPlus className="h-3.5 w-3.5" />
            单人深度调研
          </button>
          <button
            id="mode-batch-btn"
            type="button"
            onClick={() => setMode('batch')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              mode === 'batch'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Users className="h-3.5 w-3.5" />
            批量导入对比
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            id="load-sample-btn"
            type="button"
            onClick={handleLoadSample}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900"
          >
            <Wand2 className="h-3.5 w-3.5 text-blue-600" />
            填入格式示例
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.txt"
            className="hidden"
            onChange={handleCsvUpload}
          />
          <button
            id="upload-csv-btn"
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
            导入 CSV
          </button>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="grid gap-5 p-5 lg:grid-cols-12">
        {/* Left: Target Advisor Input */}
        <div className="space-y-3 lg:col-span-7">
          {mode === 'single' ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="advisor-name" className="mb-1 block text-xs font-medium text-slate-700">
                  导师姓名 <span className="text-rose-500">*</span>
                </label>
                <input
                  id="advisor-name"
                  type="text"
                  value={singleName}
                  onChange={(e) => setSingleName(e.target.value)}
                  placeholder="英文/拼音全名，如: Kaiming He"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15"
                />
              </div>
              <div>
                <label htmlFor="advisor-inst" className="mb-1 block text-xs font-medium text-slate-700">
                  学校 / 机构 <span className="text-rose-500">*</span>
                  <span className="ml-1 font-normal text-slate-400">冷门校建议填英文全称</span>
                </label>
                <input
                  id="advisor-inst"
                  type="text"
                  value={singleInst}
                  onChange={(e) => setSingleInst(e.target.value)}
                  placeholder="常见简称或英文全称，如: MIT / SJTU / University of Edinburgh"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15"
                />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="advisor-url" className="mb-1 block text-xs font-medium text-slate-700">
                  个人或实验室主页 URL{' '}
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                    非必填
                  </span>
                  <span className="ml-1 font-normal text-slate-400">可完全留空，系统会自动搜索定位</span>
                </label>
                <input
                  id="advisor-url"
                  type="url"
                  value={singleUrl}
                  onChange={(e) => setSingleUrl(e.target.value)}
                  placeholder="无需填写；仅在同名难区分或已知精确主页时可选填入 https://..."
                  className="w-full rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15"
                />
              </div>
            </div>
          ) : (
            <div>
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor="batch-textarea" className="text-xs font-medium text-slate-700">
                  批量导师名单（每行：<code className="rounded bg-slate-100 px-1 py-0.5 text-[11px]">姓名, 学校</code>，第 3 列主页链接非必填可直接省略）
                </label>
                <span className="font-mono text-xs text-slate-500">已识别 {parsedCount} 位</span>
              </div>
              <textarea
                id="batch-textarea"
                rows={5}
                value={batchText}
                onChange={(e) => setBatchText(e.target.value)}
                placeholder={`Kaiming He, MIT\nFei-Fei Li, Stanford\nGeoffrey Hinton, University of Toronto`}
                className="w-full rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2 font-mono text-xs leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15"
              />
            </div>
          )}
        </div>

        {/* Right: Applicant Research Background & Submit */}
        <div className="flex flex-col justify-between space-y-3 lg:col-span-5 lg:border-l lg:border-slate-100 lg:pl-5">
          <div>
            <label htmlFor="user-background" className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-700">
              <Sparkles className="h-3.5 w-3.5 text-blue-600" />
              个人研究背景与兴趣{' '}
              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                非必填
              </span>
            </label>
            <textarea
              id="user-background"
              rows={3}
              value={userBackground}
              onChange={(e) => onUserBackgroundChange(e.target.value)}
              placeholder="可简述你的研究方向、代表项目与目标领域（例如：做过计算机视觉与多模态检索，关注高效推理或 3D 生成，申请 Fall 2027 PhD），用于生成 Fit 评分与套磁切入点..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-600 select-none">
              <input
                id="force-refresh-checkbox"
                type="checkbox"
                checked={forceRefresh}
                onChange={(e) => setForceRefresh(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <RefreshCw className="h-3 w-3 text-slate-400" />
              绕过本地缓存强制重抓
            </label>

            <button
              id="start-analyze-btn"
              type="submit"
              disabled={isRunning || parsedCount === 0}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {isRunning ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                  并发采集中...
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-current" />
                  开始深度调研{parsedCount > 1 ? ` (${parsedCount} 位)` : ''}
                </>
              )}
            </button>
          </div>
        </div>

        {errorMsg && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-700 lg:col-span-12">
            {errorMsg}
          </div>
        )}
      </form>
    </section>
  )
}
