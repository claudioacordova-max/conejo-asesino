import { create } from 'zustand'
import { debug, type DebugEvent } from '../game/debug'
import type { Mode, Role } from '../game/perception'

// Developer mode state (?dev): panel open or closed, current tab, which 3D drawings show, and the event log.
// Loaded only when the developer mode is on (App lazy-imports src/dev/).

export type DrawKey = 'cones' | 'noise' | 'points' | 'light' | 'pack'

type DevState = {
  open: boolean
  tab: string
  draw: Record<DrawKey, boolean>
  setOpen: (open: boolean) => void
  setTab: (tab: string) => void
  toggleDraw: (key: DrawKey) => void
}

export const useDev = create<DevState>()((set) => ({
  open: true,
  tab: 'criaturas',
  draw: { cones: true, noise: true, points: true, light: false, pack: false },
  setOpen: (open) => set({ open }),
  setTab: (tab) => set({ tab }),
  toggleDraw: (key) => set((s) => ({ draw: { ...s.draw, [key]: !s.draw[key] } })),
}))

/** Event log, newest last. Mutable module state; the panel polls it while open. */
export const LOG_SIZE = 200
export const eventLog: DebugEvent[] = []
export function clearLog() {
  eventLog.length = 0
}

debug.onEvent = (e) => {
  eventLog.push(e)
  if (eventLog.length > LOG_SIZE) eventLog.shift()
}

export const MODE_LABEL: Record<Mode, string> = {
  sleep: 'dormida',
  patrol: 'patrulla',
  suspect: 'sospecha',
  hunt: 'caza',
  search: 'búsqueda',
  reveal: 'va a sacarte',
  stun: 'aturdida',
}

export const ROLE_LABEL: Record<Role, string> = {
  cazadora: 'cazadora',
  cortadora: 'cortadora',
  bloqueadora: 'bloqueadora',
  vigia: 'vigía',
}

/** One colour per pack role, shared by the «Manada» tab and the 3D lines. */
export const ROLE_COLOR: Record<Role, string> = {
  cazadora: '#ef4444',
  cortadora: '#38bdf8',
  bloqueadora: '#a78bfa',
  vigia: '#f59e0b',
}
export const SEARCH_COLOR = '#fb923c'

/** One colour per alert mode, shared by the panel and the 3D cones. */
export const MODE_COLOR: Record<Mode, string> = {
  sleep: '#6b7280',
  patrol: '#4ade80',
  suspect: '#facc15',
  hunt: '#ef4444',
  search: '#fb923c',
  reveal: '#e879f9',
  stun: '#6b7280',
}
