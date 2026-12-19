// What lies where this run: the key and the knife on two different key tables, and 2 or 3 batteries on other places
// (GAME.md, rules «llave», «cuchillo» and «Pilas»). Pure module, tested in node: indices into ITEM_SPOTS (level.ts),
// whose first `tables` entries are the key tables (KEY_SPOTS).

export const CELLS_MIN = 2 // batteries per run (diseñador: 2 or 3)
export const CELLS_MAX = 3

export type Draw = { keySpot: number; knifeSpot: number; cellSpots: number[] }

/** Draws the run's finds: no two on the same place. `rand` returns [0, 1). */
export function drawItems(tables: number, all: number, rand: () => number = Math.random): Draw {
  const pick = (n: number) => Math.min(n - 1, Math.floor(rand() * n))
  const keySpot = pick(tables)
  const knifeSpot = (keySpot + 1 + pick(tables - 1)) % tables
  const free: number[] = []
  for (let i = 0; i < all; i++) if (i !== keySpot && i !== knifeSpot) free.push(i)
  const count = Math.min(free.length, CELLS_MIN + pick(CELLS_MAX - CELLS_MIN + 1))
  // Partial Fisher-Yates: the first `count` entries end up a uniform random choice.
  for (let i = 0; i < count; i++) {
    const j = i + pick(free.length - i)
    ;[free[i], free[j]] = [free[j], free[i]]
  }
  return { keySpot, knifeSpot, cellSpots: free.slice(0, count) }
}

// ---- The ally (GAME.md, rule «Aliados», stage 17) ----------------------------------------------------------------------
// One ally per run, drawn between the fox and the dog, in a room drawn between the archive, the open-plan office and
// maintenance: uniform and independent. The developer mode can force either (allyForce).

export type AllyKind = 'zorro' | 'perro'
export type AllyRoom = 'A1' | 'B2' | 'mant' // zone ids (zones.ts)
export const ALLY_KINDS: AllyKind[] = ['zorro', 'perro']
export const ALLY_ROOMS: AllyRoom[] = ['A1', 'B2', 'mant']
export type AllyDraw = { allyKind: AllyKind; allyRoom: AllyRoom }

/** Forced by the developer mode (?dev › Aliados); null = drawn. */
export const allyForce: { kind: AllyKind | null; room: AllyRoom | null } = { kind: null, room: null }

/** Draws the run's ally and its room. `rand` returns [0, 1). */
export function drawAlly(rand: () => number = Math.random, force = allyForce): AllyDraw {
  const pick = <T>(xs: T[]) => xs[Math.min(xs.length - 1, Math.floor(rand() * xs.length))]
  const allyKind = pick(ALLY_KINDS) // both draws always happen, so forcing one never skews the other
  const allyRoom = pick(ALLY_ROOMS)
  return { allyKind: force.kind ?? allyKind, allyRoom: force.room ?? allyRoom }
}
