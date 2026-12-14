// The guard's three paces (GAME.md, rule «Guardia»: stealth, walk and run by how far the joystick is pushed).
// Single source of truth: the player picks the pace here once per frame; movement speed, the animation, the
// footstep noise the creatures hear (perception.ts) and the footstep sounds (audio/) all read that pace.
// Pure module (no imports), tested with node.

export type Pace = 'quieto' | 'sigilo' | 'caminar' | 'correr'

/** Live-tunable (the developer mode edits this object). Speeds from GAME.md; push thresholds are provisional. */
export const PACE = {
  sneakSpeed: 1.5, // m/s, top sneaking speed (diseñador)
  walkSpeed: 3, // m/s, top walking speed (diseñador)
  runSpeed: 4, // m/s (diseñador)
  pushMin: 0.15, // joystick push (0..1) under this: standing still
  pushWalk: 0.5, // from here: walking
  pushRun: 0.9, // from here: running (full push)
  hysteresis: 0.05, // a pace changes only this far past a threshold, so the thumb does not flicker between paces
  sneakFloor: 0.45, // share of sneakSpeed at the lowest sneaking push
  walkFloor: 0.65, // share of walkSpeed at the lowest walking push
}

const ORDER: Pace[] = ['quieto', 'sigilo', 'caminar', 'correr']

/** A pace forced by the keyboard while a movement key is held (Shift: run, C: sneak, otherwise walk). */
export type HeldPace = Exclude<Pace, 'quieto'> | null

/**
 * The pace for a joystick push (0..1), given last frame's pace. Moving up a pace needs the push to pass the threshold
 * by PACE.hysteresis; moving down needs it to drop that far below. With a held key the keyboard decides.
 */
export function paceFor(push: number, prev: Pace, held: HeldPace = null): Pace {
  if (held) return push > PACE.pushMin ? held : 'quieto'
  const t = [PACE.pushMin, PACE.pushWalk, PACE.pushRun]
  const h = PACE.hysteresis
  let i = ORDER.indexOf(prev)
  while (i < 3 && push > t[i] + h) i++
  while (i > 0 && push < t[i - 1] - h) i--
  return ORDER[i]
}

const clamp01 = (x: number) => Math.min(1, Math.max(0, x))

/** Ground speed (m/s) for a pace and push: within a pace the speed still grows a little with the push. */
export function speedFor(pace: Pace, push: number, held: HeldPace = null): number {
  if (pace === 'quieto') return 0
  if (pace === 'correr') return PACE.runSpeed
  if (held) return pace === 'sigilo' ? PACE.sneakSpeed : PACE.walkSpeed
  if (pace === 'sigilo') {
    const k = clamp01((push - PACE.pushMin) / (PACE.pushWalk - PACE.pushMin))
    return PACE.sneakSpeed * (PACE.sneakFloor + (1 - PACE.sneakFloor) * k)
  }
  const k = clamp01((push - PACE.pushWalk) / (PACE.pushRun - PACE.pushWalk))
  return PACE.walkSpeed * (PACE.walkFloor + (1 - PACE.walkFloor) * k)
}
