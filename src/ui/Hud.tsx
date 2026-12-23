import { BATTERY, canLight } from '../game/battery'
import { MISS_COOLDOWN, startStab } from '../game/combat'
import { HIDE_SPOTS } from '../game/level'
import { toggleHide } from '../game/senses'
import { useGame } from '../game/store'
import { isMobileTarget } from '../game/target'
import { DoorIcon, ExitIcon, FlashlightIcon, HideIcon, KeyIcon, KnifeIcon, PauseIcon } from './icons'

// HUD anchored to the stage corners: the current objective at the top centre and the always-visible pause button.
export default function Hud() {
  const paused = useGame((s) => s.screen === 'paused')
  const togglePause = useGame((s) => s.togglePause)
  const phase = useGame((s) => s.phase)
  const hasKey = useGame((s) => s.hasKey)
  const caught = useGame((s) => s.outcome === 'caught')
  const hiddenIn = useGame((s) => s.hiddenIn)
  const nearSpot = useGame((s) => s.nearSpot)
  const hidden = hiddenIn !== null
  const armed = useGame((s) => s.hasKnife && s.phase === 'inside')
  const showAttack = armed && !hidden && !caught && !paused
  const hideSpot = HIDE_SPOTS[hiddenIn ?? nearSpot ?? -1]

  const objective =
    phase === 'street'
      ? { icon: <DoorIcon />, text: 'Entra al edificio' }
      : hasKey
        ? { icon: <KeyIcon />, text: 'Sal por la puerta principal' }
        : { icon: <KeyIcon />, text: 'Busca la llave' }

  return (
    <div className="hud">
      {hidden && <div className={`hide-view hide-view-${hideSpot.kind}`} aria-hidden="true" />}

      {!caught && !paused && (
        <div
          className={`hud-corner hud-top-center hud-prompt panel${hasKey ? ' hud-prompt-key' : ''}`}
          role="status"
          key={objective.text}
        >
          {objective.icon}
          <span>{objective.text}</span>
        </div>
      )}

      {!caught && !paused && hideSpot && (
        // No hint of whether a creature is watching (GAME.md, «Sin ayudas en pantalla»).
        <div className={`hud-action${showAttack ? ' hud-action-shifted' : ''}`}>
          <button
            type="button"
            className="ui-button"
            aria-label={hidden ? 'Salir del escondite (E)' : 'Esconderse (E)'}
            onClick={toggleHide}
          >
            {hidden ? <ExitIcon /> : <HideIcon />}
            <span>{hidden ? 'Salir' : 'Esconderse'}</span>
          </button>
        </div>
      )}

      {showAttack && <AttackButton />}

      {!caught && !paused && <FlashlightButton />}

      {phase === 'inside' && !caught && !paused && (
        <div className="hud-corner hud-top-left hud-items" aria-label="Objetos">
          {armed && (
            <span className="hud-item" aria-label="Cuchillo">
              <KnifeIcon />
            </span>
          )}
          <BatteryMeter />
        </div>
      )}

      <div className="hud-corner hud-top-right">
        <button
          type="button"
          className="ui-button ui-icon-button"
          aria-label={isMobileTarget ? 'Pausa' : 'Pausa (Esc)'}
          disabled={paused || caught}
          onClick={togglePause}
        >
          <PauseIcon />
        </button>
      </div>
    </div>
  )
}

// The flashlight's charge (an object the guard carries, so it may show; GAME.md «Pilas»): a small battery gauge next
// to the knife, and the spare batteries as «+N». Re-renders only on 2 % steps of the charge.
function BatteryMeter() {
  const level = useGame((s) => Math.ceil(s.battery * 50) / 50)
  const spare = useGame((s) => s.spareCells)
  const low = level > 0 && level < BATTERY.low
  const pct = Math.round(level * 100)
  return (
    <span
      className={`hud-item hud-battery${low ? ' is-low' : ''}${level <= 0 ? ' is-empty' : ''}`}
      role="meter"
      aria-label="Batería de la linterna"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
    >
      <span className="hud-battery-cell" aria-hidden="true">
        <span className="hud-battery-fill" style={{ width: `${pct}%` }} />
      </span>
      {spare > 0 && (
        <span className="hud-battery-spare" aria-label={`${spare} ${spare === 1 ? 'pila' : 'pilas'} de repuesto`}>
          +{spare}
        </span>
      )}
    </span>
  )
}

// Flashlight on/off (L key on desktop): a smaller round button above the action buttons, in the right thumb's reach.
// With no charge and no spare it looks dead; with a spare, pressing it puts the battery in (game/battery.ts).
function FlashlightButton() {
  const on = useGame((s) => s.flashlightOn)
  const dead = useGame((s) => !canLight({ battery: s.battery, spare: s.spareCells }))
  const toggle = useGame((s) => s.toggleFlashlight)
  const label = dead ? 'Linterna sin batería' : on ? 'Apagar la linterna' : 'Encender la linterna'
  return (
    <div className="hud-light">
      <button
        type="button"
        className={`ui-button ui-icon-button${on ? ' is-on' : ''}${dead ? ' is-dead' : ''}`}
        aria-label={isMobileTarget ? label : `${label} (L)`}
        aria-pressed={on}
        aria-disabled={dead}
        onPointerDown={(e) => {
          e.preventDefault()
          toggle()
        }}
      >
        <FlashlightIcon on={on} />
      </button>
    </div>
  )
}

// The stab (F key on desktop). After a miss it waits MISS_COOLDOWN seconds: a ring empties as it recharges.
function AttackButton() {
  const left = useGame((s) => Math.max(0, Math.ceil((s.stabCooldownUntil - s.elapsed) * 10) / 10))
  const justHit = useGame((s) => s.stabHit === true && s.elapsed - s.stabAt < 1.6)
  const ready = left <= 0
  const share = Math.min(1, left / MISS_COOLDOWN)
  return (
    <div className="hud-attack">
      {!ready && <span className="hud-action-note">{Math.ceil(left)} s</span>}
      {justHit && <span className="hud-action-note hud-attack-hit">¡Lo derribaste!</span>}
      <button
        type="button"
        className={`ui-button${ready ? '' : ' is-cooling'}`}
        aria-label={isMobileTarget ? 'Atacar con el cuchillo' : 'Atacar con el cuchillo (F)'}
        disabled={!ready}
        onPointerDown={(e) => {
          e.preventDefault()
          startStab()
        }}
        style={{ ['--cool' as string]: `${share * 360}deg` }}
      >
        <KnifeIcon />
        <span>Atacar</span>
      </button>
    </div>
  )
}
