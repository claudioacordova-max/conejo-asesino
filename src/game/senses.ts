import { HIDE_SPOTS, START, type Point } from './level'
import { PARAMS, brains, emitNoise, type CreatureName } from './perception'
import { useGame } from './store'

// Shared positions and the hiding places, between the player, the creatures and the hiding button. Mutable module
// state updated every frame by the scene (no React rerenders). What each creature sees and hears is in perception.ts.
//
// Hiding: a creature that sees the guard get in pulls them out; the others lose the trail and search around the last
// place they knew of. Getting in or out makes noise (a wardrobe more than a desk). The bear checks wardrobes it walks
// past and the cat checks desks; the rabbit checks nothing.
export type { CreatureName }

export const HIDE_RANGE = 1.1 // m from a hiding place's entry to be able to get in
export const CHECK_RADIUS = 3 // m: the bear and the cat check their kind of hiding place when this close

/** Player position on the ground. */
export const playerPosition: Point = { x: START.x, z: START.z }

/** Live creature positions and whether each is awake and standing. */
export const creatures: Partial<Record<CreatureName, Point & { awake: boolean }>> = {}

/**
 * Awake creatures that see the guard right now and have noticed them (hunting, or the detection meter at least half
 * full): the ones that see the guard get into a hiding place. A mere glimpse at the edge of the cone does not count.
 */
export function watchers(): CreatureName[] {
  return (Object.keys(brains) as CreatureName[]).filter((n) => {
    const b = brains[n]
    return creatures[n]?.awake && b?.sees && (b.mode === 'hunt' || b.meter >= PARAMS.suspectAt)
  })
}

/** The hiding place within reach of the player, if any. */
export function nearestHideSpot(): number | null {
  let best: number | null = null
  let bestD = HIDE_RANGE
  HIDE_SPOTS.forEach((s, i) => {
    const d = Math.hypot(s.entry.x - playerPosition.x, s.entry.z - playerPosition.z)
    if (d < bestD) {
      bestD = d
      best = i
    }
  })
  return best
}

/** The hide / come-out action (button or E key). */
export function toggleHide() {
  const s = useGame.getState()
  const spot = HIDE_SPOTS[s.hiddenIn ?? s.nearSpot ?? -1]
  if (!spot) return
  const radius = spot.kind === 'armario' ? PARAMS.noiseWardrobe : PARAMS.noiseDesk
  if (s.hiddenIn !== null) {
    s.unhide()
    emitNoise(spot.entry, radius, `sale ${spot.kind === 'armario' ? 'del armario' : 'del escritorio'}`, s.elapsed)
  } else {
    s.hide(s.nearSpot!, watchers())
    if (useGame.getState().hiddenIn !== null)
      emitNoise(spot.entry, radius, `entra ${spot.kind === 'armario' ? 'al armario' : 'al escritorio'}`, s.elapsed)
  }
}
