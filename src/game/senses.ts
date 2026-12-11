import { HIDE_SPOTS, START, lineOfSight, type Point } from './level'
import { useGame } from './store'

// What the creatures can perceive, shared between the player, the creatures and the hiding button. Mutable module
// state updated every frame by the scene (no React rerenders).
//
// Hiding, first version (GAME.md): creatures always know where the guard is, unless the guard is hidden. One that
// sees the guard get in pulls them out; the others lose the trail, search near the hiding place and then roam. The
// bear checks wardrobes it walks past and the cat checks desks; the rabbit checks nothing.
export type CreatureName = 'conejo' | 'gato' | 'oso'

export const SEE_DISTANCE = 10 // m: a creature with a free line closer than this sees the guard
export const HIDE_RANGE = 1.1 // m from a hiding place's entry to be able to get in
export const UNHIDE_GRACE = 3 // s after coming out before the creatures that did not see it hunt the guard again
export const SEARCH_TIME = 8 // s a creature searches around the last place it knew of
export const CHECK_RADIUS = 3 // m: the bear and the cat check their kind of hiding place when this close

/** Player position on the ground. */
export const playerPosition: Point = { x: START.x, z: START.z }

/** Live creature positions and whether each is awake (hunting, searching or roaming). */
export const creatures: Partial<Record<CreatureName, Point & { awake: boolean }>> = {}

export function sees(c: Point, p: Point) {
  const d = Math.hypot(p.x - c.x, p.z - c.z)
  return d < SEE_DISTANCE && lineOfSight(c, p)
}

/** Awake creatures that see the player right now. */
export function watchers(): CreatureName[] {
  return (Object.entries(creatures) as [CreatureName, Point & { awake: boolean }][])
    .filter(([, c]) => c.awake && sees(c, playerPosition))
    .map(([n]) => n)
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
  if (s.hiddenIn !== null) s.unhide()
  else if (s.nearSpot !== null) s.hide(s.nearSpot, watchers())
}
