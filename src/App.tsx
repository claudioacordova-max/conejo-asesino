import { KeyboardControls } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { Suspense, lazy } from 'react'
import SoundListener from './audio/SoundListener'
import { devEnabled } from './game/debug'
import { keyMap, onControlChange } from './game/input'
import { isMobileTarget } from './game/target'
import FpsMeter, { fpsEnabled } from './scene/FpsMeter'
import GameClock from './scene/GameClock'
import Player from './scene/Player'
import Ally from './scene/Ally'
import CellPickups from './scene/CellPickups'
import Creature from './scene/Creature'
import Ending from './scene/Ending'
import Furniture from './scene/Furniture'
import KeyPickup from './scene/KeyPickup'
import KnifePickup from './scene/KnifePickup'
import World from './scene/World'
import GameUi from './ui/GameUi'

// Developer mode (?dev): its code is a separate chunk, loaded only when the flag is on.
const DevPanel = lazy(() => import('./dev/DevPanel'))
const DevScene = lazy(() => import('./dev/DevScene'))

// Game shell: canvas with the UI overlay on top. Extend it; do not wrap it in a page layout.
// Desktop: the game fills the viewport. Mobile targets: it fills a stage with a fixed short axis and a flexible long axis (shell.css).
export default function App() {
  const game = (
    <div className="game">
      <Canvas className="game-canvas" dpr={[1, 1.75]} camera={{ position: [0, 3, 4.5], fov: 55, near: 0.1, far: 80 }}>
        {/* First: each frame it advances the endings and sets their camera before the others read them. */}
        <Ending />
        <World />
        <Player />
        <KeyPickup />
        <KnifePickup />
        <CellPickups />
        <Suspense fallback={null}>
          <Furniture />
        </Suspense>
        <Suspense fallback={null}>
          <Creature name="conejo" />
          <Creature name="gato" />
          <Creature name="oso" />
        </Suspense>
        {/* After the creatures: within a frame, a creature's own blow resolves before the ally's (game/ally.ts). */}
        <Suspense fallback={null}>
          <Ally />
        </Suspense>
        <GameClock />
        <SoundListener />
        {fpsEnabled && <FpsMeter />}
        {devEnabled && (
          <Suspense fallback={null}>
            <DevScene />
          </Suspense>
        )}
      </Canvas>
      <GameUi />
      {devEnabled && (
        <Suspense fallback={null}>
          <DevPanel />
        </Suspense>
      )}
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
