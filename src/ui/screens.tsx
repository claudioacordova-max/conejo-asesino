import { useState, type ReactNode } from 'react'
import { useSound } from '../audio/engine'
import { useGame } from '../game/store'
import { SpeakerIcon } from './icons'
import { isMobileTarget } from '../game/target'

// Full-screen overlays for each non-playing state. On desktop the first button takes focus for Enter/Space;
// mobile targets are touch first, so no autofocus ring and no keyboard hint.
const autoFocus = !isMobileTarget

// The display lettering: worn cardboard letters, one line per word when asked (the title sets two).
function Display({ as: Tag, text, lines }: { as: 'h1' | 'h2'; text: string; lines?: boolean }) {
  return (
    <Tag className="display-title" aria-label={text}>
      {lines
        ? text.split(' ').map((word, i) => (
            <span key={i} className="display-line" aria-hidden="true">
              {word}
            </span>
          ))
        : text}
    </Tag>
  )
}

function Screen({ label, variant, children }: { label: string; variant: string; children: ReactNode }) {
  return (
    <section className={`screen screen-${variant}`} aria-label={label}>
      <div className="screen-grain" aria-hidden="true" />
      <div className="screen-body">{children}</div>
    </section>
  )
}

export function TitleScreen() {
  const start = useGame((s) => s.start)
  const [settings, setSettings] = useState(false)
  if (settings) return <SettingsScreen variant="title" onBack={() => setSettings(false)} />
  return (
    <Screen label="Título" variant="title">
      {/* The generator sets <title>; the title screen reuses it, one word per line. */}
      <Display as="h1" text={document.title} lines />
      <button type="button" className="ui-button ui-button-primary" autoFocus={autoFocus} onClick={start}>
        Jugar
      </button>
      <button type="button" className="ui-button" onClick={() => setSettings(true)}>
        Configuración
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
  const [settings, setSettings] = useState(false)
  if (settings) return <SettingsScreen variant="pause" onBack={() => setSettings(false)} />
  return (
    <Screen label="Pausa" variant="pause">
      <Display as="h2" text="Pausa" />
      <button type="button" className="ui-button ui-button-primary" autoFocus={autoFocus} onClick={togglePause}>
        Continuar
      </button>
      <button type="button" className="ui-button" onClick={() => setSettings(true)}>
        Configuración
      </button>
      <button type="button" className="ui-button" onClick={toTitle}>
        Volver al título
      </button>
    </Screen>
  )
}

/** Configuración: the sound, in three volumes (general, music, effects). From the title or from the pause. */
function SettingsScreen({ variant, onBack }: { variant: 'title' | 'pause'; onBack: () => void }) {
  const s = useSound()
  const generalSilent = s.muted || s.volume === 0
  return (
    <Screen label="Configuración" variant={`${variant} screen-settings`}>
      <Display as="h2" text="Configuración" />
      <h3 className="settings-heading">Sonido</h3>
      <div className="settings-rows">
        <VolumeRow
          label="General"
          value={s.volume}
          silent={generalSilent}
          onChange={s.setVolume}
          mute={{ pressed: s.muted, toggle: s.toggleMute }}
        />
        <VolumeRow label="Música" value={s.music} silent={s.music === 0} onChange={s.setMusic} />
        <VolumeRow label="Efectos" value={s.effects} silent={s.effects === 0} onChange={s.setEffects} />
      </div>
      <button type="button" className="ui-button ui-button-primary settings-back" autoFocus={autoFocus} onClick={onBack}>
        Volver
      </button>
    </Screen>
  )
}

/** One volume: its name, minus, the level (on «General» it also toggles silence) and plus. Steps of 10 %. */
function VolumeRow({
  label,
  value,
  silent,
  onChange,
  mute,
}: {
  label: string
  value: number
  silent: boolean
  onChange: (v: number) => void
  mute?: { pressed: boolean; toggle: () => void }
}) {
  const muted = mute?.pressed ?? false
  const text = silent ? 'Silencio' : `${Math.round(value * 100)} %`
  return (
    <div className="volume" role="group" aria-label={`Volumen ${label.toLowerCase()}`}>
      <span className="volume-label">{label}</span>
      <button
        type="button"
        className="ui-button ui-icon-button"
        aria-label={`Bajar volumen ${label.toLowerCase()}`}
        disabled={!muted && value <= 0}
        onClick={() => onChange(value - 0.1)}
      >
        −
      </button>
      {mute ? (
        <button type="button" className="ui-button volume-value" aria-pressed={muted} onClick={mute.toggle}>
          <SpeakerIcon muted={silent} />
          <span>{text}</span>
        </button>
      ) : (
        <span className="volume-value volume-readout" aria-live="polite">
          {text}
        </span>
      )}
      <button
        type="button"
        className="ui-button ui-icon-button"
        aria-label={`Subir volumen ${label.toLowerCase()}`}
        disabled={!muted && value >= 1}
        onClick={() => onChange(value + 0.1)}
      >
        +
      </button>
    </div>
  )
}
