import { useEffect, useState } from 'react'
import { useDev, type DrawKey } from './devState'
import { DEV_TABS } from './tabs'
import './dev.css'

// Developer mode panel (?dev): a foldable column on the left edge, between the knife icon and the joystick's resting
// place, so the touch controls and the HUD buttons stay free. Redraws a few times per second while open.
const REFRESH_MS = 250
const DRAW_LABELS: [DrawKey, string][] = [
  ['cones', 'Conos'],
  ['noise', 'Ruido'],
  ['points', 'Puntos'],
  ['light', 'Luz'],
  ['pack', 'Manada'],
]

export default function DevPanel() {
  const { open, tab, draw, setOpen, setTab, toggleDraw } = useDev()
  const [, setTick] = useState(0)

  useEffect(() => {
    if (!open) return
    const id = setInterval(() => setTick((t) => t + 1), REFRESH_MS)
    return () => clearInterval(id)
  }, [open])

  const current = DEV_TABS.find((t) => t.id === tab) ?? DEV_TABS[0]

  if (!open)
    return (
      <button type="button" className="dev-toggle" onClick={() => setOpen(true)} aria-label="Abrir modo desarrollador">
        DEV
      </button>
    )

  return (
    <aside className="dev-panel" aria-label="Modo desarrollador">
      <div className="dev-bar">
        <nav className="dev-tabs">
          {DEV_TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              className={t.id === current.id ? 'is-active' : ''}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </nav>
        <button type="button" className="dev-close" onClick={() => setOpen(false)} aria-label="Plegar">
          ‹
        </button>
      </div>
      <div className="dev-draw">
        {DRAW_LABELS.map(([k, label]) => (
          <label key={k}>
            <input type="checkbox" checked={draw[k]} onChange={() => toggleDraw(k)} />
            {label}
          </label>
        ))}
      </div>
      <div className="dev-body">{current.render()}</div>
    </aside>
  )
}
