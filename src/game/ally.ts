import { stepToward } from './chase'
import { debugLog } from './debug'
import { CELL, COLS, HIDE_SPOTS, KEY_SPOTS, ITEM_SPOTS, PLACED, cellAt, cellCenter, isWalkable, lineOfSight, worldToCell, type Cell, type Point } from './level'
import type { AllyKind, AllyRoom } from './items'
import type { CreatureName } from './perception'
import { ZONES, zoneAt, zoneById, type Exit, type Zone } from './zones'

// The ally (GAME.md, rules «Aliados», stage 17). Pure module (no Three.js, no store), tested in node: the scene
// (src/scene/Ally.tsx) calls allyTick() every frame and draws what `ally` says.
//
//   One ally per run, the fox or the dog, in one of three rooms (items.ts draws them). It stands at a post in its room
//   and moves little. It acts only while the guard is in its room (hidden there too) and an awake, standing enemy is
//   inside the same room, within ALLY.react m and with a free line. It never leaves its room nor goes further than
//   ALLY.leash m from its post. The enemies never attack it.
//   States:
//     guardia       at its post, ready
//     acercandose   a few steps toward the enemy (running), clamped to its room and its leash
//     golpeando     the blow (the fox's swipe, the dog's charge): it lands ALLY.hitTime s after it starts, and only if
//                   the enemy is still in reach and in the room; a hit knocks it down like the knife (combat.ts)
//     volviendo     walking back to its post: after a hit (exhausted, then it rests), after a miss (a short recovery)
//                   or because the guard left the room
//     descansando   at its post, exhausted, until ALLY.rest s after the hit: it protects nobody meanwhile
//     dando         the battery (stage 19): it turns to the guard, a short gesture, and a battery flies to them
//   The battery (GAME.md, «El aliado te da una pila»; once per run, provisional): when the guard is in its room and it
//   sees them (free line, within ALLY.giftReach m, the guard not hidden), it is on guard and no standing enemy is in the
//   room. Busy or resting, it gives it later, as soon as it can. It never interrupts a blow; a threat during the
//   gesture cancels it (the battery waits). Once thrown, the battery arrives whatever happens (ctx.giveCell).
//   It does not always save the guard: an enemy already winding up its blow (combat.ts) may land it first.
//   While it is ready and the guard is in its room, the pack lets one enemy in at a time (pack.ts, gate).

export type AllyState = 'guardia' | 'acercandose' | 'golpeando' | 'volviendo' | 'descansando' | 'dando'

/** Live-tunable numbers (the developer mode edits this object). (diseñador) = GAME.md, Números. */
export const ALLY = {
  react: 5, // m: an enemy this close (and in the room, free line) sets it off (diseñador)
  leash: 3, // m: never further than this from its post (diseñador)
  hitTime: 0.5, // s from the start of the blow to the hit: frame 15 of the 0.8 s attack clip (diseñador: about 0.5)
  attackTime: 0.8, // s: the attack clip, played once
  rest: 20, // s exhausted after a hit, counted from the hit (diseñador)
  strikeAt: 1.4, // m: close enough to start the blow (agent, provisional)
  hitReach: 1.9, // m: the blow lands if the enemy is still this close (agent, provisional)
  missRecover: 3, // s after a missed blow before it is ready again; no long rest (agent, provisional)
  runSpeed: 3.4, // m/s toward the enemy (agent, provisional)
  walkSpeed: 1.4, // m/s back to its post (agent, provisional)
  giftReach: 6, // m: it sees the guard to give the battery (encargo)
  giftGesture: 0.8, // s: turn and gesture (agent, provisional)
  giftThrow: 0.4, // s into the gesture the battery leaves its hand
  giftFlight: 0.55, // s for the battery to reach the guard
}

/** The ally's battery (stage 19): once per run. */
export const gift = {
  given: false, // the guard has it
  pending: false, // the guard came in while it was busy or resting: it gives it as soon as it can
  startAt: null as number | null, // the gesture started
  flyAt: null as number | null, // the battery left its hand
  from: { x: 0, z: 0 } as Point, // where it left from
  force: false, // developer mode: give it now
  last: '' as string,
}

export type AllyEnemy = Point & { name: CreatureName; standing: boolean } // standing = awake and not knocked down

export type AllyContext = {
  now: number
  dt: number
  guardZone: string | null // the zone of the guard (of the hiding place's entry while hidden)
  guard: Point
  enemies: AllyEnemy[]
  knockDown: (name: CreatureName, now: number) => void // the knife's knock-down (combat.ts stunnedUntil)
  guardHidden?: boolean // hidden does not count for the battery
  giveCell?: () => void // the battery reaches the guard (the store's pickBattery); without it, no battery
}

export const ally = {
  kind: 'zorro' as AllyKind,
  room: 'A1' as AllyRoom,
  post: { x: 0, z: 0 } as Point,
  postFacing: 0, // radians around Y, 0 = +z: toward the middle of the room
  x: 0,
  z: 0,
  facing: 0,
  state: 'guardia' as AllyState,
  target: null as CreatureName | null,
  strikeAt: -Infinity, // when the current or last blow started
  resolved: true, // the current blow already checked for a hit
  longRest: false, // volviendo after a hit (then descansando)
  readyAt: 0, // descansando / short recovery: when it is ready again
  moving: 0, // m/s this frame (for the animation)
  hits: 0,
  misses: 0,
  last: '' as string, // last event, for the developer mode
}

/** What the pack needs (pack.ts, gate): the ally's room and whether it is ready to protect. */
export const allyStatus = { room: null as string | null, holds: false }

/** The ally's blow and its hit, for the sound engine (src/audio). Nothing listens in node tests. */
export const allyHooks: {
  onStrike: ((kind: AllyKind, at: Point, now: number) => void) | null
  onHit: ((kind: AllyKind, target: CreatureName, at: Point, now: number) => void) | null
} = { onStrike: null, onHit: null }

const dist = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.z - b.z)
const ckey = (c: Cell) => c.row * COLS + c.col
const LABEL: Record<AllyKind, string> = { zorro: 'zorro', perro: 'perro' }
const BLOW: Record<AllyKind, string> = { zorro: 'zarpazo', perro: 'embestida' }

// ---- Posts -----------------------------------------------------------------------------------------------------------

/**
 * The post of each room: a walkable cell far from the doorways, the furniture, the hiding places and the key tables,
 * that blocks no way (the room stays connected without it, and every exit reachable). Computed once from the map;
 * the node tests check the result.
 */
export function postCell(zoneId: string, why?: (c: Cell, reason: string) => void): Cell {
  const z = zoneById(zoneId)
  if (!z) throw new Error(`no zone ${zoneId}`)
  const own = new Set(z.cells.map(ckey))
  const props = PLACED.filter((p) => !p.tip && p.def.collide !== false)
  const finds = [...KEY_SPOTS, ...ITEM_SPOTS]
  let best: Cell | null = null
  let bestScore = -Infinity
  for (const c of z.cells) {
    const p = cellCenter(c.col, c.row)
    if (!stillConnected(z, own, c)) {
      why?.(c, 'blocks a way')
      continue
    }
    const toExit = Math.min(...z.exits.flatMap((e) => e.cells.map((x) => Math.abs(x.col - c.col) + Math.abs(x.row - c.row))))
    // Clearance from props: distance from the cell centre to the nearest footprint edge.
    let toProp = Infinity
    for (const q of props) {
      const dx = Math.max(0, Math.abs(p.x - q.x) - q.hx)
      const dz = Math.max(0, Math.abs(p.z - q.z) - q.hz)
      toProp = Math.min(toProp, Math.hypot(dx, dz))
    }
    const toHide = Math.min(...HIDE_SPOTS.map((h) => dist(h.entry, p)))
    const toFind = Math.min(...finds.map((f) => dist(f, p)))
    if (toExit < 2 || toHide < 1.5 || toFind < 1.2 || toProp < 0.4) {
      why?.(c, `too close: exit ${toExit}, hide ${toHide.toFixed(1)}, find ${toFind.toFixed(1)}, prop ${toProp.toFixed(2)}`)
      continue
    }
    // A cell with fewer free neighbours is out of the way (against a wall or in a corner of the room).
    const free = [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ].filter(([dc, dr]) => own.has(ckey({ col: c.col + dc, row: c.row + dr }))).length
    const score = Math.min(toExit, 4) * 2 + Math.min(toProp, 1.2) * 3 + Math.min(toHide, 4) + Math.min(toFind, 3) - free * 0.6
    if (score > bestScore) {
      bestScore = score
      best = c
    }
  }
  if (!best) throw new Error(`no post in ${zoneId}`)
  return best
}

/**
 * Without cell `c`, every part of the room that matters stays connected: the cells by the exits, the hiding places'
 * entries and the places where finds can lie. (A dead-end nook behind the post with nothing in it may be cut off.)
 */
function stillConnected(z: Zone, own: Set<number>, c: Cell): boolean {
  const rest = z.cells.filter((x) => x.col !== c.col || x.row !== c.row)
  if (!rest.length) return false
  const near = (x: Cell, p: Point) => {
    const q = worldToCell(p.x, p.z)
    return Math.abs(q.col - x.col) + Math.abs(q.row - x.row) <= 1
  }
  const matters = rest.filter(
    (x) =>
      z.exits.some((e: Exit) => e.cells.some((y) => Math.abs(y.col - x.col) + Math.abs(y.row - x.row) === 1)) ||
      HIDE_SPOTS.some((h) => near(x, h.entry)) ||
      ITEM_SPOTS.some((f) => near(x, f)),
  )
  // Inside the room: cells that matter and were joined stay joined (a room may already be split by its furniture,
  // like the archive's table: then each part is checked on its own).
  const before = components(own, null)
  const after = components(own, c)
  for (const a of matters)
    for (const b of matters) if (before.get(ckey(a)) === before.get(ckey(b)) && after.get(ckey(a)) !== after.get(ckey(b))) return false
  return true
}

/** Component label of each cell of `own` (4-neighbours inside the set), leaving out `skip`. */
function components(own: Set<number>, skip: Cell | null): Map<number, number> {
  const label = new Map<number, number>()
  const skipK = skip ? ckey(skip) : -1
  let next = 0
  for (const k0 of own) {
    if (k0 === skipK || label.has(k0)) continue
    const id = next++
    label.set(k0, id)
    const stack = [k0]
    while (stack.length) {
      const k = stack.pop()!
      for (const d of [1, -1, COLS, -COLS]) {
        const n = k + d
        if (!own.has(n) || n === skipK || label.has(n)) continue
        if ((d === 1 || d === -1) && Math.floor(n / COLS) !== Math.floor(k / COLS)) continue
        label.set(n, id)
        stack.push(n)
      }
    }
  }
  return label
}

const POSTS = new Map<string, Cell>()
export function postOf(zoneId: string): Point {
  let c = POSTS.get(zoneId)
  if (!c) POSTS.set(zoneId, (c = postCell(zoneId)))
  return cellCenter(c.col, c.row)
}

// ---- The drawn face by the door ----------------------------------------------------------------------------------------

export type FaceSpot = { x: number; z: number; nx: number; nz: number; door: Cell; zone: string }

/**
 * Where the ally's drawn face hangs: on the corridor side of the wall beside the room's busiest doorway (the one most
 * shortest paths between the zones pass through), on a plain wall cell (no closed-door decoration). (nx, nz) is the
 * wall's outward normal, toward the corridor.
 */
export function faceSpot(zoneId: string): FaceSpot {
  const z = zoneById(zoneId)!
  const doors = z.exits.filter((e) => e.door)
  const use = new Map<string, number>()
  for (const e of doors) use.set(e.id, 0)
  // Busiest doorway: walk the shortest path between every pair of zone addresses and count the crossings.
  for (const a of ZONES)
    for (const b of ZONES) {
      if (a === b) continue
      let p = a.anchor
      for (let i = 0; i < 60; i++) {
        const t = stepToward(p, b.anchor)
        if (!t || dist(t, p) < 1e-3) break
        const c = worldToCell(t.x, t.z)
        for (const e of doors) if (e.cells.some((x) => x.col === c.col && x.row === c.row)) use.set(e.id, use.get(e.id)! + 1)
        if (dist(t, b.anchor) < 0.1) break
        p = t
      }
    }
  const busiest = doors.slice().sort((x, y) => use.get(y.id)! - use.get(x.id)! || x.id.localeCompare(y.id))[0]
  const d = busiest.postCell
  // The doorway's outside: the neighbour that is not in the room.
  const sides = [
    [1, 0],
    [-1, 0],
    [0, 1],
    [0, -1],
  ]
  let out = sides[0]
  for (const s of sides) {
    const n = { col: d.col + s[0], row: d.row + s[1] }
    if (isWalkable(n.col, n.row) && zoneAt(cellCenter(n.col, n.row)) !== z) out = s
  }
  // The wall cells beside the doorway, along the wall: a plain wall ('#') whose outer side is open floor.
  const along = out[0] === 0 ? [[1, 0], [-1, 0]] : [[0, 1], [0, -1]]
  let wall: Cell | null = null
  for (const a of along) {
    const w = { col: d.col + a[0], row: d.row + a[1] }
    const front = { col: w.col + out[0], row: w.row + out[1] }
    if (cellAt(w.col, w.row) === '#' && '.CD'.includes(cellAt(front.col, front.row))) {
      wall = w
      break
    }
  }
  wall ??= { col: d.col + along[0][0], row: d.row + along[0][1] }
  const c = cellCenter(wall.col, wall.row)
  // On the wall's outer face, a little toward the doorway so it reads as «this door».
  const toward = { x: (d.col - wall.col) * 0.25, z: (d.row - wall.row) * 0.25 }
  return {
    x: c.x + (out[0] * CELL) / 2 + toward.x,
    z: c.z + (out[1] * CELL) / 2 + toward.z,
    nx: out[0],
    nz: out[1],
    door: d,
    zone: z.id,
  }
}

// ---- Run -------------------------------------------------------------------------------------------------------------

/** A fresh ally for a new run. */
export function resetAlly(kind: AllyKind, room: AllyRoom) {
  const post = postOf(room)
  const z = zoneById(room)!
  ally.kind = kind
  ally.room = room
  ally.post = post
  ally.postFacing = Math.atan2(z.anchor.x - post.x, z.anchor.z - post.z)
  if (dist(z.anchor, post) < 0.5) ally.postFacing = 0
  ally.x = post.x
  ally.z = post.z
  ally.facing = ally.postFacing
  ally.state = 'guardia'
  ally.target = null
  ally.strikeAt = -Infinity
  ally.resolved = true
  ally.longRest = false
  ally.readyAt = 0
  ally.moving = 0
  ally.hits = 0
  ally.misses = 0
  ally.last = ''
  allyStatus.room = room
  allyStatus.holds = true
  gift.given = false
  gift.pending = false
  gift.startAt = null
  gift.flyAt = null
  gift.force = false
  gift.last = ''
}

/** Ready to protect: at its post, stepping out, striking, or walking back without being exhausted. */
export const allyReady = () =>
  ally.state === 'guardia' || ally.state === 'acercandose' || ally.state === 'golpeando' || (ally.state === 'volviendo' && !ally.longRest) || ally.state === 'dando'

/** Whether an enemy can set the ally off: standing, in the room, within ALLY.react m and in sight. */
export function threat(e: AllyEnemy, from: Point = ally): boolean {
  if (!e.standing) return false
  if (zoneAt(e)?.id !== ally.room) return false
  if (dist(e, from) > ALLY.react) return false
  return lineOfSight(from, e)
}

function log(now: number, text: string) {
  ally.last = text
  debugLog(now, () => `${LABEL[ally.kind]}: ${text}`)
}

function setState(s: AllyState, now: number, why: string) {
  if (ally.state === s) return
  ally.state = s
  log(now, why)
}

/** One frame of the ally. */
export function allyTick(ctx: AllyContext) {
  const { now, dt } = ctx
  const guardIn = ctx.guardZone === ally.room
  ally.moving = 0
  const byName = (n: CreatureName | null) => ctx.enemies.find((e) => e.name === n)
  giftFlight(ctx)

  // The blow runs its course whatever happens: the hit lands at ALLY.hitTime, the clip ends at ALLY.attackTime.
  if (ally.state === 'golpeando') {
    const t = byName(ally.target)
    if (t) face(t, dt, 14)
    if (!ally.resolved && now - ally.strikeAt >= ALLY.hitTime) {
      ally.resolved = true
      const hit = !!t && t.standing && zoneAt(t)?.id === ally.room && dist(t, ally) <= ALLY.hitReach
      if (hit) {
        ctx.knockDown(t.name, now)
        ally.hits++
        ally.longRest = true
        ally.readyAt = now + ALLY.rest
        log(now, `derriba al ${t.name} (${BLOW[ally.kind]}); descansa ${ALLY.rest} s`)
        allyHooks.onHit?.(ally.kind, t.name, { x: t.x, z: t.z }, now)
      } else {
        ally.misses++
        ally.longRest = false
        ally.readyAt = now + ALLY.missRecover
        log(now, `falla el ${BLOW[ally.kind]}${t ? ` (el ${t.name} ${t.standing ? 'se apartó' : 'ya estaba en el suelo'})` : ''}; se repone ${ALLY.missRecover} s`)
      }
    }
    if (now - ally.strikeAt >= ALLY.attackTime) {
      ally.target = null
      setState('volviendo', now, ally.longRest ? 'vuelve a su puesto, agotado' : 'vuelve a su puesto')
    }
    finish()
    return
  }

  if (ally.state === 'descansando') {
    face(postLook(), dt, 4)
    if (now >= ally.readyAt) {
      ally.longRest = false
      setState('guardia', now, 'descansó: listo de nuevo')
    }
    finish()
    return
  }

  // Ready (or walking back from a miss): pick or keep a target while the guard is in the room.
  const recovering = ally.state === 'volviendo' && now < ally.readyAt
  if (ally.state !== 'volviendo' || (!ally.longRest && !recovering)) {
    let t = guardIn ? byName(ally.target) : undefined
    if (t && !threat(t)) t = undefined
    if (!t && guardIn) {
      const cands = ctx.enemies.filter((e) => threat(e))
      // The most dangerous first: the closest to the guard, then the closest to the ally.
      cands.sort((a, b) => dist(a, ctx.guard) - dist(b, ctx.guard) || dist(a, ally) - dist(b, ally))
      t = cands[0]
    }
    if (t) {
      if (ally.state === 'dando') cancelGift(now, 'deja la pila para después: entró el ' + t.name)
      if (ally.target !== t.name || ally.state !== 'acercandose') {
        ally.target = t.name
        setState('acercandose', now, `se acerca al ${t.name}`)
      }
      if (dist(t, ally) <= ALLY.strikeAt) {
        ally.strikeAt = now
        ally.resolved = false
        ally.state = 'golpeando'
        log(now, `${BLOW[ally.kind]} al ${t.name}`)
        allyHooks.onStrike?.(ally.kind, { x: ally.x, z: ally.z }, now)
        face(t, dt, 30)
        finish()
        return
      }
      moveToward(approachPoint(t), ALLY.runSpeed, dt)
      face(t, dt, 10)
      finish()
      return
    }
    if (ally.state === 'acercandose') {
      ally.target = null
      setState('volviendo', now, guardIn ? 'ya no hay a quién golpear, vuelve' : 'saliste de la sala, vuelve a su puesto')
    }
  }

  // The battery: the gesture, or start it when the guard can be given it.
  if (ally.state === 'dando') {
    giftGesture(ctx)
    finish()
    return
  }
  if (ctx.giveCell && !gift.given && gift.flyAt === null && ally.state === 'guardia' && canGift(ctx)) {
    gift.startAt = now
    setState('dando', now, gift.pending ? 'ya puede: te da la pila' : 'te ve: te da una pila')
    giftGesture(ctx)
    finish()
    return
  }

  // Back to the post; once there, rest (after a hit) or stand guard.
  if (ally.state === 'volviendo') {
    if (dist(ally, ally.post) > 0.05) {
      moveToward(ally.post, ALLY.walkSpeed, dt)
      if (ally.moving > 0) faceDir(dt)
    } else if (ally.longRest) setState('descansando', now, `descansa (${Math.max(0, ally.readyAt - now).toFixed(0)} s)`)
    else if (now >= ally.readyAt) setState('guardia', now, 'en su puesto, listo')
  } else face(postLook(), dt, 4)
  finish()
}

/** The ally sees the guard for the battery: in its room, not hidden, within ALLY.giftReach m and a free line. */
export function giftSees(ctx: Pick<AllyContext, 'guardZone' | 'guard' | 'guardHidden'>): boolean {
  if (ctx.guardHidden || ctx.guardZone !== ally.room) return false
  if (dist(ctx.guard, ally) > ALLY.giftReach) return false
  return lineOfSight(ally, ctx.guard)
}
/** ...and no standing enemy is in the room. */
export function canGift(ctx: AllyContext): boolean {
  if (!giftSees(ctx)) return false
  return !ctx.enemies.some((e) => e.standing && zoneAt(e)?.id === ally.room)
}

/** Busy or resting while the guard is there to be seen: remember to give it later. */
function notePending(ctx: AllyContext) {
  if (gift.given || gift.pending || gift.flyAt !== null || !ctx.giveCell) return
  if (ally.state !== 'guardia' && ally.state !== 'dando' && giftSees(ctx)) {
    gift.pending = true
    gift.last = 'te vio, pero está ocupado: te la dará después'
  }
}

function giftGesture(ctx: AllyContext) {
  const { now, dt } = ctx
  face(ctx.guard, dt, 10)
  const t = now - (gift.startAt ?? now)
  if (gift.flyAt === null && t >= ALLY.giftThrow) {
    // The guard left its sight or hid before the throw: it waits for the next chance.
    if (!giftSees(ctx)) {
      cancelGift(now, 'saliste de su vista antes de dártela')
      return
    }
    gift.flyAt = now
    gift.from = { x: ally.x, z: ally.z }
    gift.last = 'lanza la pila'
    log(now, 'te lanza la pila')
  }
  if (t >= ALLY.giftGesture) {
    gift.startAt = null
    setState('guardia', now, 'de vuelta en su puesto')
  }
}

function cancelGift(now: number, why: string) {
  if (gift.flyAt !== null) return
  gift.startAt = null
  gift.pending = true
  gift.last = why
  ally.state = 'guardia'
  log(now, why)
}

/** The battery in the air: it reaches the guard ALLY.giftFlight s after the throw. */
function giftFlight(ctx: AllyContext) {
  notePending(ctx)
  if (gift.force && !gift.given && gift.flyAt === null && ctx.giveCell) {
    // Developer mode: thrown now, whatever it is doing.
    gift.flyAt = ctx.now
    gift.from = { x: ally.x, z: ally.z }
    gift.last = 'lanza la pila (forzado)'
    log(ctx.now, 'te lanza la pila (forzado)')
  }
  gift.force = false
  if (gift.flyAt === null || ctx.now - gift.flyAt < ALLY.giftFlight) return
  gift.flyAt = null
  gift.given = true
  gift.pending = false
  gift.last = 'te dio la pila'
  log(ctx.now, 'la pila te llega')
  ctx.giveCell?.()
}

function finish() {
  allyStatus.room = ally.room
  allyStatus.holds = allyReady()
}

const postLook = (): Point => ({ x: ally.post.x + Math.sin(ally.postFacing), z: ally.post.z + Math.cos(ally.postFacing) })

/** Where to step toward an enemy: as close as the leash allows, on a walkable cell of the room. */
export function approachPoint(e: Point): Point {
  const d = dist(e, ally.post)
  const k = d > ALLY.leash ? ALLY.leash / d : 1
  const want = { x: ally.post.x + (e.x - ally.post.x) * k, z: ally.post.z + (e.z - ally.post.z) * k }
  if (fits(want)) return want
  // The nearest walkable cell centre of the room within the leash, closest to the enemy.
  const z = zoneById(ally.room)!
  let best: Point = ally.post
  let bestD = dist(ally.post, e)
  for (const c of z.cells) {
    const p = cellCenter(c.col, c.row)
    if (dist(p, ally.post) > ALLY.leash) continue
    const dd = dist(p, e)
    if (dd < bestD) {
      bestD = dd
      best = p
    }
  }
  return best
}

/** A point the ally may stand on: in its room, on a walkable cell, within its leash. */
export function fits(p: Point): boolean {
  if (dist(p, ally.post) > ALLY.leash + 1e-6) return false
  const c = worldToCell(p.x, p.z)
  return isWalkable(c.col, c.row) && zoneAt(p)?.id === ally.room
}

let lastStep = { x: 0, z: 0 }

/** Moves along the grid toward `goal`, never out of the room nor beyond the leash. */
function moveToward(goal: Point, speed: number, dt: number) {
  const t = stepToward(ally, goal) ?? goal
  const mx = t.x - ally.x
  const mz = t.z - ally.z
  const len = Math.hypot(mx, mz)
  if (len < 1e-4) return
  const step = Math.min(len, speed * dt)
  let nx = ally.x + (mx / len) * step
  let nz = ally.z + (mz / len) * step
  const d = Math.hypot(nx - ally.post.x, nz - ally.post.z)
  if (d > ALLY.leash) {
    nx = ally.post.x + ((nx - ally.post.x) * ALLY.leash) / d
    nz = ally.post.z + ((nz - ally.post.z) * ALLY.leash) / d
  }
  if (!fits({ x: nx, z: nz })) return
  lastStep = { x: nx - ally.x, z: nz - ally.z }
  ally.moving = Math.hypot(lastStep.x, lastStep.z) / Math.max(dt, 1e-6)
  ally.x = nx
  ally.z = nz
}

function turn(to: number, dt: number, rate: number) {
  const diff = Math.atan2(Math.sin(to - ally.facing), Math.cos(to - ally.facing))
  ally.facing += diff * Math.min(1, rate * dt)
}
function face(p: Point, dt: number, rate: number) {
  if (dist(p, ally) > 0.05) turn(Math.atan2(p.x - ally.x, p.z - ally.z), dt, rate)
}
function faceDir(dt: number) {
  turn(Math.atan2(lastStep.x, lastStep.z), dt, 8)
}
