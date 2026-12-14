// The flashlight's battery (GAME.md, rule «Pilas»): it drains only while the flashlight is on, dims and flickers when
// low, and switches the light off at 0. Pure module (no store, no Three.js), tested in node; the store holds the state.
//
// Spare batteries (agent's choice, provisional): a battery picked up while the flashlight still has charge is kept as
// a spare (up to BATTERY.maxSpare). When the charge runs out the light goes off on its own; pressing the flashlight
// button then puts a spare in (full charge) and switches it on. A battery picked up with the charge at 0 goes straight
// in. So every battery is one full charge, never wasted by topping up, and running dry is always a moment in the dark.

export const BATTERY = {
  seconds: 90, // s of light per battery (diseñador)
  low: 0.2, // below this the light dims and flickers
  maxSpare: 3, // spare batteries the guard can carry
  warnEvery: 14, // s between low-battery buzzes while the light is on and low (sound)
}

export type Cell = { battery: number; spare: number; on: boolean }

/** The charge after `dt` seconds with the flashlight on. */
export function drain(battery: number, dt: number): number {
  return Math.max(0, battery - dt / BATTERY.seconds)
}

/** One frame of the running game: drains while on and switches off at 0. */
export function stepBattery(s: Cell, dt: number): Cell {
  if (!s.on) return s
  const battery = drain(s.battery, dt)
  return { ...s, battery, on: battery > 0 }
}

/** The flashlight button: off; on while there is charge; with none, a spare goes in and the light comes on. */
export function toggleLight(s: Cell): Cell {
  if (s.on) return { ...s, on: false }
  if (s.battery > 0) return { ...s, on: true }
  if (s.spare > 0) return { battery: 1, spare: s.spare - 1, on: true }
  return s // no charge and no spare: nothing happens
}

/** Picking up a battery: straight in when the charge is at 0, otherwise kept as a spare. */
export function pickBattery(s: Cell): Cell {
  if (s.battery <= 0) return { ...s, battery: 1 }
  return { ...s, spare: Math.min(BATTERY.maxSpare, s.spare + 1) }
}

/** Whether pressing the button can light anything (the button looks dead when not). */
export function canLight(s: { battery: number; spare: number }): boolean {
  return s.battery > 0 || s.spare > 0
}

/**
 * The beam's strength for the charge, 0..1: full above BATTERY.low; below it dims towards 35 % and drops out in short,
 * irregular flickers that come more often as the charge runs down. `t` is any clock in seconds.
 */
export function beamFactor(battery: number, t: number): number {
  if (battery <= 0) return 0
  if (battery >= BATTERY.low) return 1
  const k = battery / BATTERY.low // 1 at the threshold, 0 when empty
  const base = 0.35 + 0.65 * k
  // Three incommensurate sines: an irregular signal; the drop-out threshold falls as the battery empties.
  const n = Math.sin(t * 7.3) * Math.sin(t * 2.9 + 1.7) * Math.sin(t * 13.1 + 0.4)
  if (n > 0.04 + 0.22 * k) return base * (0.08 + 0.17 * Math.abs(Math.sin(t * 47)))
  return base * (0.93 + 0.07 * Math.sin(t * 23))
}
