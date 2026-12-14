import type { ReactNode } from 'react'
import { useSound } from '../audio/engine'
import { useGame } from '../game/store'
import { SpeakerIcon } from './icons'
import { isMobileTarget } from '../game/target'

// Full-screen overlays for each non-playing state. On desktop the first button takes focus for Enter/Space;
// mobile targets are touch first, so no autofocus ring and no keyboard hint.
const autoFocus = !isMobileTarget

function Screen({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section className="screen" aria-label={label}>
      <div className="screen-panel panel">{children}</div>
    </section>
  )
}

export function TitleScreen() {
  const start = useGame((s) => s.start)
  return (
    <Screen label="Título">
      {/* The generator sets <title>; the title screen reuses it. */}
      <h1 className="screen-title">{document.title}</h1>
      <button type="button" className="ui-button ui-button-primary" autoFocus={autoFocus} onClick={start}>
        Jugar
      </button>
      {!isMobileTarget && (
        <p className="screen-hint">
          <kbd>Esc</kbd> pausa
        </p>
      )}
    </Screen>
  )
}

export function PauseScreen() {
  const togglePause = useGame((s) => s.togglePause)
  const toTitle = useGame((s) => s.toTitle)
  return (
    <Screen label="Pausa">
      <h2 className="screen-title">Pausa</h2>
      <button type="button" className="ui-button ui-button-primary" autoFocus={autoFocus} onClick={togglePause}>
        Continuar
      </button>
      <VolumeControl />
      <button type="button" className="ui-button" onClick={toTitle}>
        Salir al título
      </button>
    </Screen>
  )
}

/** Volume in steps of 10 %, and mute on the middle button. Kept in the browser (audio/engine.ts). */
function VolumeControl() {
  const volume = useSound((s) => s.volume)
  const muted = useSound((s) => s.muted)
  const setVolume = useSound((s) => s.setVolume)
  const toggleMute = useSound((s) => s.toggleMute)
  const silent = muted || volume === 0
  return (
    <div className="volume" role="group" aria-label="Volumen">
      <button
        type="button"
        className="ui-button ui-icon-button"
        aria-label="Bajar volumen"
        disabled={!muted && volume <= 0}
        onClick={() => setVolume(volume - 0.1)}
      >
        −
      </button>
      <button type="button" className="ui-button volume-value" aria-pressed={muted} onClick={toggleMute}>
        <SpeakerIcon muted={silent} />
        <span>{silent ? 'Silencio' : `Sonido ${Math.round(volume * 100)} %`}</span>
      </button>
      <button
        type="button"
        className="ui-button ui-icon-button"
        aria-label="Subir volumen"
        disabled={!muted && volume >= 1}
        onClick={() => setVolume(volume + 0.1)}
      >
        +
      </button>
    </div>
  )
}

export function GameOverScreen() {
  const won = useGame((s) => s.outcome === 'won')
  const start = useGame((s) => s.start)
  const toTitle = useGame((s) => s.toTitle)
  return (
    <Screen label={won ? 'Escapaste' : 'Te atraparon'}>
      <h2 className="screen-title">{won ? 'Escapaste' : 'Te atraparon'}</h2>
      <p className="screen-hint">
        {won ? 'Saliste del edificio con la llave.' : 'Las criaturas te alcanzaron antes de salir.'}
      </p>
      <button type="button" className="ui-button ui-button-primary" autoFocus={autoFocus} onClick={start}>
        Jugar de nuevo
      </button>
      <button type="button" className="ui-button" onClick={toTitle}>
        Volver al título
      </button>
    </Screen>
  )
}
