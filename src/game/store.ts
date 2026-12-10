import { create } from 'zustand'
import { resetControls } from './controls'

// Screen state machine: title -> playing <-> paused -> gameover -> playing | title.
export type Screen = 'title' | 'playing' | 'paused' | 'gameover'
// Within a run: the player starts on the street and the game proper begins once inside the building.
export type Phase = 'street' | 'inside'
// How the run ended: walked out with the key, or caught by a creature.
export type Outcome = 'won' | 'caught' | null

const CAUGHT_DELAY = 1.6 // s between being caught and the game over screen (attack + caught animations)

type GameState = {
  screen: Screen
  phase: Phase
  run: number // increments on every new run so the scene can reset positions
  elapsed: number // seconds survived inside the building
  hasKey: boolean
  outcome: Outcome
  caughtBy: string | null
  start: () => void
  enterBuilding: () => void
  pickKey: () => void
  win: () => void
  caught: (by: string) => void
  togglePause: () => void
  endGame: () => void
  toTitle: () => void
  tick: (delta: number) => void
}

const MAX_STEP = 0.1 // seconds
const freshRun = { phase: 'street' as Phase, elapsed: 0, hasKey: false, outcome: null as Outcome, caughtBy: null }
let caughtTimer: ReturnType<typeof setTimeout> | undefined

/** The main door blocks the way once the player is inside, until they hold the key. */
export function entranceClosed(s: { phase: Phase; hasKey: boolean }) {
  return s.phase === 'inside' && !s.hasKey
}

/** Movement and creatures run only while playing and before the run is decided. */
export function isLive(s: { screen: Screen; outcome: Outcome }) {
  return s.screen === 'playing' && s.outcome === null
}

// Read in components with useGame(selector); outside React with useGame.getState().
export const useGame = create<GameState>()((set, get) => ({
  screen: 'title',
  run: 0,
  ...freshRun,
  start: () => {
    clearTimeout(caughtTimer)
    resetControls()
    set((s) => ({ screen: 'playing', ...freshRun, run: s.run + 1 }))
  },
  enterBuilding: () => set((s) => (isLive(s) && s.phase === 'street' ? { phase: 'inside' } : {})),
  pickKey: () => set((s) => (isLive(s) && !s.hasKey ? { hasKey: true } : {})),
  win: () => set((s) => (isLive(s) && s.hasKey ? { outcome: 'won', screen: 'gameover' } : {})),
  caught: (by) => {
    if (!isLive(get())) return
    set({ outcome: 'caught', caughtBy: by })
    clearTimeout(caughtTimer)
    caughtTimer = setTimeout(() => {
      if (get().outcome === 'caught') set({ screen: 'gameover' })
    }, CAUGHT_DELAY * 1000)
  },
  togglePause: () =>
    set((s) =>
      s.outcome !== null
        ? {}
        : s.screen === 'playing'
          ? { screen: 'paused' }
          : s.screen === 'paused'
            ? { screen: 'playing' }
            : {},
    ),
  endGame: () => set({ screen: 'gameover' }),
  toTitle: () => {
    clearTimeout(caughtTimer)
    set({ screen: 'title', ...freshRun })
  },
  // The clock only runs inside the building. Clamp the frame step so a throttled background tab does not add a jump.
  tick: (delta) =>
    set((s) => (isLive(s) && s.phase === 'inside' ? { elapsed: s.elapsed + Math.min(delta, MAX_STEP) } : {})),
}))
