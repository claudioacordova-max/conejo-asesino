import { create } from 'zustand'
import { resetControls } from './controls'

// Screen state machine: title -> playing <-> paused -> gameover -> playing | title.
export type Screen = 'title' | 'playing' | 'paused' | 'gameover'
// Within a run: the player starts on the street and the game proper begins once inside the building.
export type Phase = 'street' | 'inside'

type GameState = {
  screen: Screen
  phase: Phase
  run: number // increments on every new run so the scene can reset positions
  elapsed: number // seconds survived inside the building
  start: () => void
  enterBuilding: () => void
  togglePause: () => void
  endGame: () => void
  toTitle: () => void
  tick: (delta: number) => void
}

const MAX_STEP = 0.1 // seconds

// Read in components with useGame(selector); outside React with useGame.getState().
export const useGame = create<GameState>()((set) => ({
  screen: 'title',
  phase: 'street',
  run: 0,
  elapsed: 0,
  start: () => {
    resetControls()
    set((s) => ({ screen: 'playing', phase: 'street', elapsed: 0, run: s.run + 1 }))
  },
  enterBuilding: () => set((s) => (s.screen === 'playing' && s.phase === 'street' ? { phase: 'inside' } : {})),
  togglePause: () =>
    set((s) =>
      s.screen === 'playing' ? { screen: 'paused' } : s.screen === 'paused' ? { screen: 'playing' } : {},
    ),
  endGame: () => set({ screen: 'gameover' }),
  toTitle: () => set({ screen: 'title', phase: 'street', elapsed: 0 }),
  // The clock only runs inside the building. Clamp the frame step so a throttled background tab does not add a jump.
  tick: (delta) =>
    set((s) =>
      s.screen === 'playing' && s.phase === 'inside' ? { elapsed: s.elapsed + Math.min(delta, MAX_STEP) } : {},
    ),
}))
