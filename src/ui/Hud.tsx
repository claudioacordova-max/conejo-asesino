import { useGame } from '../game/store'
import { isMobileTarget } from '../game/target'
import { ClockIcon, DoorIcon, PauseIcon } from './icons'

// HUD anchored to the stage corners: survival time and the always-visible pause button.
// Contextual: on the street, a small objective prompt at the top centre until the player walks in.
export default function Hud() {
  const seconds = useGame((s) => Math.floor(s.elapsed))
  const paused = useGame((s) => s.screen === 'paused')
  const togglePause = useGame((s) => s.togglePause)
  const onStreet = useGame((s) => s.phase === 'street')

  return (
    <div className="hud">
      <div className="hud-corner hud-top-left panel" role="group" aria-label="Tiempo">
        <ClockIcon />
        <span className="hud-value">{seconds}</span>
      </div>

      {onStreet && (
        <div className="hud-corner hud-top-center hud-prompt panel" role="status">
          <DoorIcon />
          <span>Entra al edificio</span>
        </div>
      )}

      <div className="hud-corner hud-top-right">
        <button
          type="button"
          className="ui-button ui-icon-button"
          aria-label={isMobileTarget ? 'Pausa' : 'Pausa (Esc)'}
          disabled={paused}
          onClick={togglePause}
        >
          <PauseIcon />
        </button>
      </div>
    </div>
  )
}
