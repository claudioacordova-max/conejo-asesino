import { KeyboardControls } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { Suspense } from 'react'
import { keyMap, onControlChange } from './game/input'
import { isMobileTarget } from './game/target'
import FpsMeter, { fpsEnabled } from './scene/FpsMeter'
import GameClock from './scene/GameClock'
import Player from './scene/Player'
import Rabbit from './scene/Rabbit'
import World from './scene/World'
import GameUi from './ui/GameUi'

// Game shell: canvas with the UI overlay on top. Extend it; do not wrap it in a page layout.
// Desktop: the game fills the viewport. Mobile targets: it fills a stage with a fixed short axis and a flexible long axis (shell.css).
export default function App() {
  const game = (
    <div className="game">
      <Canvas className="game-canvas" dpr={[1, 1.75]} camera={{ position: [0, 3, 4.5], fov: 55, near: 0.1, far: 80 }}>
        <World />
        <Player />
        <Suspense fallback={null}>
          <Rabbit />
        </Suspense>
        <GameClock />
        {fpsEnabled && <FpsMeter />}
      </Canvas>
      <GameUi />
    </div>
  )

  return (
    <KeyboardControls map={keyMap} onChange={onControlChange}>
      {isMobileTarget ? (
        <div className="stage-host">
          <div className="stage">{game}</div>
          {/* Play continues behind this hint; a real-time game should pause when it shows. */}
          <div className="rotate-hint" role="alert">
            Gira el dispositivo
          </div>
        </div>
      ) : (
        game
      )}
    </KeyboardControls>
  )
}
