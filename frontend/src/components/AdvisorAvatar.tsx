import React, { useState } from 'react'

interface AdvisorAvatarProps {
  name: string
  avatarUrl?: string | null
  size?: 'sm' | 'md' | 'lg'
}

const SIZE_CLASSES = {
  sm: 'h-9 w-9 text-xs',
  md: 'h-12 w-12 text-sm',
  lg: 'h-14 w-14 text-base',
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}

function getToneClass(name: string): string {
  const tones = [
    'bg-slate-800 text-white',
    'bg-blue-700 text-white',
    'bg-emerald-700 text-white',
    'bg-indigo-700 text-white',
    'bg-teal-700 text-white',
  ]
  let hash = 0
  for (let i = 0; i < name.length; i += 1) {
    hash = (hash * 31 + name.charCodeAt(i)) >>> 0
  }
  return tones[hash % tones.length]
}

export const AdvisorAvatar: React.FC<AdvisorAvatarProps> = ({
  name,
  avatarUrl,
  size = 'md',
}) => {
  const [failed, setFailed] = useState(false)
  const sizeCls = SIZE_CLASSES[size]

  const proxiedUrl = avatarUrl
    ? `/api/avatar-proxy?url=${encodeURIComponent(avatarUrl)}`
    : null

  if (proxiedUrl && !failed) {
    return (
      <img
        src={proxiedUrl}
        alt={name}
        crossOrigin="anonymous"
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
        className={`${sizeCls} shrink-0 rounded-full border border-slate-200 object-cover object-top bg-slate-100`}
      />
    )
  }

  return (
    <div
      aria-label={name}
      className={`${sizeCls} ${getToneClass(name)} flex shrink-0 items-center justify-center rounded-full font-semibold tracking-tight select-none`}
    >
      {getInitials(name)}
    </div>
  )
}
