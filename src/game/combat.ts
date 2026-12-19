import { PARAMS, emitNoise } from './perception'
import { creatures, playerPosition, type CreatureName } from './senses'
import { isLive, useGame } from './store'

// Knife combat (GAME.md): with the knife the guard has an attack button. The stab is faster than a creature's attack:
// a creature that gets close winds up for ATTACK_HIT_TIME before its blow lands, and a stab that connects within that
// window knocks it down, wounded, for STUN_TIME. A stab that hits nothing leaves the knife unusable for MISS_COOLDOWN.
// The knife never breaks (testing phase).
export const STAB_TIME = 0.35 // s, whole guard stab (the `stab` clip)
export const STAB_HIT_TIME = 0.15 // s into the stab when it connects
export const STAB_REACH = 1.9 // m from the guard
export const STAB_ARC = 0.35 // cos of the half-angle in front of the guard that the stab covers (~70 degrees)
export const AIM_ASSIST = 2.6 // m: at the start of a stab the guard turns to the nearest creature within this
export const MISS_COOLDOWN = 5 // s before the next stab after missing
export const STUN_TIME = 10 // s a stabbed creature stays down

export const ATTACK_START = 1.3 // m: a hunting creature this close stops and winds up its attack
export const ATTACK_HIT_TIME = 0.5 // s from the wind-up to the blow (frame 15 of the 0.8 s attack clips)
export const ATTACK_REACH = 1.7 // m: the blow lands if the guard is still this close

/** Guard facing (radians around Y, 0 = +z) and the running stab, updated by the player every frame. */
export const guard = { facing: 0 }
export const stab = {
  startedAt: -Infinity, // elapsed time of the current or last stab
  resolved: true, // whether the current stab already checked for a hit
  cooldownUntil: 0, // elapsed time when the next stab is allowed
}

/** Creatures knocked down, until the elapsed time given, and by whom. */
export const stunnedUntil: Partial<Record<CreatureName, number>> = {}
export const stunnedBy: Partial<Record<CreatureName, 'guardia' | 'aliado'>> = {}

export const isStunned = (name: CreatureName, now: number) => (stunnedUntil[name] ?? -Infinity) > now

/** The ally's blow (game/ally.ts): the same knock-down as the knife (GAME.md, «Aliados»). */
export function allyKnockDown(name: CreatureName, now: number) {
  stunnedUntil[name] = now + STUN_TIME
  stunnedBy[name] = 'aliado'
}

export function resetCombat() {
  stab.startedAt = -Infinity
  stab.resolved = true
  stab.cooldownUntil = 0
  for (const k of Object.keys(stunnedUntil)) delete stunnedUntil[k as CreatureName]
  for (const k of Object.keys(stunnedBy)) delete stunnedBy[k as CreatureName]
}

export function stabbing(now: number) {
  return now - stab.startedAt < STAB_TIME
}

export function canStab(now: number) {
  const s = useGame.getState()
  return isLive(s) && s.hasKnife && s.phase === 'inside' && s.hiddenIn === null && !stabbing(now) && now >= stab.cooldownUntil
}

/** Awake, standing creatures within `range` of the guard, nearest first. */
function nearby(range: number, now: number) {
  return (Object.entries(creatures) as [CreatureName, (typeof creatures)[CreatureName] & object][])
    .filter(([n, c]) => c.awake && !isStunned(n, now))
    .map(([n, c]) => ({ n, c, d: Math.hypot(c.x - playerPosition.x, c.z - playerPosition.z) }))
    .filter((e) => e.d < range)
    .sort((a, b) => a.d - b.d)
}

/** The attack button (or F key). Turns the guard toward the nearest creature in range. */
export function startStab() {
  const now = useGame.getState().elapsed
  if (!canStab(now)) return
  stab.startedAt = now
  stab.resolved = false
  const target = nearby(AIM_ASSIST, now)[0]
  if (target) guard.facing = Math.atan2(target.c.x - playerPosition.x, target.c.z - playerPosition.z)
  useGame.getState().setStab(now) // UI and animation follow the store
  emitNoise(playerPosition, PARAMS.noiseStab, 'estocada', now)
}

/** Called every frame by the player: resolves the hit at STAB_HIT_TIME. */
export function updateStab(now: number) {
  if (stab.resolved || now - stab.startedAt < STAB_HIT_TIME) return
  stab.resolved = true
  const fx = Math.sin(guard.facing)
  const fz = Math.cos(guard.facing)
  let hit = false
  for (const { n, c, d } of nearby(STAB_REACH, now)) {
    const dot = d < 0.3 ? 1 : ((c.x - playerPosition.x) * fx + (c.z - playerPosition.z) * fz) / d
    if (dot < STAB_ARC) continue
    stunnedUntil[n] = now + STUN_TIME
    stunnedBy[n] = 'guardia'
    hit = true
  }
  stab.cooldownUntil = hit ? stab.startedAt + STAB_TIME : now + MISS_COOLDOWN
  useGame.getState().setStabResult(hit, stab.cooldownUntil)
}
