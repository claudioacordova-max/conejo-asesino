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
