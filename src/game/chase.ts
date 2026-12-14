import { COLS, ROWS, cellCenter, isWalkable, walkableNeighbors, worldToCell, type Cell, type Point } from './level'

// Path-finding for the creatures: breadth-first distance fields over the walkable grid (28 x 27), one per goal cell,
// kept in a small cache. A creature walks downhill on the field of its goal (the player, a hiding place, a random
// cell while it roams).
const UNREACHED = Infinity
const CACHE_SIZE = 16
const fields = new Map<number, Float32Array>()

const index = (col: number, row: number) => row * COLS + col

function fieldTo(col: number, row: number): Float32Array {
  const key = index(col, row)
  const cached = fields.get(key)
  if (cached) {
    fields.delete(key) // keep the most recently used last
    fields.set(key, cached)
    return cached
  }
  const field = new Float32Array(ROWS * COLS).fill(UNREACHED)
  // The goal cell is the seed even when creatures cannot stand on it (a cell with props, the desk side).
  const queue: number[] = [col, row]
  field[key] = 0
  for (let head = 0; head < queue.length; head += 2) {
    const c = queue[head]
    const r = queue[head + 1]
    const d = field[index(c, r)] + 1
    for (const n of walkableNeighbors(c, r)) {
      const i = index(n.col, n.row)
      if (field[i] <= d) continue
      field[i] = d
      queue.push(n.col, n.row)
    }
  }
  fields.set(key, field)
  if (fields.size > CACHE_SIZE) fields.delete(fields.keys().next().value!)
  return field
}

/**
 * Where a creature at `from` should head to reach `goal`: the goal itself when it is in the same or an adjacent cell,
 * otherwise the centre of the neighbouring cell closest to it. Null when unreachable.
 */
export function stepToward(from: Point, goal: Point): Point | null {
  const g = worldToCell(goal.x, goal.z)
  const field = fieldTo(g.col, g.row)
  const c = worldToCell(from.x, from.z)
  const here = field[index(c.col, c.row)]
  if (here <= 1) return goal
  let best: Point | null = null
  let bestD = here
  for (const n of walkableNeighbors(c.col, c.row)) {
    const d = field[index(n.col, n.row)]
    if (d < bestD) {
      bestD = d
      best = cellCenter(n.col, n.row)
    }
  }
  return best
}

/**
 * Grid steps (4-neighbour BFS over walkable cells) from `from` to `to`, using the cached field of the `to` cell.
 * Infinity when there is no way. Several creatures asking about the same target share one field.
 */
export function pathCells(from: Point, to: Point): number {
  const g = worldToCell(to.x, to.z)
  const c = worldToCell(from.x, from.z)
  if (c.col < 0 || c.col >= COLS || c.row < 0 || c.row >= ROWS) return UNREACHED
  return fieldTo(g.col, g.row)[index(c.col, c.row)]
}

/** The way to the player. */
export const chaseTarget = (from: Point, player: Point) => stepToward(from, player)

let walkable: Cell[] | null = null

/** A random walkable cell centre, optionally within `radius` cells (Manhattan) of `near`. */
export function randomWalkable(near?: Point, radius = 3): Point {
  walkable ??= (() => {
    const out: Cell[] = []
    for (let row = 0; row < ROWS; row++) for (let col = 0; col < COLS; col++) if (isWalkable(col, row)) out.push({ col, row })
    return out
  })()
  let pool = walkable
  if (near) {
    const n = worldToCell(near.x, near.z)
    const close = walkable.filter((c) => Math.abs(c.col - n.col) + Math.abs(c.row - n.row) <= radius)
    if (close.length) pool = close
  }
  const c = pool[Math.floor(Math.random() * pool.length)]
  return cellCenter(c.col, c.row)
}
