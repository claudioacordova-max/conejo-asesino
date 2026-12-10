import { create } from 'zustand'
import { resetControls } from './controls'

// Screen state machine: title -> playing <-> paused -> gameover -> playing | title.
export type Screen = 'title' | 'playing' | 'paused' | 'gameover'

type GameState = {
  screen: Screen
  run: number // increments on every new run so the scene can reset positions
  elapsed: number // seconds survived
  start: () => void
  togglePause: () => void
  endGame: () => void
  toTitle: () => void
  tick: (delta: number) => void
}

const MAX_STEP = 0.1 // seconds

// Read in components with useGame(selector); outside React with useGame.getState().
export const useGame = create<GameState>()((set) => ({
  screen: 'title',
  run: 0,
  elapsed: 0,
  start: () => {
    resetControls()
    set((s) => ({ screen: 'playing', elapsed: 0, run: s.run + 1 }))
  },
  togglePause: () =>
    set((s) =>
      s.screen === 'playing' ? { screen: 'paused' } : s.screen === 'paused' ? { screen: 'playing' } : {},
    ),
  endGame: () => set({ screen: 'gameover' }),
  toTitle: () => set({ screen: 'title', elapsed: 0 }),
  // Clamp the frame step so a throttled background tab does not add a huge jump.
  tick: (delta) =>
    set((s) => (s.screen === 'playing' ? { elapsed: s.elapsed + Math.min(delta, MAX_STEP) } : {})),
}))
