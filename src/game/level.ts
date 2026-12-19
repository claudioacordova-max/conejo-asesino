// The whole play space as data: one building (where the game happens) and the night street in front of it.
// Pure module (no Three.js): the scene builds the geometry from it, the player collides against it and the creatures
// will path-find over it later.
//
// Grid: one character per 2 m cell. Row 0 is the north end; the street is south (+z). Legend:
//   #  building wall                      d  wall with a closed door on its corridor side (decoration)
//   .  interior floor                     D  open doorway between interior spaces (walkable, lintel above)
//   C  interior floor + creature spawn    b  interior floor with cardboard boxes (blocks creatures)
//   R  reception desk (blocked)           E  main entrance (walkable until the door closes behind the player)
//   v  sidewalk                           =  road
//   P  player start (sidewalk)            F  street lamp post (sidewalk)
//   X  street boundary: the dark buildings around the street (blocked)
import { PLACEMENTS, propDef, type HideKind, type Placement, type Wall } from './rooms'
export type { HideKind }

export const LEVEL_MAP = [
  '############################', //  0  north corridor below
  '#..........................#', //  1
  '#..........................#', //  2
  '#..####D##d##..#####D####..#', //  3
  '#..#........#..#........#..#', //  4  rooms A1 (archive) | B1 (meeting room)
  '#..D........#..#........D..#', //  5
  '#..#........#..#.....C..#..#', //  6
  '#..######D###..##D#######..#', //  7
  '#..#........#..#........#..#', //  8  rooms A2 (empty) | B2 (open-plan office)
  '#..#...C....D..#........D..#', //  9
  '#..#b......b#..#......C.#..#', // 10
  '#..###D######..####D##d##..#', // 11
  'd..........................#', // 12  main corridor
  '#..........................d', // 13
  '####D##d####....#######D####', // 14
  '#........#........#........#', // 15  maintenance | reception | office
  '#........#......RR#......C.#', // 16
  '#........#........#........#', // 17
  '#############EE#############', // 18  facade with the main entrance
  'XvvvvvvvvvvvvvvvvvvvvvvvvvvX', // 19  sidewalk
  'XvvvvvvvvvvvvvvvvvvvvvvvvvvX', // 20
  'XvvvvvvvvFvvvPvvvvFvvvvvvvvX', // 21
  'X==========================X', // 22  road
  'X==========================X', // 23
  'X==========================X', // 24
  'XvvvvvFvvvvvvvvvvvvvvvFvvvvX', // 25  far sidewalk
  'XXXXXXXXXXXXXXXXXXXXXXXXXXXX', // 26
] as const

export const CELL = 2 // m per cell
export const WALL_H = 3.2 // interior wall and ceiling height
export const LINTEL_Y = 2.5 // underside of the lintel over interior doorways
export const ENTRANCE_TOP = 3.0 // underside of the lintel over the main entrance
export const FACADE_H = 13 // height of the street facades
export const ROWS = LEVEL_MAP.length
export const COLS = LEVEL_MAP[0].length

for (const [r, line] of LEVEL_MAP.entries()) {
  if (line.length !== COLS) throw new Error(`LEVEL_MAP row ${r} has ${line.length} cells, expected ${COLS}`)
}

// World origin: the middle of the main entrance on the facade's street face. x grows east, z grows south.
const ORIGIN_X = 14 * CELL
const ORIGIN_Z = 19 * CELL

export type Cell = { col: number; row: number }
export type Point = { x: number; z: number }

export function cellAt(col: number, row: number): string {
  if (row < 0 || row >= ROWS || col < 0 || col >= COLS) return 'X'
  return LEVEL_MAP[row][col]
}

export function cellCenter(col: number, row: number): Point {
  return { x: (col + 0.5) * CELL - ORIGIN_X, z: (row + 0.5) * CELL - ORIGIN_Z }
}

export function worldToCell(x: number, z: number): Cell {
  return { col: Math.floor((x + ORIGIN_X) / CELL), row: Math.floor((z + ORIGIN_Z) / CELL) }
}

/** Western and northern edges of a cell, in world units. */
export function cellMin(col: number, row: number): Point {
  return { x: col * CELL - ORIGIN_X, z: row * CELL - ORIGIN_Z }
}

const SOLID = new Set(['#', 'd', 'X'])
const STREET = new Set(['v', '=', 'P', 'F'])
const INTERIOR_FLOOR = new Set(['.', 'C', 'D', 'b', 'R', 'E'])

export const isSolidChar = (ch: string) => SOLID.has(ch)
export const isStreetChar = (ch: string) => STREET.has(ch)
/** Cells under the building roof (they get floor tiles and a ceiling). */
export const isInteriorChar = (ch: string) => INTERIOR_FLOOR.has(ch)

/** Movement blocking for the player and the camera: walls, the outside of the map and, once closed, the main door. */
export function isBlocked(col: number, row: number, entranceClosed: boolean): boolean {
  const ch = cellAt(col, row)
  return SOLID.has(ch) || (ch === 'E' && entranceClosed)
}

/** Navigation for the creatures: free interior floor only (no street, no closed entrance, no props). */
export function isWalkable(col: number, row: number): boolean {
  const ch = cellAt(col, row)
  return (ch === '.' || ch === 'C' || ch === 'D') && !NAV_BLOCKED.has(row * COLS + col)
}

// ---- Furniture (game/rooms.ts) ---------------------------------------------------------------------------------

export type Placed = Placement & {
  x: number // world centre of the footprint
  z: number
  rotY: number
  hx: number // half extents of the rotated footprint (axis-aligned)
  hz: number
  def: ReturnType<typeof propDef>
}

const WALL_YAW: Record<Wall, number> = { N: 0, S: Math.PI, W: Math.PI / 2, E: -Math.PI / 2 }
const WALL_GAP = 0.03

/** Every prop with its world placement. */
export const PLACED: Placed[] = PLACEMENTS.map((pl) => {
  const def = propDef(pl.n)
  const rotY = (pl.wall ? WALL_YAW[pl.wall] : 0) + (pl.rot ?? 0)
  const c = Math.abs(Math.cos(rotY))
  const s = Math.abs(Math.sin(rotY))
  const hx = (c * def.w + s * def.d) / 2
  const hz = (s * def.w + c * def.d) / 2
  const min = cellMin(pl.c, pl.r)
  let x = min.x + CELL / 2
  let z = min.z + CELL / 2
  if (pl.wall === 'N') z = min.z + hz + WALL_GAP
  if (pl.wall === 'S') z = min.z + CELL - hz - WALL_GAP
  if (pl.wall === 'W') x = min.x + hx + WALL_GAP
  if (pl.wall === 'E') x = min.x + CELL - hx - WALL_GAP
  return { ...pl, x: x + (pl.dx ?? 0), z: z + (pl.dz ?? 0), rotY, hx, hz, def }
})

const TALL_PROPS = PLACED.filter((p) => !p.tip && p.def.h > 1.2)

// Cells the creatures walk around: the ones under big props.
const NAV_BLOCKED = new Set<number>()
for (const p of PLACED) {
  if (!p.def.nav || p.tip) continue
  const a = worldToCell(p.x - p.hx + 0.15, p.z - p.hz + 0.15)
  const b = worldToCell(p.x + p.hx - 0.15, p.z + p.hz - 0.15)
  for (let row = a.row; row <= b.row; row++) for (let col = a.col; col <= b.col; col++) NAV_BLOCKED.add(row * COLS + col)
}

/** A point of a prop given in its own frame (lx across its width, lz towards its front). */
function propPoint(p: Placed, lx: number, lz: number): Point {
  const c = Math.cos(p.rotY)
  const s = Math.sin(p.rotY)
  return { x: p.x + lx * c + lz * s, z: p.z - lx * s + lz * c }
}

export type HideSpot = {
  kind: HideKind
  prop: Placed
  front: Point // unit vector the hiding place opens towards
  entry: Point // where the guard stands to get in, and comes out
}

/** Desks to crawl under and wardrobes to step into. */
export const HIDE_SPOTS: HideSpot[] = PLACED.filter((p) => p.def.hide && !p.tip).map((p) => ({
  kind: p.def.hide!,
  prop: p,
  front: { x: Math.sin(p.rotY), z: Math.cos(p.rotY) },
  entry: propPoint(p, 0, p.def.d / 2 + 0.5),
}))

const findSpot = (p: Placed) => ({ ...propPoint(p, p.keyX ?? 0, 0.05), y: p.def.top ?? p.def.h })

/** Where the key can lie: one of these is drawn at the start of every run (and the knife on another). */
export const KEY_SPOTS: (Point & { y: number })[] = PLACED.filter((p) => p.key).map(findSpot)

/**
 * Every place a find can lie: the key tables first (so a KEY_SPOTS index is the same index here), then the smaller
 * places only for batteries (drawers, filing cabinets, crates, a cart). game/items.ts draws them per run.
 */
export const ITEM_SPOTS: (Point & { y: number })[] = [...KEY_SPOTS, ...PLACED.filter((p) => p.item && !p.key).map(findSpot)]

/**
 * Tall stacks (the archive's box towers, 2.1 m) block a line like a wall: their footprint, a little shrunk so a line
 * that only grazes a corner still passes. Their cells are also off the creatures' grid (nav), so neither end of a line
 * between two creatures, the guard or a lamp is ever inside one.
 */
const SIGHT_BLOCKERS = PLACED.filter((p) => p.def.sight && !p.tip).map((p) => ({
  minX: p.x - p.hx + 0.08,
  maxX: p.x + p.hx - 0.08,
  minZ: p.z - p.hz + 0.08,
  maxZ: p.z + p.hz - 0.08,
}))

/** Whether the segment a→b crosses the box (slab test). */
function segmentHitsBox(a: Point, dx: number, dz: number, b: { minX: number; maxX: number; minZ: number; maxZ: number }) {
  const sx = slab(a.x, dx, b.minX, b.maxX)
  if (!sx) return false
  const sz = slab(a.z, dz, b.minZ, b.maxZ)
  if (!sz) return false
  return Math.max(0, sx[0], sz[0]) <= Math.min(1, sx[1], sz[1])
}
/** Parameter range [t0, t1] of p + t·d inside [lo, hi], or null. */
function slab(p: number, d: number, lo: number, hi: number): [number, number] | null {
  if (Math.abs(d) < 1e-9) return p < lo || p > hi ? null : [-Infinity, Infinity]
  const u0 = (lo - p) / d
  const u1 = (hi - p) / d
  return u0 < u1 ? [u0, u1] : [u1, u0]
}

/** Free line between two points on the floor plan (walls, closed doors and tall stacks block it, open doorways do not). */
export function lineOfSight(a: Point, b: Point): boolean {
  const dx = b.x - a.x
  const dz = b.z - a.z
  for (const box of SIGHT_BLOCKERS) if (segmentHitsBox(a, dx, dz, box)) return false
  const steps = Math.ceil(Math.hypot(dx, dz) / 0.3)
  for (let i = 1; i < steps; i++) {
    const c = worldToCell(a.x + (dx * i) / steps, a.z + (dz * i) / steps)
    if (SOLID.has(cellAt(c.col, c.row))) return false
  }
  return true
}

const STEPS: readonly Cell[] = [
  { col: 1, row: 0 },
  { col: -1, row: 0 },
  { col: 0, row: 1 },
  { col: 0, row: -1 },
]

/** The walkable 4-neighbours of a cell, for grid path-finding (BFS / A*) over isWalkable. */
export function walkableNeighbors(col: number, row: number): Cell[] {
  return STEPS.map((s) => ({ col: col + s.col, row: row + s.row })).filter((c) => isWalkable(c.col, c.row))
}

function findCells(ch: string): Cell[] {
  const out: Cell[] = []
  LEVEL_MAP.forEach((line, row) => [...line].forEach((c, col) => c === ch && out.push({ col, row })))
  return out
}

const entranceCells = findCells('E')
const entranceRow = entranceCells[0].row

/** Main entrance: x range of the doorway and the facade's street (south) and inner (north) faces. */
export const ENTRANCE = {
  cells: entranceCells,
  minX: cellMin(entranceCells[0].col, entranceRow).x,
  maxX: cellMin(entranceCells[entranceCells.length - 1].col, entranceRow).x + CELL,
  outerZ: cellMin(0, entranceRow).z + CELL,
  innerZ: cellMin(0, entranceRow).z,
}

/** The player counts as inside once fully past the doorway (so the door can close behind them). */
export function hasEntered(p: Point, radius: number): boolean {
  return p.z < ENTRANCE.innerZ - radius - 0.3
}

const startCell = findCells('P')[0]
/** Player start on the sidewalk, centred on the entrance and facing it (yaw 0 = camera south of the player). */
export const START: Point & { facing: number } = {
  x: (ENTRANCE.minX + ENTRANCE.maxX) / 2,
  z: cellCenter(startCell.col, startCell.row).z,
  facing: Math.PI, // the body looks north (-z), at the building
}

/** Where creatures may appear, all inside the building, away from the entrance. */
export const CREATURE_SPAWNS: Point[] = findCells('C').map((c) => cellCenter(c.col, c.row))

// Deterministic pseudo-random so props are the same in every run.
export function mulberry32(seed: number) {
  return () => {
    seed |= 0
    seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// ---- Lights ----------------------------------------------------------------------------------------------------
// Positions in cell units (fractions allowed: 13.5 = between columns 13 and 14, the middle of a 2-cell corridor).
export type LampKind = 'hanging' | 'broken' | 'street' | 'door'
export type Lamp = Point & { y: number; kind: LampKind; flicker: boolean; outside: boolean }

const lamp = (col: number, row: number, kind: LampKind, flicker = false): Lamp => {
  const outside = kind === 'street' || kind === 'door'
  const x = col * CELL - ORIGIN_X
  const z = row * CELL - ORIGIN_Z
  return { x, z, y: kind === 'street' ? 4.6 : kind === 'door' ? 3.45 : WALL_H - 0.75, kind, flicker, outside }
}

export const LAMPS: Lamp[] = [
  lamp(14, 16.5, 'hanging'), // reception
  lamp(14, 13, 'hanging'), // main corridor, centre
  lamp(5.5, 13, 'hanging', true), // main corridor, west (flickers)
  lamp(22, 13, 'hanging'), // main corridor, east
  lamp(14, 7, 'hanging'), // middle corridor
  lamp(14, 2, 'broken'), // north corridor, centre: dark
  lamp(6, 2, 'hanging'), // north corridor, west
  lamp(21.5, 2, 'hanging'), // north corridor, east
  lamp(2, 8, 'broken'), // west corridor: dark
  lamp(26, 8, 'hanging'), // east corridor
  lamp(8, 5.5, 'hanging'), // room A1
  lamp(8, 9.5, 'broken'), // room A2: dark
  lamp(20, 9.5, 'hanging', true), // room B2 (flickers)
  lamp(20, 5.5, 'broken'), // room B1: dark
  lamp(5, 16.5, 'hanging'), // storage
  lamp(23, 16.5, 'broken'), // office: dark
  lamp(14, 19.4, 'door'), // over the main entrance, outside
  // Street lamps stand near the curb: on the south edge of the near sidewalk, the north edge of the far one.
  ...findCells('F').map((c) => lamp(c.col + 0.5, c.row + (c.row < entranceRow + 4 ? 0.75 : 0.25), 'street')),
]

// ---- Props -----------------------------------------------------------------------------------------------------
// Axis-aligned boxes in world units. They collide with the player; creatures avoid their cells (isWalkable).
export type Box = { x: number; z: number; y: number; w: number; d: number; h: number; rot: number }

export const BOXES: Box[] = (() => {
  const rand = mulberry32(42)
  const out: Box[] = []
  for (const c of findCells('b')) {
    const min = cellMin(c.col, c.row)
    // Push the stack against a neighbouring wall so it never blocks a 2-cell corridor or a doorway.
    const wallW = isSolidChar(cellAt(c.col - 1, c.row))
    const wallE = isSolidChar(cellAt(c.col + 1, c.row))
    const wallN = isSolidChar(cellAt(c.col, c.row - 1))
    const wallS = isSolidChar(cellAt(c.col, c.row + 1))
    // Boxes line up along the main wall of the cell; some are stacked on the previous one.
    const alongX = wallN || wallS || !(wallW || wallE)
    const fromEnd = alongX ? wallE : wallS // start from the corner when there is one
    let cursor = 0.08
    const count = 2 + Math.floor(rand() * 2)
    for (let i = 0; i < count; i++) {
      const w = 0.55 + rand() * 0.3
      const d = 0.5 + rand() * 0.25
      const h = 0.4 + rand() * 0.3
      const prev = out[out.length - 1]
      if (i > 0 && rand() < 0.45 && prev.y === 0) {
        out.push({ x: prev.x, z: prev.z, y: prev.h, w: w * 0.85, d: d * 0.85, h, rot: (rand() - 0.5) * 0.4 })
        continue
      }
      const size = alongX ? w : d
      if (cursor + size > CELL - 0.1) break
      const along = fromEnd ? CELL - cursor - size / 2 : cursor + size / 2
      cursor += size + 0.06
      let x: number
      let z: number
      if (alongX) {
        x = min.x + along
        z = wallS && !wallN ? min.z + CELL - d / 2 - 0.05 : min.z + d / 2 + 0.05
      } else {
        z = min.z + along
        x = wallE && !wallW ? min.x + CELL - w / 2 - 0.05 : min.x + w / 2 + 0.05
      }
      out.push({ x, z, y: 0, w, d, h, rot: (rand() - 0.5) * 0.12 })
    }
  }
  return out
})()

/** Reception desk footprint (the R cells, inset). */
export const DESK = (() => {
  const cells = findCells('R')
  const a = cellMin(cells[0].col, cells[0].row)
  const b = cellMin(cells[cells.length - 1].col, cells[cells.length - 1].row)
  return { minX: a.x + 0.3, maxX: b.x + CELL - 0.15, minZ: a.z + 0.55, maxZ: a.z + CELL - 0.45, h: 1.05 }
})()

export type Aabb = { minX: number; maxX: number; minZ: number; maxZ: number }

/** The player has walked back out onto the sidewalk. */
export function isOutside(p: Point): boolean {
  return p.z > ENTRANCE.outerZ + 0.4
}

/** Every prop the player collides with, besides the walls. */
export const PROP_COLLIDERS: Aabb[] = [
  ...BOXES.filter((b) => b.y === 0).map((b) => ({
    minX: b.x - b.w / 2 - 0.05,
    maxX: b.x + b.w / 2 + 0.05,
    minZ: b.z - b.d / 2 - 0.05,
    maxZ: b.z + b.d / 2 + 0.05,
  })),
  DESK,
  ...PLACED.filter((p) => p.def.collide !== false && !p.tip).map((p) => ({
    minX: p.x - p.hx,
    maxX: p.x + p.hx,
    minZ: p.z - p.hz,
    maxZ: p.z + p.hz,
  })),
  ...LAMPS.filter((l) => l.kind === 'street').map((l) => ({
    minX: l.x - 0.15,
    maxX: l.x + 0.15,
    minZ: l.z - 0.15,
    maxZ: l.z + 0.15,
  })),
]

/** Papers scattered on the interior floor: position, rotation and size. */
export const PAPERS: { x: number; z: number; rot: number; s: number }[] = (() => {
  const rand = mulberry32(99)
  const out: { x: number; z: number; rot: number; s: number }[] = []
  const floor: Cell[] = []
  LEVEL_MAP.forEach((line, row) =>
    [...line].forEach((ch, col) => (ch === '.' || ch === 'C') && floor.push({ col, row })),
  )
  for (let i = 0; i < 70; i++) {
    const c = floor[Math.floor(rand() * floor.length)]
    const min = cellMin(c.col, c.row)
    out.push({ x: min.x + 0.2 + rand() * 1.6, z: min.z + 0.2 + rand() * 1.6, rot: rand() * Math.PI, s: 0.8 + rand() * 0.5 })
  }
  // A few on the sidewalk too.
  for (let i = 0; i < 6; i++) out.push({ x: -20 + rand() * 40, z: 0.5 + rand() * 5, rot: rand() * Math.PI, s: 0.9 })
  return out
})()

// ---- Collision queries -----------------------------------------------------------------------------------------

function pushOutOfAabb(p: Point, radius: number, minX: number, maxX: number, minZ: number, maxZ: number) {
  const cx = Math.max(minX, Math.min(p.x, maxX))
  const cz = Math.max(minZ, Math.min(p.z, maxZ))
  const dx = p.x - cx
  const dz = p.z - cz
  const d2 = dx * dx + dz * dz
  if (d2 >= radius * radius) return
  if (d2 > 1e-8) {
    const d = Math.sqrt(d2)
    p.x = cx + (dx / d) * radius
    p.z = cz + (dz / d) * radius
  } else {
    // Centre inside the box: leave by the nearest side.
    const exits = [p.x - minX, maxX - p.x, p.z - minZ, maxZ - p.z]
    const i = exits.indexOf(Math.min(...exits))
    if (i === 0) p.x = minX - radius
    else if (i === 1) p.x = maxX + radius
    else if (i === 2) p.z = minZ - radius
    else p.z = maxZ + radius
  }
}

/** Moves a circle (the player) out of walls and props. Mutates p. */
export function collideCircle(p: Point, radius: number, entranceClosed: boolean) {
  for (let pass = 0; pass < 2; pass++) {
    const c = worldToCell(p.x, p.z)
    for (let row = c.row - 1; row <= c.row + 1; row++) {
      for (let col = c.col - 1; col <= c.col + 1; col++) {
        if (!isBlocked(col, row, entranceClosed)) continue
        const m = cellMin(col, row)
        pushOutOfAabb(p, radius, m.x, m.x + CELL, m.z, m.z + CELL)
      }
    }
    for (const a of PROP_COLLIDERS) {
      if (Math.abs(p.x - (a.minX + a.maxX) / 2) > 3 || Math.abs(p.z - (a.minZ + a.maxZ) / 2) > 3) continue
      pushOutOfAabb(p, radius, a.minX, a.maxX, a.minZ, a.maxZ)
    }
  }
}

/** True where the camera must not be: inside walls (with padding), above the ceiling or under a lintel. */
export function cameraBlocked(x: number, y: number, z: number, entranceClosed: boolean, pad = 0.28): boolean {
  if (y < 0.25) return true
  // Tall furniture (shelves, wardrobes, whiteboard...) would fill the view from inside.
  for (const p of TALL_PROPS) {
    if (y < p.def.h + 0.1 && Math.abs(x - p.x) < p.hx + 0.12 && Math.abs(z - p.z) < p.hz + 0.12) return true
  }
  for (const [ox, oz] of [
    [0, 0],
    [pad, 0],
    [-pad, 0],
    [0, pad],
    [0, -pad],
  ]) {
    const c = worldToCell(x + ox, z + oz)
    if (isBlocked(c.col, c.row, entranceClosed)) return true
    const ch = cellAt(c.col, c.row)
    if (isInteriorChar(ch) && y > WALL_H - 0.22) return true
    if (ch === 'D' && y > LINTEL_Y - 0.15) return true
    if (ch === 'E' && y > ENTRANCE_TOP - 0.15) return true
  }
  return false
}
