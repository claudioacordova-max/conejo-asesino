import { CELL, COLS, ROWS, cellAt, cellCenter, isWalkable, worldToCell, type Cell, type Point } from './level'

// Rooms and corridor stretches as zones of the grid, with their exits (stage 15, pack coordination). Pure module.
//   A zone is a rectangle of cells (walls inside it simply are not walkable). Doorway cells (D) belong to no zone: they
//   are the exits between a room and what lies beyond.
//   An exit of a zone is a group of walkable cells outside it that touch it (4-neighbours), joined when they touch each
//   other: a doorway, the 2-cell mouth of a corridor, the 4-cell opening of the reception.
// The long north and main corridors are split in two halves so a distributed search can send creatures to each end.
export type ZoneKind = 'sala' | 'pasillo'
export type Dir = 'norte' | 'sur' | 'este' | 'oeste'

export type Exit = {
  id: string // `${zone}:${n}`
  zone: string
  cells: Cell[]
  post: Point // where a creature stands to block it (the doorway itself, or the middle of the corridor mouth)
  postCell: Cell
  dir: Dir // side of the zone it opens on
  door: boolean // a doorway (D) rather than an open passage
  to: string | null // the zone (or doorway's far zone) on the other side
  label: string // «puerta este», «paso norte»...
}

export type Zone = {
  id: string
  label: string
  kind: ZoneKind
  c0: number
  c1: number
  r0: number
  r1: number
  cells: Cell[] // walkable cells only
  anchor: Point // the walkable cell closest to the middle: the zone's address for path distances
  exits: Exit[]
}

// [id, label, kind, col0, col1, row0, row1] (inclusive). Cell ranges match level.ts LEVEL_MAP.
const DEFS: [string, string, ZoneKind, number, number, number, number][] = [
  ['A1', 'A1 (archivo)', 'sala', 4, 11, 4, 6],
  ['A2', 'A2 (sala vacía)', 'sala', 4, 11, 8, 10],
  ['B1', 'B1 (reuniones)', 'sala', 16, 23, 4, 6],
  ['B2', 'B2 (oficina abierta)', 'sala', 16, 23, 8, 10],
  ['mant', 'mantenimiento', 'sala', 1, 8, 15, 17],
  ['recibidor', 'recibidor', 'sala', 10, 17, 14, 17],
  ['oficina', 'oficina del jefe', 'sala', 19, 26, 15, 17],
  ['pN-o', 'pasillo norte, oeste', 'pasillo', 1, 13, 1, 2],
  ['pN-e', 'pasillo norte, este', 'pasillo', 14, 26, 1, 2],
  ['pO', 'pasillo oeste', 'pasillo', 1, 2, 3, 11],
  ['pC', 'pasillo central', 'pasillo', 13, 14, 3, 11],
  ['pE', 'pasillo este', 'pasillo', 25, 26, 3, 11],
  ['pP-o', 'pasillo principal, oeste', 'pasillo', 1, 13, 12, 13],
  ['pP-e', 'pasillo principal, este', 'pasillo', 14, 26, 12, 13],
]

const key = (c: Cell) => c.row * COLS + c.col
const inRect = (z: { c0: number; c1: number; r0: number; r1: number }, c: Cell) =>
  c.col >= z.c0 && c.col <= z.c1 && c.row >= z.r0 && c.row <= z.r1
const N4: Cell[] = [
  { col: 1, row: 0 },
  { col: -1, row: 0 },
  { col: 0, row: 1 },
  { col: 0, row: -1 },
]

function buildZone([id, label, kind, c0, c1, r0, r1]: (typeof DEFS)[number]): Zone {
  const cells: Cell[] = []
  for (let row = r0; row <= r1; row++) for (let col = c0; col <= c1; col++) if (isWalkable(col, row)) cells.push({ col, row })
  const mc = (c0 + c1) / 2
  const mr = (r0 + r1) / 2
  let best = cells[0]
  for (const c of cells) if (Math.hypot(c.col - mc, c.row - mr) < Math.hypot(best.col - mc, best.row - mr)) best = c
  return { id, label, kind, c0, c1, r0, r1, cells, anchor: cellCenter(best.col, best.row), exits: [] }
}

export const ZONES: Zone[] = DEFS.map(buildZone)
const BY_ID = new Map(ZONES.map((z) => [z.id, z]))
export const zoneById = (id: string | null | undefined) => (id ? BY_ID.get(id) : undefined)

// Cell -> zone index, for walkable cells inside a zone rectangle.
const CELL_ZONE = new Int16Array(ROWS * COLS).fill(-1)
ZONES.forEach((z, i) => z.cells.forEach((c) => (CELL_ZONE[key(c)] = i)))

/** The zone of a cell; a doorway goes to the room it opens into (a room before a corridor). */
export function zoneOfCell(c: Cell): Zone | undefined {
  if (c.col < 0 || c.col >= COLS || c.row < 0 || c.row >= ROWS) return undefined
  const i = CELL_ZONE[key(c)]
  if (i >= 0) return ZONES[i]
  // A doorway, or a walkable cell under nothing: look at the neighbours, rooms first.
  let found: Zone | undefined
  for (const s of N4) {
    const n = { col: c.col + s.col, row: c.row + s.row }
    if (n.col < 0 || n.col >= COLS || n.row < 0 || n.row >= ROWS) continue
    const j = CELL_ZONE[key(n)]
    if (j < 0) continue
    if (!found || (found.kind === 'pasillo' && ZONES[j].kind === 'sala')) found = ZONES[j]
  }
  // A cell blocked by a prop inside a zone rectangle (the guard can stand at its edge).
  return found ?? ZONES.find((z) => inRect(z, c))
}

export const zoneAt = (p: Point) => zoneOfCell(worldToCell(p.x, p.z))

function dirOf(z: Zone, c: { col: number; row: number }): Dir {
  const dc = c.col - (z.c0 + z.c1) / 2
  const dr = c.row - (z.r0 + z.r1) / 2
  // Normalised by the zone's size, so the mouth at the end of a long corridor reads as its end.
  const w = Math.max(1, (z.c1 - z.c0 + 1) / 2)
  const h = Math.max(1, (z.r1 - z.r0 + 1) / 2)
  if (Math.abs(dc) / w >= Math.abs(dr) / h) return dc > 0 ? 'este' : 'oeste'
  return dr > 0 ? 'sur' : 'norte'
}

/** Every cell that is part of some zone's exit (doorways, corridor mouths): the crossings a cutter likes. */
export const EXIT_CELLS = new Set<number>()

for (const z of ZONES) {
  const own = new Set(z.cells.map(key))
  const out = new Map<number, Cell>()
  for (const c of z.cells)
    for (const s of N4) {
      const n = { col: c.col + s.col, row: c.row + s.row }
      if (isWalkable(n.col, n.row) && !own.has(key(n))) out.set(key(n), n)
    }
  // Join touching exit cells into one exit.
  const seen = new Set<number>()
  let n = 0
  for (const [k0, c0] of out) {
    if (seen.has(k0)) continue
    const group: Cell[] = []
    const stack = [c0]
    seen.add(k0)
    while (stack.length) {
      const c = stack.pop()!
      group.push(c)
      for (const s of N4) {
        const m = { col: c.col + s.col, row: c.row + s.row }
        const km = key(m)
        if (out.has(km) && !seen.has(km)) {
          seen.add(km)
          stack.push(m)
        }
      }
    }
    const mc = group.reduce((a, c) => a + c.col, 0) / group.length
    const mr = group.reduce((a, c) => a + c.row, 0) / group.length
    let postCell = group[0]
    for (const c of group) if (Math.hypot(c.col - mc, c.row - mr) < Math.hypot(postCell.col - mc, postCell.row - mr)) postCell = c
    const door = group.some((c) => cellAt(c.col, c.row) === 'D')
    const dir = dirOf(z, { col: mc, row: mr })
    // The zone on the other side: for a doorway, the zone of its other neighbour.
    let to: string | null = null
    for (const c of group) {
      const i = CELL_ZONE[key(c)]
      if (i >= 0 && ZONES[i] !== z) to = ZONES[i].id
      if (!to)
        for (const s of N4) {
          const m = { col: c.col + s.col, row: c.row + s.row }
          const j = m.col >= 0 && m.col < COLS && m.row >= 0 && m.row < ROWS ? CELL_ZONE[key(m)] : -1
          if (j >= 0 && ZONES[j] !== z) to = ZONES[j].id
        }
    }
    for (const c of group) EXIT_CELLS.add(key(c))
    z.exits.push({
      id: `${z.id}:${n++}`,
      zone: z.id,
      cells: group,
      post: cellCenter(postCell.col, postCell.row),
      postCell,
      dir,
      door,
      to,
      label: `${door ? 'puerta' : 'paso'} ${dir}`,
    })
  }
}

export const isExitCell = (c: Cell) => EXIT_CELLS.has(key(c))

/** Manhattan distance in cells from `c` to the nearest cell of an exit. */
export function cellsToExit(e: Exit, c: Cell): number {
  let best = Infinity
  for (const x of e.cells) best = Math.min(best, Math.abs(x.col - c.col) + Math.abs(x.row - c.row))
  return best
}

/** A random walkable cell centre of a zone. */
export function randomCellIn(z: Zone, rnd: () => number = Math.random): Point {
  const c = z.cells[Math.floor(rnd() * z.cells.length)]
  return cellCenter(c.col, c.row)
}

/** Where the bear watches the main door from once the guard holds the key: in the reception, beside the door. */
export const DOOR_WATCH: Point = (() => {
  // A walkable cell of the reception, west of the doorway and one row in from the facade.
  const z = BY_ID.get('recibidor')!
  const want = { col: 11, row: 16 }
  let best = z.cells[0]
  for (const c of z.cells)
    if (Math.abs(c.col - want.col) + Math.abs(c.row - want.row) < Math.abs(best.col - want.col) + Math.abs(best.row - want.row)) best = c
  return cellCenter(best.col, best.row)
})()

/** Where the bear looks from its post: the reception's opening to the main corridor. */
export const DOOR_WATCH_LOOK: Point = { x: cellCenter(13, 14).x + CELL / 2, z: cellCenter(13, 14).z }
