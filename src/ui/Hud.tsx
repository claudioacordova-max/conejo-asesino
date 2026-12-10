import { useGame } from '../game/store'
import { isMobileTarget } from '../game/target'
import { DoorIcon, KeyIcon, PauseIcon } from './icons'

// HUD anchored to the stage corners: the current objective at the top centre and the always-visible pause button.
export default function Hud() {
  const paused = useGame((s) => s.screen === 'paused')
  const togglePause = useGame((s) => s.togglePause)
  const phase = useGame((s) => s.phase)
  const hasKey = useGame((s) => s.hasKey)
  const caught = useGame((s) => s.outcome === 'caught')

  const objective =
    phase === 'street'
      ? { icon: <DoorIcon />, text: 'Entra al edificio' }
      : hasKey
        ? { icon: <KeyIcon />, text: 'Sal por la puerta principal' }
        : { icon: <KeyIcon />, text: 'Busca la llave al fondo del edificio' }

  return (
    <div className="hud">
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
