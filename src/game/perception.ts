import { pathCells } from './chase'
import { debugLog } from './debug'
import { CELL, lineOfSight, type Point } from './level'
import { LIGHT, guardLight, rangeForLight } from './light'
import type { Pace } from './pace'

// Creature perception (GAME.md, rules «Percepción» and «Sin ayudas en pantalla»). The creatures do not know where the
// guard is: they patrol, grow suspicious and walk to what they glimpse or hear, hunt while they see the guard and
// search around the last known point once they lose them.
//
//   Sight: a cone of PARAMS.coneDeg in front of the creature, up to a range (viewRangeFor, per creature and moment),
//   with a free line on the floor plan. Detection is gradual: a meter fills in fillNear s close up and fillFar s at
//   the edge of the range, and drains when the guard is out of view. Half full -> suspicion; full -> hunt.
//   Hearing: the guard's steps make noise by pace (stealth, walk, run); getting in or out of a hiding place and the
//   stab make one-off noises. Noise goes round walls: the distance is the grid path (BFS), not the straight line.
//   Hearing gives suspicion toward the sound, never a hunt.
//   Light (stage 14, light.ts): the range shrinks in the dark with the flashlight off (more when sneaking or still).
//   The beam gives the guard away: a creature that watches a spot the beam lights (in its cone, free line) for
//   LIGHT.beamNotice s, without seeing the guard, grows suspicious and walks to that spot.
//
// Pure module (no Three.js, no store): the creatures call perceive() every frame and the developer mode reads the
// brains. Numbers marked (diseñador) come from GAME.md; the rest are the agent's provisional choices.
export type CreatureName = 'conejo' | 'gato' | 'oso'

export type Mode =
  | 'sleep' // not awake yet
  | 'patrol' // does not know where the guard is: walks from room to room
  | 'suspect' // walks to a point it glimpsed or heard something at
  | 'hunt' // sees (or has just seen) the guard and runs at them
  | 'search' // lost the guard: walks around the last known point, then patrols again
  | 'reveal' // saw the guard hide, or found them in its kind of hiding place: goes and pulls them out
  | 'stun' // stabbed: down and wounded (game/combat.ts)

/** Live-tunable numbers (the developer mode edits this object). */
export const PARAMS = {
  viewRange: 12, // m, with light (diseñador); viewRangeFor shrinks it in the dark (light.ts, LIGHT)
  coneDeg: 110, // degrees, whole cone (diseñador)
  fillNear: 0.3, // s to fill the meter close up (diseñador)
  fillFar: 1, // s to fill it at the edge of the range (diseñador)
  nearDist: 2, // m: at or under this the meter fills in fillNear
  drainTime: 2, // s for a full meter to empty once the guard is out of view
  suspectAt: 0.5, // meter level that makes a creature suspicious (diseñador: half full)
  noiseStealth: 0, // m (diseñador)
  noiseWalk: 3, // m (diseñador)
  noiseRun: 8, // m (diseñador)
  noiseWardrobe: 5, // m: getting in or out of a wardrobe
  noiseDesk: 2, // m: crawling under or out of a desk
  noiseStab: 6, // m: a stab, hit or miss
  reached: 0.6, // m: close enough to a point being investigated
  searchTime: 8, // s looking around the last known point
  searchRadius: 3, // cells (Manhattan) around it
  creatureWalk: 1.5, // m/s while patrolling, investigating or searching
}
// The guard's paces and speeds live in pace.ts (PACE).

/**
 * How far a creature sees the guard right now: the full range when the guard stands in a lamp's light or has the
 * flashlight on, down to a few metres in the dark with it off (light.ts). The guard's light is the same for every
 * creature; the parameters stay so a later stage can vary it per creature.
 */
export function viewRangeFor(_name: CreatureName, _at: Point, _target: Point): number {
  return rangeForLight(guardLight.lit, guardNoise.pace, PARAMS.viewRange)
}

/** The last time the beam gave the guard away, for the developer mode. */
export const beamBetrayal = { last: null as null | { name: CreatureName; spot: Point; from: Point; at: number }, count: 0 }

// ---- Sight ---------------------------------------------------------------------------------------------------------

/** Whether a creature at `c` facing `facing` (radians around Y, 0 = +z) sees point `p` within `range`. */
export function canSee(c: Point, facing: number, p: Point, range: number): boolean {
  const dx = p.x - c.x
  const dz = p.z - c.z
  const d = Math.hypot(dx, dz)
  if (d >= range) return false
  if (d > 1e-3) {
    const cosHalf = Math.cos(((PARAMS.coneDeg / 2) * Math.PI) / 180)
    if ((dx * Math.sin(facing) + dz * Math.cos(facing)) / d < cosHalf) return false
  }
  return lineOfSight(c, p)
}

/** Seconds to fill the detection meter at distance d. */
export function fillTime(d: number, range: number): number {
  const span = Math.max(1e-3, range - PARAMS.nearDist)
  const k = Math.min(1, Math.max(0, (d - PARAMS.nearDist) / span))
  return PARAMS.fillNear + (PARAMS.fillFar - PARAMS.fillNear) * k
}

/** The meter after dt seconds, seeing the guard at distance d or not. */
export function stepMeter(meter: number, seen: boolean, d: number, range: number, dt: number): number {
  return seen ? Math.min(1, meter + dt / fillTime(d, range)) : Math.max(0, meter - dt / PARAMS.drainTime)
}

// ---- Hearing -------------------------------------------------------------------------------------------------------

// The pace itself is decided once per frame by paceFor (pace.ts) from the joystick push; here it only sets the noise.
export type { Pace }

export function footstepRadius(pace: Pace): number {
  return pace === 'correr' ? PARAMS.noiseRun : pace === 'caminar' ? PARAMS.noiseWalk : pace === 'sigilo' ? PARAMS.noiseStealth : 0
}

/**
 * How far a sound travels from `a` to `b`: the straight line when nothing solid is in between, otherwise the grid
 * path round the walls (BFS steps of CELL metres, minus one cell for where each end stands inside its cell).
 */
export function noiseDistance(a: Point, b: Point): number {
  const d = Math.hypot(b.x - a.x, b.z - a.z)
  if (lineOfSight(a, b)) return d
  return Math.max(d, (pathCells(a, b) - 1) * CELL)
}

/** Whether a creature at `c` hears a sound of `radius` made at `src`. */
export function hears(c: Point, src: Point, radius: number): boolean {
  if (radius <= 0) return false
  if (Math.hypot(src.x - c.x, src.z - c.z) > radius) return false // the path is never shorter
  return noiseDistance(c, src) <= radius
}

/**
 * The guard's gait this frame: the pace chosen by paceFor (pace.ts), the joystick push, the ground speed and the
 * footstep noise radius. The player updates it; the animation, the footstep sounds, the creatures' hearing and the
 * developer mode read it.
 */
export const guardNoise = { speed: 0, push: 0, pace: 'quieto' as Pace, radius: 0 }

export function updateGuardNoise(pace: Pace, speed: number, push: number) {
  guardNoise.pace = speed > 0 ? pace : 'quieto'
  guardNoise.speed = speed
  guardNoise.push = push
  guardNoise.radius = footstepRadius(guardNoise.pace)
}

/** One-off noises (hiding places, stabs). Each creature takes the ones newer than the last it checked. */
export type Noise = Point & { id: number; radius: number; at: number; kind: string }
export const noises: Noise[] = []
let nextNoise = 1

export function emitNoise(at: Point, radius: number, kind: string, now: number) {
  noises.push({ x: at.x, z: at.z, id: nextNoise++, radius, at: now, kind })
  if (noises.length > 8) noises.shift()
  debugLog(now, () => `ruido: ${kind} (${radius} m) en ${fmt(at)}`)
}

// ---- Brains --------------------------------------------------------------------------------------------------------

export type Brain = {
  mode: Mode
  meter: number // detection, 0..1
  sees: boolean // sees the guard this frame
  hearing: boolean // hears something this frame
  heard: (Point & { at: number }) | null // last sound heard and when
  lastKnown: Point | null // last point it saw or heard the guard at (hunt, suspicion, search centre)
  goal: Point | null // where it is walking right now
  searchUntil: number // elapsed time when the search ends
  windupAt: number | null // attack wind-up start (game/combat.ts)
  lastNoise: number // id of the last one-off noise checked
  speed: number // m/s it moves at
  facing: number // radians around Y
  viewRange: number // m, this frame
  beam: number // 0..1: how long it has watched a spot lit by the guard's beam (1 = LIGHT.beamNotice s)
  beamSees: boolean // sees a lit spot this frame
  // Pack coordination (stage 15, pack.ts): the role while the pack shares a sighting, where it sends the creature and
  // where it looks while it waits there; the zone it checks in a distributed search.
  role: Role | null
  roleGoal: Point | null // null for the hunter: it goes to lastKnown as before
  lookAt: Point | null
  searchZone: string | null
  x: number
  z: number
}

/**
 * Pack roles (GAME.md, rule «Coordinación»):
 *   cazadora     the one that sees the guard (or is closest to the last sighting): hunts as before
 *   cortadora    runs ahead to a crossing or doorway on the guard's likely way
 *   bloqueadora  guards another exit of the guard's room, then walks in after a while
 *   vigia        the bear, once the guard holds the key: watches the main door from the reception
 */
export type Role = 'cazadora' | 'cortadora' | 'bloqueadora' | 'vigia'

export const brains: Partial<Record<CreatureName, Brain>> = {}

export function newBrain(at: Point, facing: number): Brain {
  return {
    mode: 'sleep',
    meter: 0,
    sees: false,
    hearing: false,
    heard: null,
    lastKnown: null,
    goal: null,
    searchUntil: 0,
    windupAt: null,
    lastNoise: nextNoise - 1, // sounds from before it woke do not count
    speed: 0,
    facing,
    viewRange: PARAMS.viewRange,
    beam: 0,
    beamSees: false,
    role: null,
    roleGoal: null,
    lookAt: null,
    searchZone: null,
    x: at.x,
    z: at.z,
  }
}

export function resetPerception() {
  noises.length = 0
  beamBetrayal.last = null
  beamBetrayal.count = 0
  guardNoise.speed = 0
  guardNoise.push = 0
  guardNoise.pace = 'quieto'
  guardNoise.radius = 0
}

const fmt = (p: Point) => `(${p.x.toFixed(1)}, ${p.z.toFixed(1)})`
const copy = (p: Point): Point => ({ x: p.x, z: p.z })

/** Alert-mode changes, for the sound engine (src/audio): the creatures' voices. Nothing listens in node tests. */
export const modeHooks: {
  onChange: ((name: CreatureName, from: Mode, to: Mode, b: Brain, now: number) => void) | null
  quiet: boolean // set by the pack while it pulls creatures into a hunt: only the one that saw the guard shrieks
} = { onChange: null, quiet: false }

export function setMode(name: CreatureName, b: Brain, mode: Mode, now: number, why: string) {
  if (b.mode === mode) return
  const from = b.mode
  b.mode = mode
  b.goal = null
  b.windupAt = null
  debugLog(now, () => `${name}: ${why}`)
  modeHooks.onChange?.(name, from, mode, b, now)
}

/** Starts a search around `centre` for PARAMS.searchTime. */
export function startSearch(name: CreatureName, b: Brain, centre: Point, now: number, why: string) {
  b.lastKnown = copy(centre)
  b.searchUntil = now + PARAMS.searchTime
  setMode(name, b, 'search', now, why)
}

export type Senses = {
  pos: Point
  facing: number
  player: Point
  hidden: boolean // the guard is in a hiding place: not seen, no footsteps
  now: number
  dt: number
}

/**
 * One frame of perception for an awake, standing creature: updates what it sees and hears and the alert mode
 * (patrol, suspect, hunt, search). Hiding-place checks, stun and movement stay with the creature.
 */
export function perceive(name: CreatureName, b: Brain, s: Senses) {
  const { pos, player, now } = s
  b.x = pos.x
  b.z = pos.z
  b.facing = s.facing
  const range = viewRangeFor(name, pos, player)
  b.viewRange = range
  const d = Math.hypot(player.x - pos.x, player.z - pos.z)
  b.sees = !s.hidden && canSee(pos, s.facing, player, range)
  b.meter = stepMeter(b.meter, b.sees, d, range, s.dt)

  // Sounds: footsteps all the time, one-off noises once each.
  let sound: Point | null = null
  let fresh = false // a new sound, not the same steps it was already hearing
  if (!s.hidden && hears(pos, player, guardNoise.radius)) {
    sound = player
    fresh = !b.hearing
  }
  for (const n of noises) {
    if (n.id <= b.lastNoise) continue
    b.lastNoise = n.id
    if (hears(pos, n, n.radius)) {
      sound = n
      fresh = true
    }
  }
  b.hearing = sound !== null
  if (sound) b.heard = { x: sound.x, z: sound.z, at: now }

  // The beam: a lit spot it watches while not seeing the guard. Lit spots stand out, so it sees them at the full range.
  let beamSpot: Point | null = null
  b.beamSees = false
  const calm = b.mode === 'patrol' || b.mode === 'suspect' || b.mode === 'search'
  if (calm && !b.sees && !s.hidden) {
    for (const q of guardLight.samples) {
      if (canSee(pos, s.facing, q, PARAMS.viewRange)) {
        beamSpot = q
        break
      }
    }
    b.beamSees = beamSpot !== null
  }
  b.beam = b.beamSees ? Math.min(1, b.beam + s.dt / LIGHT.beamNotice) : Math.max(0, b.beam - s.dt / PARAMS.drainTime)

  if (b.mode === 'hunt') {
    // While it sees the guard it follows them; when it loses them it runs on to the last place and searches there.
    if (b.sees) b.lastKnown = copy(player)
    else if (sound) b.lastKnown = copy(sound) // it tracks a fleeing guard by ear
    // Cutters, blockers and the door watch go to their own posts; the pack ends their hunt (pack.ts).
    else if (b.role && b.role !== 'cazadora') return
    else if (b.lastKnown && Math.hypot(b.lastKnown.x - pos.x, b.lastKnown.z - pos.z) < PARAMS.reached)
      startSearch(name, b, b.lastKnown, now, 'perdió el rastro, busca')
    return
  }
  if (b.mode !== 'patrol' && b.mode !== 'suspect' && b.mode !== 'search') return

  if (b.meter >= 1) {
    b.lastKnown = copy(player)
    setMode(name, b, 'hunt', now, `te detectó en ${fmt(player)}`)
    return
  }
  if (b.sees && b.meter >= PARAMS.suspectAt) {
    b.lastKnown = copy(player)
    setMode(name, b, 'suspect', now, `te entrevió en ${fmt(player)}, sospecha`)
    return
  }
  if (sound) {
    b.lastKnown = copy(sound)
    if (fresh) debugLog(now, () => `${name} oyó ruido en ${fmt(sound)}`)
    setMode(name, b, 'suspect', now, 'sospecha, va a investigar')
    return
  }
  if (beamSpot && b.beam >= 1) {
    // Agent's choice (provisional): it walks to the lit spot, not to the guard. The spot lies ahead of the guard, so
    // it comes their way, but switching the light off and slipping aside still works. It keeps following the spot
    // while it watches it (the meter stays full).
    const first = b.mode !== 'suspect' || !beamBetrayal.last || beamBetrayal.last.name !== name || now - beamBetrayal.last.at > 2
    b.lastKnown = copy(beamSpot)
    beamBetrayal.last = { name, spot: copy(beamSpot), from: copy(player), at: now }
    if (first) {
      beamBetrayal.count++
      debugLog(now, () => `${name}: el haz te delató (mancha en ${fmt(beamSpot)})`)
    }
    setMode(name, b, 'suspect', now, 'vio la luz de la linterna, sospecha')
    return
  }
  if (b.mode === 'suspect' && b.lastKnown && Math.hypot(b.lastKnown.x - pos.x, b.lastKnown.z - pos.z) < PARAMS.reached)
    startSearch(name, b, b.lastKnown, now, 'llegó al punto, revisa alrededor')
  else if (b.mode === 'search' && now > b.searchUntil) setMode(name, b, 'patrol', now, 'no encontró nada, patrulla')
}
