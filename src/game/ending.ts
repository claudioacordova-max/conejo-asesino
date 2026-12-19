import {
  ENTRANCE,
  ENTRANCE_TOP,
  FACADE_H,
  LINTEL_Y,
  WALL_H,
  cameraBlocked,
  cellAt,
  isInteriorChar,
  isSolidChar,
  lineOfSight,
  worldToCell,
  type Point,
} from './level'
import type { CreatureName } from './perception'

// The endings (GAME.md, «Final de victoria» and «Final de derrota»; stage 20). Pure module (no Three.js, no store),
// tested in node: phases, times, camera paths and the scripted poses. The scene (src/scene/Ending.tsx) advances the
// clock and applies what this says; Player, Creature, Ally, Level, Lamps and World read it.
//
// Victory (about 8 s, then the dance until the player chooses):
//   carrera   0–1.4    low camera on the street: the guard runs out toward it; the creatures come running behind
//   portazo   1.4–2.4  the main door slams shut in their faces; their red eyes stay glowing behind its glass
//   cruce     2.4–4.4  the guard crosses the street, stops and looks back; knocks on the door that fade
//   edificio  4.4–6.4  the camera rises and shows the building at night; «ESCAPASTE» appears
//   intro     6.4–8.4  dance_intro (60 frames at 30 fps, once); the funk starts (one bar of pick-up)
//   baile     8.4–     dance (240 frames, 8 s, loop, 120 bpm); the camera orbits slowly, close-up on beats 13–16
//   A tap or key during the cinematic jumps straight to the dance's frame 0 (t = danceStart).
// Defeat:
//   golpe     0–1.6    the blow and `caught`, the camera a little closer to the creature
//   subida    1.6–7.6  the camera rises slowly to an almost top-down view; the ceiling and its lamps go once crossed
//   arriba    7.6–     the room from above: the guard on the floor, the flashlight blinking, the creatures patrolling

export type EndKind = 'victoria' | 'derrota'
export type VictoryPhase = 'carrera' | 'portazo' | 'cruce' | 'edificio' | 'intro' | 'baile'
export type DefeatPhase = 'golpe' | 'subida' | 'arriba'
export type P3 = { x: number; y: number; z: number }

export const VICTORY = {
  slam: 1.4, // the door starts to slam
  slamTime: 0.18, // s for the leaves to shut
  cross: 2.4,
  stop: 3.4, // the guard stops in the road
  lookBack: 3.5,
  building: 4.4,
  title: 5.0, // «ESCAPASTE» appears
  intro: 6.4, // dance_intro and the music start
  dance: 8.4, // dance frame 0
  skipHint: 1.0, // «Toca para saltar» after this
  eyes: 1.75, // the eyes behind the door glass light up
  knocks: [
    [2.55, 1],
    [2.85, 0.9],
    [3.3, 0.7],
    [3.6, 0.55],
    [4.05, 0.35],
    [4.5, 0.2],
  ] as [number, number][], // time, loudness: knocks on the door that fade
  panelIn: 0.6, // s for the side panel to slide in once the dance starts
}

/** The dance clips (art-source/guardia/build_guardia.py) and the music share one beat. */
export const DANCE = {
  fps: 30,
  introFrames: 60,
  frames: 240, // 8 s loop
  bpm: 120,
  accentFrames: 15, // an accent every beat
  loopBeats: 16,
}
export const BEAT = 60 / DANCE.bpm // 0.5 s
export const DANCE_LOOP = DANCE.frames / DANCE.fps // 8 s
export const INTRO_TIME = DANCE.introFrames / DANCE.fps // 2 s

/** Where the guard dances: the middle of the road, room around for the camera's orbit. */
export const DANCE_SPOT: Point = { x: 0, z: 9.5 }
/**
 * The facade window where the ally says goodbye (if it helped): left of the entrance, above the ground floor. The ally
 * stands just in front of the facade, behind a sill that hides its legs, against a dim warm glow.
 */
export const WINDOW = { x: -7, sill: 4.3, top: 5.6, z: 0.28, scale: 0.85 }
/** Where the guard runs, at its top speed. */
const RUN_SPEED = 4

export const DEFEAT = {
  hold: 1.6, // the blow and caught
  rise: 6, // s rising
  buttons: 2.0, // the buttons appear this long after being caught (diseñador)
  height: 10.5, // m: the top view
  fallStart: 1.7,
  fallTime: 0.45,
  fallAngle: 1.45, // rad: the body tilts back onto the floor (caught ends crouched, not lying)
  push: 0.22, // share of the way toward the creature the camera moves during the blow
  ceilingAt: 2.2, // m: the ceiling and the hanging lamps hide once the camera rises past this
  xzShare: 0.3, // the camera reaches the point above the guard after this share of the rise, while still low
}

// ---- State -------------------------------------------------------------------------------------------------------

export type DefeatPlan = {
  cam0: P3 // where the camera was when the guard was caught
  look0: P3 // what it looked at
  cam1: P3 // a little closer to the creature, at the end of the blow
  look1: P3
  top: P3 // the top view
  topLook: P3
}

export const ending = {
  kind: null as EndKind | null,
  t: 0, // s since the ending started (the music's clock drives it during the dance)
  serial: 0, // changes on every start, skip and reset: the scene restarts clips then
  skipped: false,
  guard0: { x: 0, z: 0 } as Point, // where the guard walked out
  caughtBy: null as CreatureName | null,
  guard: { x: 0, z: 0 } as Point, // where the guard was caught
  plan: null as DefeatPlan | null,
  reduced: false, // prefers-reduced-motion: almost fixed camera, no light pulses
  musicFrom: null as number | null, // the music's own position when it drives the clock (developer mode)
}

/**
 * What the scene changes during an ending, written by src/scene/Ending.tsx every frame and read by World, Level, Lamps
 * and Player. Only intensities, visibility and numbers: no light is created or removed (no shader recompiles).
 */
export const endingFx = {
  hideCeiling: false, // the ceiling and the hanging lamps (defeat, once the camera rises past them)
  fog: null as { near: number; far: number } | null, // null = the game's own fog
  street: false, // street lighting (moon, sky) though the run's phase is «inside»
  sky: null as number | null, // hemisphere intensity override
  lampPulse: 1, // multiplies the lamps (the dance's beat)
  flashlight: null as number | null, // beam intensity factor override (dance: on whatever the battery; defeat: blinking)
  beamCone: 0, // opacity of the visible beam cone (the dance's sweep)
}

function resetFx() {
  endingFx.hideCeiling = false
  endingFx.fog = null
  endingFx.street = false
  endingFx.sky = null
  endingFx.lampPulse = 1
  endingFx.flashlight = null
  endingFx.beamCone = 0
}

export function resetEnding() {
  resetFx()
  ending.kind = null
  ending.t = 0
  ending.serial++
  ending.skipped = false
  ending.caughtBy = null
  ending.plan = null
  ending.musicFrom = null
}

export function startVictory(guard: Point) {
  resetEnding()
  ending.kind = 'victoria'
  ending.guard0 = { x: guard.x, z: guard.z }
}

/** Straight to the dance (developer mode, or a skip right after starting). */
export function startDance(guard: Point = { x: 0, z: 0.6 }) {
  startVictory(guard)
  skipVictory()
}

export function startDefeat(by: CreatureName, guard: Point, creature: Point, cam0: P3) {
  resetEnding()
  ending.kind = 'derrota'
  ending.caughtBy = by
  ending.guard = { x: guard.x, z: guard.z }
  ending.plan = planDefeat(cam0, guard, creature)
}

/** A tap or a key during the victory cinematic: straight to the dance's frame 0. False if there is nothing to skip. */
export function skipVictory(): boolean {
  if (ending.kind !== 'victoria' || ending.t >= VICTORY.dance) return false
  ending.t = VICTORY.dance
  ending.skipped = true
  ending.serial++
  return true
}

/**
 * Advances the ending's clock. During the intro and the dance the music's position (s since the intro started, from
 * the AudioContext clock) drives it when there is one; otherwise (muted, suspended, no audio yet) the render clock does.
 */
export function advanceEnding(dt: number, musicPos: number | null) {
  if (!ending.kind) return
  ending.musicFrom = musicPos
  if (ending.kind === 'victoria' && musicPos !== null && ending.t >= VICTORY.intro) ending.t = VICTORY.intro + musicPos
  else ending.t += Math.min(Math.max(dt, 0), 0.1)
}

// ---- Phases ------------------------------------------------------------------------------------------------------

export function victoryPhase(t: number): VictoryPhase {
  if (t < VICTORY.slam) return 'carrera'
  if (t < VICTORY.cross) return 'portazo'
  if (t < VICTORY.building) return 'cruce'
  if (t < VICTORY.intro) return 'edificio'
  if (t < VICTORY.dance) return 'intro'
  return 'baile'
}

export function defeatPhase(t: number): DefeatPhase {
  if (t < DEFEAT.hold) return 'golpe'
  if (t < DEFEAT.hold + DEFEAT.rise) return 'subida'
  return 'arriba'
}

export const PHASE_LABEL: Record<VictoryPhase | DefeatPhase, string> = {
  carrera: 'sale corriendo',
  portazo: 'portazo',
  cruce: 'cruza la calle',
  edificio: 'el edificio',
  intro: 'entrada del baile',
  baile: 'baile',
  golpe: 'el golpe',
  subida: 'la cámara sube',
  arriba: 'vista desde arriba',
}

export function phaseNow(): VictoryPhase | DefeatPhase | null {
  if (ending.kind === 'victoria') return victoryPhase(ending.t)
  if (ending.kind === 'derrota') return defeatPhase(ending.t)
  return null
}

/** What the interface shows at time t. */
export function uiFlags(kind: EndKind, t: number) {
  if (kind === 'victoria')
    return {
      cinematic: t < VICTORY.dance, // letterbox bars, skippable
      skipHint: t >= VICTORY.skipHint && t < VICTORY.dance,
      title: t >= VICTORY.title && t < VICTORY.dance, // the big «ESCAPASTE»
      panel: t >= VICTORY.dance,
      buttons: t >= VICTORY.dance,
    }
  return { cinematic: false, skipHint: false, title: false, panel: t >= DEFEAT.hold, buttons: t >= DEFEAT.buttons }
}

// ---- Easing ------------------------------------------------------------------------------------------------------

export const clamp01 = (v: number) => Math.min(1, Math.max(0, v))
export const smooth = (v: number) => {
  const u = clamp01(v)
  return u * u * (3 - 2 * u)
}
const cubicInOut = (v: number) => {
  const u = clamp01(v)
  return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2
}
const lerp = (a: number, b: number, k: number) => a + (b - a) * k
const lerp3 = (a: P3, b: P3, k: number): P3 => ({ x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), z: lerp(a.z, b.z, k) })
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))

// ---- Music and beat ------------------------------------------------------------------------------------------------

/** Seconds into the dance loop's beat grid (0 at the dance's frame 0), or null before the dance. */
export function danceTime(t: number): number | null {
  return t >= VICTORY.dance ? t - VICTORY.dance : null
}

/**
 * The beat at time t: which beat of the 16-beat loop, how far into it (0..1) and a pulse that jumps to 1 on the beat
 * and decays (lamps, eyes, the ally). From the intro on (the pick-up bar is on the same grid).
 */
export function beatAt(t: number) {
  if (t < VICTORY.intro) return { beat: -1, phase: 0, pulse: 0 }
  const p = t - VICTORY.dance // negative during the pick-up bar
  const beats = p / BEAT
  const beat = ((Math.floor(beats) % DANCE.loopBeats) + DANCE.loopBeats) % DANCE.loopBeats
  const phase = beats - Math.floor(beats)
  return { beat, phase, pulse: Math.exp(-phase * 5) }
}

/** The guard's dance clip and its time at t. */
export function danceClip(t: number): { clip: 'dance_intro' | 'dance'; time: number } | null {
  if (t < VICTORY.intro) return null
  if (t < VICTORY.dance) return { clip: 'dance_intro', time: Math.min(t - VICTORY.intro, INTRO_TIME - 1e-3) }
  return { clip: 'dance', time: (t - VICTORY.dance) % DANCE_LOOP }
}

// ---- Victory: the guard, the creatures, the door ------------------------------------------------------------------

export type Pose = { x: number; z: number; facing: number; clip: string; speed: number }

function guardRoute(t: number, g0: Point): Point {
  const x = lerp(g0.x, DANCE_SPOT.x, smooth(t / VICTORY.stop))
  const z1 = g0.z + RUN_SPEED * VICTORY.slam
  if (t <= VICTORY.slam) return { x, z: g0.z + RUN_SPEED * Math.max(0, t) }
  if (t >= VICTORY.stop) return { x: DANCE_SPOT.x, z: DANCE_SPOT.z }
  // Slowing to a stop: a Hermite curve that leaves at running speed and arrives at rest, never overshooting.
  const T = VICTORY.stop - VICTORY.slam
  const d = DANCE_SPOT.z - z1
  const m0 = Math.min(RUN_SPEED * T, Math.max(0, 3 * d))
  const u = (t - VICTORY.slam) / T
  const h00 = 2 * u ** 3 - 3 * u ** 2 + 1
  const h10 = u ** 3 - 2 * u ** 2 + u
  const h01 = -2 * u ** 3 + 3 * u ** 2
  return { x, z: h00 * z1 + h10 * m0 + h01 * DANCE_SPOT.z }
}

/** The guard during the victory: runs out, crosses, stops, looks back at the building, turns to the camera, dances. */
export function guardVictory(t: number, g0: Point = ending.guard0): Pose {
  if (t >= VICTORY.intro) {
    const clip = t >= VICTORY.dance ? 'dance' : 'dance_intro'
    return { x: DANCE_SPOT.x, z: DANCE_SPOT.z, facing: 0, clip, speed: 0 }
  }
  const p = guardRoute(t, g0)
  const q = guardRoute(t + 0.02, g0)
  const speed = Math.hypot(q.x - p.x, q.z - p.z) / 0.02
  let facing = speed > 0.2 ? Math.atan2(q.x - p.x, q.z - p.z) : 0
  // Looks back at the building (yaw π = north), then turns to face the street before the dance.
  if (t >= VICTORY.lookBack) {
    const back = smooth((t - VICTORY.lookBack) / 0.5)
    const front = smooth((t - (VICTORY.intro - 0.7)) / 0.6)
    facing = lerp(0, Math.PI, back * (1 - front))
  }
  const clip = speed > 2.5 ? 'run' : speed > 0.4 ? 'walk' : 'idle'
  return { x: p.x, z: p.z, facing: wrap(facing), clip, speed }
}

/** The creatures, put on stage wherever they were: they run up the reception to the door, which shuts on them. */
export const STAGE: Record<CreatureName, { from: Point; to: Point; arrive: number }> = {
  conejo: { from: { x: -1, z: -8.5 }, to: { x: -0.9, z: -2.9 }, arrive: 1.45 },
  gato: { from: { x: 1.3, z: -9.5 }, to: { x: 0.9, z: -3.0 }, arrive: 1.55 },
  oso: { from: { x: 0, z: -11 }, to: { x: 0, z: -3.9 }, arrive: 1.65 },
}

export function creatureVictory(name: CreatureName, t: number): Pose {
  const s = STAGE[name]
  const u = clamp01(t / s.arrive)
  if (u >= 1) return { x: s.to.x, z: s.to.z, facing: 0, clip: 'idle', speed: 0 }
  const speed = Math.hypot(s.to.x - s.from.x, s.to.z - s.from.z) / s.arrive
  return { x: lerp(s.from.x, s.to.x, u), z: lerp(s.from.z, s.to.z, u), facing: 0, clip: 'run', speed }
}

/** The main door's leaves (0 = shut, π/2 = open): open until the slam, then shut hard with a small rebound. */
export function doorAngle(t: number): number {
  if (t < VICTORY.slam) return Math.PI / 2
  const u = (t - VICTORY.slam) / VICTORY.slamTime
  if (u < 1) return (Math.PI / 2) * (1 - u * u)
  const v = (t - VICTORY.slam - VICTORY.slamTime) / 0.45
  return v < 1 ? 0.07 * Math.sin(Math.PI * v) * (1 - v) : 0
}

/** The eyes behind the door glass: how lit (0..1) and how they move to the beat during the dance. */
export function doorEyes(t: number, reduced = ending.reduced) {
  const on = smooth((t - VICTORY.eyes) / 0.35)
  const b = beatAt(t)
  if (b.beat < 0 || reduced) return { on, dx: 0, dy: 0 }
  const sway = Math.sin(((b.beat % 2) + b.phase) * Math.PI) // side to side every two beats
  return { on, dx: 0.035 * sway, dy: 0.03 * b.pulse }
}

/** The lamps' pulse on the beat during the dance (1 = steady). */
export function lampPulse(t: number, reduced = ending.reduced): number {
  if (reduced || ending.kind !== 'victoria') return 1
  const b = beatAt(t)
  if (b.beat < 0) return 1
  const accent = b.beat % 4 === 0 ? 1 : 0.6
  return 0.75 + 0.9 * accent * b.pulse
}

// ---- Cameras -------------------------------------------------------------------------------------------------------

export type CameraShot = { pos: P3; look: P3; shift: number } // shift: 0..1, how far the view moves aside for the panel

type Key = { t: number; pos: P3; look: P3 }
const VICTORY_KEYS: Key[] = [
  { t: 0, pos: { x: 3.4, y: 0.55, z: 7.4 }, look: { x: 0, y: 1.25, z: -1.6 } },
  { t: VICTORY.slam, pos: { x: 3.1, y: 0.6, z: 7.0 }, look: { x: 0, y: 1.35, z: -1.8 } },
  { t: VICTORY.cross, pos: { x: 3.3, y: 0.7, z: 7.6 }, look: { x: 0.3, y: 1.3, z: 0 } },
  { t: 3.6, pos: { x: 5.6, y: 1.3, z: 12.9 }, look: { x: 0.3, y: 1.4, z: 3.5 } },
  { t: VICTORY.building, pos: { x: 5.2, y: 1.45, z: 13.0 }, look: { x: 0.2, y: 1.5, z: 2.5 } },
  { t: VICTORY.intro, pos: { x: 1.0, y: 8.2, z: 13.4 }, look: { x: 0, y: 4.6, z: -2 } },
]

/** How close the dance camera is (0..1): it pushes in for the final pose, beats 13–16 of the loop. */
export function danceCloseUp(tau: number): number {
  const b = (((tau % DANCE_LOOP) + DANCE_LOOP) % DANCE_LOOP) / BEAT // 0..16
  if (b >= 11.5 && b < 12.5) return smooth(b - 11.5)
  if (b >= 12.5 && b < 15.5) return 1
  if (b >= 15.5) return 1 - smooth((b - 15.5) / 1)
  if (b < 0.5) return 1 - smooth((b + 0.5) / 1)
  return 0
}

/** The dance camera: low, slowly orbiting the guard, closer for the final pose. Reduced motion: still, in front. */
export function orbitShot(tau: number, reduced = ending.reduced): CameraShot {
  const a = reduced ? 0.35 : 0.35 + tau * ((Math.PI * 2) / 32)
  const k = reduced ? 0 : danceCloseUp(tau)
  const r = 3.8 - 1.5 * k
  return {
    pos: { x: DANCE_SPOT.x + Math.sin(a) * r, y: 1.55 - 0.15 * k, z: DANCE_SPOT.z + Math.cos(a) * r },
    look: { x: DANCE_SPOT.x, y: 1.05 + 0.25 * k, z: DANCE_SPOT.z },
    shift: smooth(tau / VICTORY.panelIn),
  }
}

export function victoryCamera(t: number, reduced = ending.reduced): CameraShot {
  if (t >= VICTORY.dance) return orbitShot(t - VICTORY.dance, reduced)
  const keys = [...VICTORY_KEYS, { t: VICTORY.dance, ...orbitShot(0, reduced) }]
  if (reduced) {
    // Almost fixed: a cut between still shots instead of camera moves.
    let k = keys[0]
    for (const c of keys) if (t >= c.t) k = c
    return { pos: k.pos, look: k.look, shift: 0 }
  }
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i]
    const b = keys[i + 1]
    if (t < b.t) {
      const k = smooth((t - a.t) / (b.t - a.t))
      return { pos: lerp3(a.pos, b.pos, k), look: lerp3(a.look, b.look, k), shift: 0 }
    }
  }
  const last = keys[keys.length - 1]
  return { pos: last.pos, look: last.look, shift: 0 }
}

/** Where the camera may be: out of walls and props; above the ceiling only once it is hidden. */
export function cameraClear(p: P3, ceilingHidden: boolean): boolean {
  if (p.y < 0.25) return false
  const low = p.y <= WALL_H - 0.22 // the third-person camera's own limit (level.ts cameraBlocked)
  if (low && cameraBlocked(p.x, p.y, p.z, true)) return false
  for (const [ox, oz] of [
    [0, 0],
    [0.28, 0],
    [-0.28, 0],
    [0, 0.28],
    [0, -0.28],
  ]) {
    const c = worldToCell(p.x + ox, p.z + oz)
    const ch = cellAt(c.col, c.row)
    if (isSolidChar(ch)) {
      // Interior walls end at the ceiling; the facade and the street buildings rise to FACADE_H.
      const facade = c.row >= ENTRANCE.cells[0].row || ch === 'X'
      if (p.y < (facade ? FACADE_H : WALL_H) + 0.1) return false
    }
    // Over the building's floor the ceiling is in the way until it hides (the street has none).
    if (isInteriorChar(ch) && !low && !ceilingHidden) return false
    if (ch === 'D' && p.y > LINTEL_Y - 0.15 && p.y < WALL_H + 0.1) return false
    if (ch === 'E' && p.y > ENTRANCE_TOP - 0.15 && p.y < FACADE_H + 0.1) return false
  }
  return true
}

/** Defeat camera, given the plan, at time t. `ceiling` tells whether the ceiling is hidden at that moment. */
export function defeatCamera(t: number, plan: DefeatPlan, reduced = ending.reduced): CameraShot & { ceiling: boolean } {
  const shift = smooth((t - DEFEAT.hold) / 0.8)
  if (reduced) {
    if (t < DEFEAT.hold) return { pos: plan.cam0, look: plan.look0, shift: 0, ceiling: false }
    return { pos: plan.top, look: plan.topLook, shift, ceiling: true }
  }
  if (t < DEFEAT.hold) {
    const k = smooth(t / DEFEAT.hold)
    const pos = lerp3(plan.cam0, plan.cam1, k)
    return { pos, look: lerp3(plan.look0, plan.look1, k), shift: 0, ceiling: false }
  }
  const pos = risePos(t, plan)
  const u = clamp01((t - DEFEAT.hold) / DEFEAT.rise)
  return { pos, look: lerp3(plan.look1, plan.topLook, smooth(u * 1.2)), shift, ceiling: pos.y > DEFEAT.ceilingAt }
}

function risePos(t: number, plan: DefeatPlan): P3 {
  const u = clamp01((t - DEFEAT.hold) / DEFEAT.rise)
  const sx = smooth(u / DEFEAT.xzShare)
  const yLow = Math.min(plan.cam1.y, DEFEAT.ceilingAt)
  // First down to a safe height (only if the camera was above it) while sliding over the guard, then up.
  const y =
    u < DEFEAT.xzShare
      ? lerp(plan.cam1.y, yLow, sx)
      : lerp(yLow, plan.top.y, cubicInOut((u - DEFEAT.xzShare) / (1 - DEFEAT.xzShare)))
  return { x: lerp(plan.cam1.x, plan.top.x, sx), y, z: lerp(plan.cam1.z, plan.top.z, sx) }
}

/** Samples a defeat plan: every point of the camera's path clear of walls (and of the ceiling while it shows). */
export function planIsClear(plan: DefeatPlan, step = 0.05): boolean {
  // The game's camera may already stand where this check is stricter (pulled right in to the guard's head, distance 0,
  // which the game treats as always safe): leaving that spot is allowed; once clear, it must stay clear.
  let clearYet = cameraClear(plan.cam0, false)
  for (let t = 0; t <= DEFEAT.hold + DEFEAT.rise + 1e-9; t += step) {
    const c = defeatCamera(t, plan, false)
    if (cameraClear(c.pos, c.ceiling)) clearYet = true
    else if (clearYet || Math.hypot(c.pos.x - plan.cam0.x, c.pos.y - plan.cam0.y, c.pos.z - plan.cam0.z) > 0.6) return false
  }
  return true
}

/**
 * The defeat camera's plan from where it was when the guard was caught: a little closer to the creature during the
 * blow, then over the guard (still low), then up to an almost top-down view. The point above the guard is moved off
 * doorways and walls; if a path is not clear, a simpler one is used (no push-in, then straight over the guard).
 */
export function planDefeat(cam0: P3, guard: Point, creature: Point): DefeatPlan {
  const look0: P3 = { x: guard.x, y: 1.4, z: guard.z }
  const mid: P3 = { x: (guard.x + creature.x) / 2, y: 1.3, z: (guard.z + creature.z) / 2 }
  const topLook: P3 = { x: guard.x, y: 0.15, z: guard.z }
  // The top view leans slightly from the side the camera was on, so the picture keeps its orientation.
  const away = Math.hypot(cam0.x - guard.x, cam0.z - guard.z)
  const dir = away > 0.1 ? { x: (cam0.x - guard.x) / away, z: (cam0.z - guard.z) / away } : { x: 0, z: 1 }
  const tops: P3[] = []
  for (const d of [0.9, 0.6, 0.3, 0]) tops.push({ x: guard.x + dir.x * d, y: DEFEAT.height, z: guard.z + dir.z * d })
  for (const a of [Math.PI / 4, -Math.PI / 4, Math.PI / 2, -Math.PI / 2, (3 * Math.PI) / 4, (-3 * Math.PI) / 4, Math.PI])
    for (const d of [0.9, 1.6, 2.3]) {
      const c = Math.cos(a)
      const s = Math.sin(a)
      tops.push({ x: guard.x + (dir.x * c - dir.z * s) * d, y: DEFEAT.height, z: guard.z + (dir.x * s + dir.z * c) * d })
    }
  // Under the top view, with a margin: open interior floor, no doorway (its lintel) and no wall.
  const okTop = (p: P3) =>
    [
      [0, 0],
      [0.4, 0],
      [-0.4, 0],
      [0, 0.4],
      [0, -0.4],
    ].every(([ox, oz]) => {
      const c = worldToCell(p.x + ox, p.z + oz)
      const ch = cellAt(c.col, c.row)
      return isInteriorChar(ch) && ch !== 'D' && ch !== 'E'
    })
  const pushes = [DEFEAT.push, 0]
  let fallback: DefeatPlan | null = null
  for (const push of pushes) {
    const cam1 = lerp3(cam0, mid, push)
    const look1 = lerp3(look0, mid, 0.5)
    for (const top of tops) {
      if (!okTop(top)) continue
      const plan = { cam0, look0, cam1, look1, top, topLook }
      fallback ??= plan
      if (planIsClear(plan)) return plan
    }
  }
  // Nothing clear (it should not happen on this map): straight over the guard from where the camera was.
  return fallback ?? { cam0, look0, cam1: cam0, look1: look0, top: { x: guard.x, y: DEFEAT.height, z: guard.z + 0.3 }, topLook }
}

/**
 * A third-person camera for a defeat that starts with the camera inside a hiding place (the guard was pulled out):
 * of eight directions around the guard, the one with the most free room (pulled in at the first blocked sample, as
 * Player.tsx does), preferring those that see the creature.
 */
export function freeCameraNear(guard: Point, creature: Point): P3 {
  const target = { x: guard.x, y: 1.4, z: guard.z }
  const pitch = 0.4
  let best: P3 = { x: guard.x, y: 1.4, z: guard.z }
  let bestScore = -Infinity
  for (let i = 0; i < 8; i++) {
    const yaw = (i * Math.PI) / 4
    const ray = { x: Math.sin(yaw) * Math.cos(pitch), y: Math.sin(pitch), z: Math.cos(yaw) * Math.cos(pitch) }
    let free = 4.5
    for (let d = 0.15; d <= 4.5; d += 0.15)
      if (cameraBlocked(target.x + ray.x * d, target.y + ray.y * d, target.z + ray.z * d, true)) {
        free = d - 0.15
        break
      }
    const p = { x: target.x + ray.x * free, y: target.y + ray.y * free, z: target.z + ray.z * free }
    const sees = lineOfSight(p, creature) ? 2 : 0
    const score = Math.min(free, 3.5) + sees
    if (score > bestScore) {
      bestScore = score
      best = p
    }
  }
  return best
}

// ---- Defeat: the guard on the floor, the flashlight --------------------------------------------------------------

/** The guard's body tilt (rad, backward) and lift: `caught` ends crouched, so the body is laid down by code. */
export function defeatFall(t: number): { tilt: number; lift: number } {
  const u = (t - DEFEAT.fallStart) / DEFEAT.fallTime
  let tilt = 0
  if (u >= 0 && u < 1) tilt = DEFEAT.fallAngle * u * u // falls faster and faster
  else if (u >= 1) {
    const v = (t - DEFEAT.fallStart - DEFEAT.fallTime) / 0.3
    tilt = DEFEAT.fallAngle - (v < 1 ? 0.12 * Math.sin(Math.PI * v) : 0) // a small rebound on the floor
  }
  return { tilt, lift: 0.16 * (tilt / DEFEAT.fallAngle) }
}

/** The scene's changes at time t (pure: the scene copies them into endingFx; the tests check them). */
export function fxAt(kind: EndKind, t: number, plan: DefeatPlan | null, reduced = ending.reduced) {
  if (kind === 'victoria') {
    const dancing = t >= VICTORY.intro
    return {
      hideCeiling: false,
      fog: { near: 10, far: 48 },
      street: true,
      sky: null,
      lampPulse: lampPulse(t, reduced),
      flashlight: 1, // the cinematic's flashlight is on, whatever the battery
      beamCone: dancing ? 0.07 : 0,
    }
  }
  const cam = plan ? defeatCamera(t, plan, reduced) : null
  const up = !!cam?.ceiling
  return {
    hideCeiling: up,
    fog: up ? { near: 9, far: 36 } : null,
    street: false,
    sky: up ? 0.62 : null, // the room readable from above, still night
    lampPulse: 1,
    flashlight: t < DEFEAT.hold ? null : flashlightBlink(t, reduced), // on the floor it blinks, on or off before
    beamCone: 0,
  }
}

/** The fallen flashlight blinking (0..1), irregular; steady and dim with reduced motion. */
export function flashlightBlink(t: number, reduced = ending.reduced): number {
  if (t < DEFEAT.hold) return 1
  if (reduced) return 0.5
  const seg = Math.floor(t * 7)
  const r = fract(Math.sin(seg * 12.9898) * 43758.5453)
  const r2 = fract(Math.sin(seg * 78.233) * 12345.678)
  return r < 0.38 ? 0.05 : 0.55 + 0.45 * r2
}
const fract = (v: number) => v - Math.floor(v)

/** A few metres around a point, for the creatures' patrol in the background after a defeat (cells). */
export const BACKGROUND_PATROL_RADIUS = 6
