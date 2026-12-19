import { create } from 'zustand'
import { resetAlly } from './ally'
import { pickBattery, stepBattery, toggleLight } from './battery'
import { resetCombat } from './combat'
import { resetControls } from './controls'
import { devEnabled } from './debug'
import { resetEnding } from './ending'
import { drawAlly, drawItems, type AllyKind, type AllyRoom } from './items'
import { ITEM_SPOTS, KEY_SPOTS } from './level'
import { resetLight } from './light'
import { resetPack } from './pack'
import { resetPerception } from './perception'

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
  keySpot: number // index in KEY_SPOTS (and ITEM_SPOTS), drawn at the start of every run
  knifeSpot: number // another index in KEY_SPOTS: where the knife lies this run
  cellSpots: number[] // indices in ITEM_SPOTS: where this run's batteries lie (never the key's or the knife's)
  cellsTaken: number[] // the ones already picked up
  allyKind: AllyKind // this run's ally (game/items.ts drawAlly; its live state is in game/ally.ts)
  allyRoom: AllyRoom
  battery: number // flashlight charge, 0..1 (one battery = BATTERY.seconds of light; game/battery.ts)
  spareCells: number // spare batteries carried
  allyGave: boolean // the ally gave the guard its battery this run (game/ally.ts gift)
  hasKnife: boolean
  stabAt: number // elapsed time the last stab started (drives the guard animation)
  stabHit: boolean | null // result of the last stab, once resolved
  stabCooldownUntil: number // elapsed time when the attack button is ready again
  hiddenIn: number | null // index in HIDE_SPOTS while hidden
  seenBy: string[] // creatures that saw the guard get into the current hiding place
  unhiddenAt: number // elapsed time when the guard last came out
  revealedSpot: number | null // hiding place the guard was pulled out of
  nearSpot: number | null // hiding place within reach (drives the action button)
  flashlightOn: boolean // starts on every run; goes off on its own when the battery runs out
  toggleFlashlight: () => void
  pickCell: (spot: number) => void
  giftCell: () => void
  hide: (spot: number, seenBy: string[]) => void
  unhide: () => void
  forgetSeen: (by: string) => void
  setNear: (spot: number | null) => void
  start: () => void
  enterBuilding: () => void
  pickKey: () => void
  pickKnife: () => void
  setStab: (at: number) => void
  setStabResult: (hit: boolean, cooldownUntil: number) => void
  win: () => void
  caught: (by: string) => void
  togglePause: () => void
  endGame: () => void
  toTitle: () => void
  tick: (delta: number) => void
}

const MAX_STEP = 0.1 // seconds
const freshRun = {
  phase: 'street' as Phase,
  elapsed: 0,
  hasKey: false,
  outcome: null as Outcome,
  caughtBy: null,
  hiddenIn: null,
  seenBy: [],
  unhiddenAt: -Infinity,
  revealedSpot: null,
  nearSpot: null,
  hasKnife: false,
  stabAt: -Infinity,
  stabHit: null as boolean | null,
  stabCooldownUntil: 0,
  flashlightOn: true,
  battery: 1, // the guard starts with one battery in (diseñador)
  spareCells: 0,
  cellsTaken: [] as number[],
  allyGave: false,
}
/** Key and knife on two different tables and 2 or 3 batteries elsewhere, drawn anew every run (game/items.ts). */
const drawSpots = () => drawItems(KEY_SPOTS.length, ITEM_SPOTS.length)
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
  keySpot: 0,
  knifeSpot: 1,
  cellSpots: [],
  allyKind: 'zorro',
  allyRoom: 'A1',
  ...freshRun,
  start: () => {
    clearTimeout(caughtTimer)
    resetControls()
    resetCombat()
    resetPerception()
    resetPack()
    resetLight()
    resetEnding()
    const ally = drawAlly()
    resetAlly(ally.allyKind, ally.allyRoom)
    set((s) => ({ screen: 'playing', ...freshRun, ...drawSpots(), ...ally, run: s.run + 1 }))
  },
  enterBuilding: () => set((s) => (isLive(s) && s.phase === 'street' ? { phase: 'inside' } : {})),
  pickKey: () => set((s) => (isLive(s) && !s.hasKey ? { hasKey: true } : {})),
  pickKnife: () => set((s) => (isLive(s) && !s.hasKnife ? { hasKnife: true } : {})),
  setStab: (at) => set({ stabAt: at, stabHit: null }),
  setStabResult: (hit, cooldownUntil) => set({ stabHit: hit, stabCooldownUntil: cooldownUntil }),
  win: () => set((s) => (isLive(s) && s.hasKey ? { outcome: 'won', screen: 'gameover' } : {})),
  caught: (by) => {
    if (!isLive(get())) return
    set((s) => ({ outcome: 'caught', caughtBy: by, revealedSpot: s.hiddenIn, hiddenIn: null }))
    clearTimeout(caughtTimer)
    caughtTimer = setTimeout(() => {
      if (get().outcome === 'caught') set({ screen: 'gameover' })
    }, CAUGHT_DELAY * 1000)
  },
  hide: (spot, seenBy) =>
    set((s) => (isLive(s) && s.phase === 'inside' && s.hiddenIn === null ? { hiddenIn: spot, seenBy } : {})),
  unhide: () => set((s) => (isLive(s) && s.hiddenIn !== null ? { hiddenIn: null, seenBy: [], unhiddenAt: s.elapsed } : {})),
  // A creature knocked down loses what it saw: getting up, it does not go back to pull the guard out.
  forgetSeen: (by) => set((s) => (s.seenBy.includes(by) ? { seenBy: s.seenBy.filter((n) => n !== by) } : {})),
  toggleFlashlight: () =>
    set((s) => {
      if (!isLive(s)) return {}
      const c = toggleLight({ battery: s.battery, spare: s.spareCells, on: s.flashlightOn })
      return { flashlightOn: c.on, battery: c.battery, spareCells: c.spare }
    }),
  pickCell: (spot) =>
    set((s) => {
      if (!isLive(s) || !s.cellSpots.includes(spot) || s.cellsTaken.includes(spot)) return {}
      const c = pickBattery({ battery: s.battery, spare: s.spareCells, on: s.flashlightOn })
      return { battery: c.battery, spareCells: c.spare, cellsTaken: [...s.cellsTaken, spot] }
    }),
  // The ally's battery (stage 19): counts like a battery picked up.
  giftCell: () =>
    set((s) => {
      if (!isLive(s) || s.allyGave) return {}
      const c = pickBattery({ battery: s.battery, spare: s.spareCells, on: s.flashlightOn })
      return { battery: c.battery, spareCells: c.spare, allyGave: true }
    }),
  setNear: (nearSpot) => set((s) => (s.nearSpot === nearSpot ? {} : { nearSpot })),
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
  // Back to the title: a new scene too (run + 1), so nothing of the ending stays on screen (guard, camera, creatures).
  toTitle: () => {
    clearTimeout(caughtTimer)
    resetEnding()
    set((s) => ({ screen: 'title', ...freshRun, run: s.run + 1 }))
  },
  // The clock only runs inside the building. Clamp the frame step so a throttled background tab does not add a jump.
  // The battery drains on the same clock: only inside, only while playing, only with the flashlight on.
  tick: (delta) =>
    set((s) => {
      if (!isLive(s) || s.phase !== 'inside') return {}
      const dt = Math.min(delta, MAX_STEP)
      if (!s.flashlightOn) return { elapsed: s.elapsed + dt }
      const c = stepBattery({ battery: s.battery, spare: s.spareCells, on: true }, dt)
      return { elapsed: s.elapsed + dt, battery: c.battery, flashlightOn: c.on }
    }),
}))

// Dev server or ?dev: the browser console can read and drive the game state when testing.
if (import.meta.env.DEV || devEnabled) (window as unknown as { __game?: typeof useGame }).__game = useGame
