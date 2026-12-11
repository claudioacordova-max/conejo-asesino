import { HIDE_SPOTS } from '../game/level'
import { toggleHide } from '../game/senses'
import { useGame } from '../game/store'
import { isMobileTarget } from '../game/target'
import { DoorIcon, ExitIcon, HideIcon, KeyIcon, PauseIcon } from './icons'

// HUD anchored to the stage corners: the current objective at the top centre and the always-visible pause button.
export default function Hud() {
  const paused = useGame((s) => s.screen === 'paused')
  const togglePause = useGame((s) => s.togglePause)
  const phase = useGame((s) => s.phase)
  const hasKey = useGame((s) => s.hasKey)
  const caught = useGame((s) => s.outcome === 'caught')
  const hiddenIn = useGame((s) => s.hiddenIn)
  const nearSpot = useGame((s) => s.nearSpot)
  const spotted = useGame((s) => s.spotted)
  const hidden = hiddenIn !== null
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

      {!caught && (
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
        <div className={`hud-action${spotted && !hidden ? ' hud-action-warn' : ''}`}>
          {spotted && !hidden && <span className="hud-action-note">Te están viendo</span>}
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
