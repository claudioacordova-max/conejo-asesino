import { CELL, COLS, LAMPS, ROWS, cellAt, isSolidChar, lineOfSight, type Lamp, type Point } from './level'
import type { Pace } from './pace'

// Light and darkness for the creatures' eyes (GAME.md, rules «Linterna» and «Percepción»). Pure module (no Three.js,
// no store), tested in node.
//
//   Zone light: how lit the floor is at a point, 0..1, from the lamps that work (broken ones give none). A map at
//   1 m resolution is computed once at load from the lamp positions and the walls; the two flickering lamps keep their
//   own layer, scaled every frame by the same flicker the scene draws. No rendering is involved.
//   View range: lit (zone light, or the guard's flashlight on) -> PARAMS.viewRange (12 m); dark with the flashlight
//   off -> 3.5 m moving, 2.75 m sneaking, 2 m standing still; in between it blends with the zone light.
//   The beam: a few points where the flashlight's beam lands (floor or wall), for the creatures to notice.

/** Live-tunable numbers (the developer mode edits this object). Lit range: PARAMS.viewRange in perception.ts. */
export const LIGHT = {
  darkRange: 3.5, // m: dark, flashlight off, moving (diseñador: 3-4 m)
  darkSneak: 2.75, // m: dark, flashlight off, sneaking (agent, provisional: between moving and still)
  darkStill: 2, // m: dark, flashlight off, standing still (diseñador)
  beamReach: 10, // m: how far the beam lights a spot the creatures notice
  beamSpread: 0.28, // rad: side samples either side of the beam's centre (the spotlight's cone is 0.42)
  beamNotice: 0.4, // s a creature must watch a lit spot before it grows suspicious
  beamHeight: 1.25, // m: the flashlight's height, for where the beam meets the floor
  spotLitAbove: 0.6, // a beam spot in a zone already this lit is not noticed
}

// How far each kind of lamp lights the floor: full up to `core` m, fading to nothing at `edge` m.
const REACH: Record<Lamp['kind'], { core: number; edge: number }> = {
  hanging: { core: 1.6, edge: 4 },
  broken: { core: 0, edge: 0 },
  street: { core: 3, edge: 8 },
  door: { core: 2, edge: 5.5 },
}

export const LIGHT_RES = 1 // m per light-map sample
const SUB = Math.round(CELL / LIGHT_RES)
export const LIGHT_W = COLS * SUB
export const LIGHT_H = ROWS * SUB
const ORIGIN_X = 14 * CELL // same origin as level.ts
const ORIGIN_Z = 19 * CELL

/** Flicker of a flickering lamp (mostly on, short irregular drop-outs). `seed` is the lamp's index in LAMPS. */
export function flicker(t: number, seed: number): number {
  const a = Math.sin(t * 2.3 + seed) * Math.sin(t * 5.7 + seed * 2.1)
  if (a > 0.55) return 0.08 + 0.1 * Math.abs(Math.sin(t * 60))
  return 0.9 + 0.1 * Math.sin(t * 31 + seed)
}

/** The scene's clock (seconds), written every frame by the lamps so the flicker here matches what is drawn. */
export const lightClock = { t: 0 }

/** World centre of a light-map sample. */
export function sampleCenter(i: number, j: number): Point {
  return { x: (i + 0.5) * LIGHT_RES - ORIGIN_X, z: (j + 0.5) * LIGHT_RES - ORIGIN_Z }
}

function lampLevel(l: Lamp, p: Point): number {
  const r = REACH[l.kind]
  const d = Math.hypot(p.x - l.x, p.z - l.z)
  if (d >= r.edge) return 0
  if (!lineOfSight(l, p)) return 0
  return d <= r.core ? 1 : 1 - (d - r.core) / (r.edge - r.core)
}

/** The static layer (steady lamps) and one layer per flickering lamp. */
export const lightMap = (() => {
  const fixed = new Float32Array(LIGHT_W * LIGHT_H)
  const flickering = LAMPS.map((l, index) => ({ l, index }))
    .filter(({ l }) => l.flicker && l.kind !== 'broken')
    .map(({ l, index }) => ({ index, lamp: l, level: new Float32Array(LIGHT_W * LIGHT_H) }))
  for (let j = 0; j < LIGHT_H; j++) {
    for (let i = 0; i < LIGHT_W; i++) {
      if (isSolidChar(cellAt(Math.floor(i / SUB), Math.floor(j / SUB)))) continue
      const p = sampleCenter(i, j)
      const k = j * LIGHT_W + i
      for (const l of LAMPS) {
        if (l.kind === 'broken' || l.flicker) continue
        fixed[k] = Math.max(fixed[k], lampLevel(l, p))
      }
      for (const f of flickering) f.level[k] = lampLevel(f.lamp, p)
    }
  }
  return { fixed, flickering }
})()

/** Zone light at a point, 0..1, at scene time `t` (the flickering lamps dim with their flicker). */
export function lightAt(p: Point, t = lightClock.t): number {
  const i = Math.floor((p.x + ORIGIN_X) / LIGHT_RES)
  const j = Math.floor((p.z + ORIGIN_Z) / LIGHT_RES)
  if (i < 0 || j < 0 || i >= LIGHT_W || j >= LIGHT_H) return 0
  const k = j * LIGHT_W + i
  let v = lightMap.fixed[k]
  for (const f of lightMap.flickering) if (f.level[k] > v) v = Math.max(v, f.level[k] * flicker(t, f.index))
  return v
}

/** How far the creatures see the guard: from the dark range for the pace (flashlight off) up to `litRange`. */
export function rangeForLight(lit: number, pace: Pace, litRange: number): number {
  const dark = pace === 'quieto' ? LIGHT.darkStill : pace === 'sigilo' ? LIGHT.darkSneak : LIGHT.darkRange
  const k = Math.min(1, Math.max(0, lit))
  return dark + (litRange - dark) * k
}

/**
 * The guard's light this frame, written by the player and read by the creatures' perception and the developer mode:
 *   zone     zone light at the guard's feet
 *   beamOn   the flashlight is on and has charge (a dim, flickering beam still gives the guard away)
 *   lit      what the creatures' eyes use: 1 with the beam on, otherwise the zone light
 *   samples  where the beam lands, when it can be noticed (empty when off or hidden)
 */
export const guardLight = { zone: 0, beamOn: false, lit: 0, samples: [] as Point[] }

/**
 * Up to three points where the beam lands: the centre and one either side. Each walks along the beam's direction on
 * the grid until a wall (it stops just in front of it), the floor (the height and pitch say where) or the reach.
 */
export function beamSamples(origin: Point, yaw: number, pitch: number, reach: number, out: Point[] = []): Point[] {
  out.length = 0
  if (reach <= 0) return out
  const floor = pitch < -0.02 ? LIGHT.beamHeight / Math.tan(-pitch) : Infinity
  for (const off of [0, -LIGHT.beamSpread, LIGHT.beamSpread]) {
    const dx = Math.sin(yaw + off)
    const dz = Math.cos(yaw + off)
    // The side rays are longer to the floor (they run at an angle); keep them on the same cone.
    const max = Math.min(reach, floor / Math.cos(off))
    let d = 0
    let wall = false
    for (let s = 0.25; s <= max; s += 0.25) {
      const nx = origin.x + dx * s
      const nz = origin.z + dz * s
      if (isSolidChar(cellAt(Math.floor((nx + ORIGIN_X) / CELL), Math.floor((nz + ORIGIN_Z) / CELL)))) {
        wall = true
        break
      }
      d = s
    }
    if (wall) d = Math.max(0, d - 0.2) // a little off the wall's face, on the lit side
    if (d >= 0.5) out.push({ x: origin.x + dx * d, z: origin.z + dz * d })
  }
  return out
}

/**
 * Updates guardLight for this frame. `beamOn`: the flashlight is on with charge; `strength`: its beam factor (low
 * battery shortens the reach); `hidden`: in a hiding place the beam gives nothing away.
 */
export function updateGuardLight(pos: Point, beamOn: boolean, strength: number, yaw: number, pitch: number, hidden: boolean) {
  guardLight.zone = lightAt(pos)
  guardLight.beamOn = beamOn
  guardLight.lit = beamOn ? 1 : guardLight.zone
  if (!beamOn || hidden) {
    guardLight.samples.length = 0
    return
  }
  beamSamples(pos, yaw, pitch, LIGHT.beamReach * Math.max(0.35, strength), guardLight.samples)
  // A spot inside a lamp's pool does not stand out.
  for (let i = guardLight.samples.length - 1; i >= 0; i--)
    if (lightAt(guardLight.samples[i]) >= LIGHT.spotLitAbove) guardLight.samples.splice(i, 1)
}

export function resetLight() {
  guardLight.zone = 0
  guardLight.beamOn = false
  guardLight.lit = 0
  guardLight.samples.length = 0
}
