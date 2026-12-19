import { useGame } from '../game/store'
import EndingScreen from './EndingUi'
import Hud from './Hud'
import TouchControls from './TouchControls'
import { PauseScreen, TitleScreen } from './screens'

// UI overlay above the canvas. It ignores the pointer; only its controls and screens take it.
// The game over screen is the ending (victory cinematic and dance, or the defeat's top view; src/ui/EndingUi.tsx).
export default function GameUi() {
  const screen = useGame((s) => s.screen)

  return (
    <div className="ui">
      {screen === 'playing' && <TouchControls />}
      {(screen === 'playing' || screen === 'paused') && <Hud />}
      {screen === 'title' && <TitleScreen />}
      {screen === 'paused' && <PauseScreen />}
      {screen === 'gameover' && <EndingScreen />}
    </div>
  )
}
