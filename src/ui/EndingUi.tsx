import { useEffect, useRef, useState } from 'react'
import { ally } from '../game/ally'
import { skipVictory } from '../game/ending'
import { useGame } from '../game/store'
import { isMobileTarget } from '../game/target'
import { useEndingUi } from '../scene/Ending'

// The endings' interface (the scene is src/scene/Ending.tsx, the timing game/ending.ts). Victory: cinema bars, a
// discreet «Toca para saltar» after 1 s, the big «ESCAPASTE», then a side panel during the dance with the time, who
// helped and the buttons. Defeat: a side panel with who caught the guard; the buttons come at 2 s. Each result is
// announced to screen readers. The panel sits on the right; the picture moves left so the guard stays clear of it.

const ARM_DELAY = 450 // ms before freshly shown buttons take a tap: the tap that skipped never presses one
const CREATURE_LABEL: Record<string, string> = { conejo: 'el conejo', gato: 'el gato', oso: 'el oso' }
const ALLY_LABEL: Record<string, string> = { zorro: 'el zorro', perro: 'el perro' }

export function formatTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** Who helped, in words: the ally knocked enemies down and/or gave the battery, or nobody did. */
export function helpLine(kind: string, hits: number, gave: boolean): string {
  const who = ALLY_LABEL[kind] ?? 'tu aliado'
  const did: string[] = []
  if (hits > 0) did.push(hits === 1 ? 'derribó a una criatura' : `derribó ${hits} criaturas`)
  if (gave) did.push('te dio una pila')
  if (!did.length) return 'Escapaste sin ayuda.'
  return `Te ayudó ${who}: ${did.join(' y ')}.`
}

/** Buttons that only take input a moment after they appear. */
function useArmed(shown: boolean) {
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    if (!shown) {
      setArmed(false)
      return
    }
    const id = setTimeout(() => setArmed(true), ARM_DELAY)
    return () => clearTimeout(id)
  }, [shown])
  return armed
}

function EndButtons({ shown }: { shown: boolean }) {
  const start = useGame((s) => s.start)
  const toTitle = useGame((s) => s.toTitle)
  const armed = useArmed(shown)
  const first = useRef<HTMLButtonElement>(null)
  // Focus only once armed (desktop), so a key that skipped the cinematic never activates it.
  useEffect(() => {
    if (armed && !isMobileTarget) first.current?.focus()
  }, [armed])
  if (!shown) return null
  return (
    <div className={`ending-buttons${armed ? '' : ' is-arming'}`}>
      <button ref={first} type="button" className="ui-button ui-button-primary" onClick={() => armed && start()}>
        Jugar de nuevo
      </button>
      <button type="button" className="ui-button" onClick={() => armed && toTitle()}>
        Volver al título
      </button>
    </div>
  )
}

function Victory() {
  const ui = useEndingUi()
  const elapsed = useGame((s) => s.elapsed)
  const gave = useGame((s) => s.allyGave)
  const allyKind = useGame((s) => s.allyKind)
  const help = helpLine(allyKind, ally.hits, gave)
  const time = formatTime(elapsed)

  // Any key during the cinematic skips straight to the dance.
  useEffect(() => {
    if (!ui.cinematic) return
    const onKey = (e: KeyboardEvent) => {
      if (e.repeat) return
      if (skipVictory()) e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ui.cinematic])

  return (
    <section className="ending ending-victory" aria-label="Escapaste">
      <p className="sr-only" role="status">
        Escapaste. Tiempo {time}. {help}
      </p>
      <div className={`ending-bars${ui.cinematic ? ' is-on' : ''}`} aria-hidden="true">
        <span />
        <span />
      </div>
      {ui.cinematic && (
        <button
          type="button"
          className="ending-skip"
          aria-label="Saltar la cinemática"
          onPointerDown={(e) => {
            e.preventDefault()
            skipVictory()
          }}
        >
          {ui.skipHint && <span className="ending-skip-hint">{isMobileTarget ? 'Toca para saltar' : 'Toca o pulsa una tecla para saltar'}</span>}
        </button>
      )}
      {ui.title && (
        <h2 className="ending-title display-title" aria-hidden="true">
          ESCAPASTE
        </h2>
      )}
      {ui.panel && (
        <div className="ending-panel">
          <h2 className="ending-panel-title display-title">ESCAPASTE</h2>
          <dl className="ending-facts">
            <dt>Tiempo</dt>
            <dd>{time}</dd>
          </dl>
          <p className="ending-line">{help}</p>
          <EndButtons shown={ui.buttons} />
        </div>
      )}
    </section>
  )
}

function Defeat() {
  const ui = useEndingUi()
  const by = useGame((s) => s.caughtBy)
  const text = `Te atrapó ${CREATURE_LABEL[by ?? ''] ?? 'una criatura'}`
  return (
    <section className="ending ending-defeat" aria-label="Te atraparon">
      <p className="sr-only" role="alert">
        {text}.
      </p>
      {ui.panel && (
        <div className="ending-panel">
          <h2 className="ending-panel-title display-title">{text}</h2>
          <EndButtons shown={ui.buttons} />
        </div>
      )}
    </section>
  )
}

/** The game over screen: the ending that matches the run's outcome. */
export default function EndingScreen() {
  const outcome = useGame((s) => s.outcome)
  return outcome === 'won' ? <Victory /> : <Defeat />
}
