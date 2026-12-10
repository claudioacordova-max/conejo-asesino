import { COLS, ROWS, cellCenter, walkableNeighbors, worldToCell, type Point } from './level'

// Path-finding for the creatures: a breadth-first distance field from the player's cell over the walkable grid.
// Every creature walks downhill on it. Recomputed only when the player changes cell (the grid is 28 x 27).
const UNREACHED = Infinity
const field = new Float32Array(ROWS * COLS).fill(UNREACHED)
let fieldCol = -1
let fieldRow = -1

const index = (col: number, row: number) => row * COLS + col

function rebuild(col: number, row: number) {
  field.fill(UNREACHED)
  fieldCol = col
  fieldRow = row
  // The player's own cell is the seed even when creatures cannot stand on it (a cell with boxes, the desk side).
  const queue: number[] = [col, row]
  field[index(col, row)] = 0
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
}

/**
 * Where a creature at `from` should head to reach the player at `player`: the player itself when it is in the same
 * or an adjacent cell, otherwise the centre of the neighbouring cell closest to the player. Null when unreachable.
 */
export function chaseTarget(from: Point, player: Point): Point | null {
  const pc = worldToCell(player.x, player.z)
  if (pc.col !== fieldCol || pc.row !== fieldRow) rebuild(pc.col, pc.row)
  const c = worldToCell(from.x, from.z)
  const here = field[index(c.col, c.row)]
  if (here <= 1) return player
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
