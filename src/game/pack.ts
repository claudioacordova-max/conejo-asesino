import { allyStatus } from './ally'
import { pathCells, stepToward } from './chase'
import { debugLog } from './debug'
import { CELL, COLS, ROWS, cellAt, cellCenter, walkableNeighbors, worldToCell, type Cell, type Point } from './level'
import { PARAMS, brains, modeHooks, setMode, startSearch, type Brain, type CreatureName, type Role } from './perception'
import {
  DOOR_WATCH,
  DOOR_WATCH_LOOK,
  ZONES,
  cellsToExit,
  isExitCell,
  randomCellIn,
  zoneAt,
  zoneById,
  zoneOfCell,
  type Exit,
  type Zone,
} from './zones'

// The pack (GAME.md, rule «Coordinación», stage 15). Pure module (no Three.js, no store): the creatures call
// packTick() every frame (it runs once per game time) and read their role from their brain.
//
//   Shared sighting: when a creature detects the guard (enters a hunt seeing them) it shrieks and calls; from then on
//   every awake, standing creature knows the guard's position and heading. It refreshes while any of them sees the
//   guard and expires PACK.forget s after the last look. Hearing and the beam spot stay individual: only detection is
//   shared (a suspicion is not).
//   Roles while the sighting is fresh, dealt by path distance every PACK.assignEvery s or when who sees changes:
//     cazadora     the one that sees the guard, or the closest to the sighting: hunts as before
//     cortadora    runs ahead to a cell on the guard's predicted way (toward the key, the door, or straight on) that it
//                  reaches before the guard, preferring doorways and corridor mouths
//     bloqueadora  goes to another exit of the guard's zone, waits PACK.blockWait s there, then walks in
//     vigia        the bear once the guard holds the key: watches the main door from the reception
//   Fairness: no two creatures share a target or a doorway, and never every exit of the guard's zone is taken; a zone
//   with a single exit is not blocked and nobody cuts within PACK.singleExitGap cells of it: only the hunter goes in.
//   Distributed search: when the hunter reaches the last point without seeing the guard, or the sighting expires, each
//   creature checks a different zone around the last point (the nearest zones by path, without repeats), then patrols;
//   patrols prefer zones nobody else is in or heading to.
//   Hidden and unseen: after searching, the creatures near the hiding place walk off to different far zones (a window
//   to slip out); the bear and the cat check only one hiding place of their kind per hide (the nearest they pass).
//   The ally's room (stage 17, rule «Aliados»; see the gate below): while the ally is ready and the guard is in its
//   room, one standing enemy at a time may be in it; the others wait outside, never closing every exit.

export const PACK = {
  forget: 10, // s without seeing the guard before the shared sighting expires (diseñador)
  assignEvery: 0.5, // s between role deals (also dealt at once when who sees the guard changes)
  blockWait: 6, // s a blocker waits at its exit before walking in
  routeCells: 14, // cells of the guard's predicted way a cutter considers
  cutMargin: 0.5, // s a cutter must beat the guard by
  doorPenalty: 6, // cost (cells) of a target that uses the hunter's doorway
  commitDist: 4, // m: a creature that sees the guard this close keeps hunting instead of taking another role
  singleExitGap: 3, // cells: with a single exit, no cutter this close to it
  leaveCells: 9, // cells: with the guard hidden and unseen, creatures this close walk off beyond it
  guardSpeed: 3, // m/s: the slowest guard speed assumed for the race to a cut cell
}

export type Sighting = Point & {
  vx: number // m/s, smoothed
  vz: number
  dx: number // unit heading (the last clear one)
  dz: number
  speed: number
  firstAt: number
  seenAt: number // last time any creature saw the guard
  by: CreatureName // who saw them last
  zone: string | null
  lost: boolean // the hunter reached the last point and found nothing: the pack searches
}

export type RoleInfo = {
  role: Role
  goal: Point
  target: string // for the log and the developer mode: «caza», «corta en (x, z)»...
  exit: string | null // the exit of the guard's zone this role takes, if any
  arrivedAt: number | null // blockers: when it reached its exit
  entered: boolean // blockers: done waiting, walks in
}

export const NAMES: CreatureName[] = ['conejo', 'gato', 'oso']

export const pack = {
  sighting: null as Sighting | null,
  hunter: null as CreatureName | null,
  roles: {} as Partial<Record<CreatureName, RoleInfo>>,
  route: [] as Cell[], // the guard's predicted way (cells), for the developer mode
  routeKind: '' as string,
  lastAssign: -Infinity,
  seers: '',
  hunterExit: null as string | null,
  closedExits: [] as string[], // exits of the guard's zone some creature takes
  search: {} as Partial<Record<CreatureName, string>>, // zone each creature checks in the distributed search
  searchCentre: null as Point | null,
  hide: null as null | { entry: Point; zone: string | null; at: number; left: Partial<Record<CreatureName, string>> },
  checked: {} as Partial<Record<CreatureName, boolean>>, // the bear and the cat: hiding place checked this hide
  lastTick: -1,
}

/** The shout that calls the pack, for the sound engine. */
export const packHooks: { onShout: ((name: CreatureName, at: Point, now: number) => void) | null } = { onShout: null }

export function resetPack() {
  pack.sighting = null
  pack.hunter = null
  pack.roles = {}
  pack.route = []
  pack.routeKind = ''
  pack.lastAssign = -Infinity
  pack.seers = ''
  pack.hunterExit = null
  pack.closedExits = []
  pack.search = {}
  pack.searchCentre = null
  pack.hide = null
  pack.checked = {}
  pack.lastTick = -1
  clearGate()
}

export type PackContext = {
  now: number
  player: Point
  hideEntry: Point | null // the hiding place's entry while the guard is hidden
  hasKey: boolean
  objective: Point | null // where the guard is probably heading: the key, or the main door with it
  guardSpeed: number
  speeds: Record<CreatureName, number> // hunting speeds
}

const fmt = (p: Point) => `(${p.x.toFixed(1)}, ${p.z.toFixed(1)})`
const copy = (p: Point): Point => ({ x: p.x, z: p.z })
const dist = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.z - b.z)
const ckey = (c: Cell) => c.row * 1000 + c.col
const manhattan = (a: Cell, b: Cell) => Math.abs(a.col - b.col) + Math.abs(a.row - b.row)
const at = (c: Cell) => cellCenter(c.col, c.row)

function minBy<T>(xs: T[], f: (x: T) => number): T {
  let best = xs[0]
  let bestV = f(best)
  for (const x of xs.slice(1)) {
    const v = f(x)
    if (v < bestV) {
      bestV = v
      best = x
    }
  }
  return best
}

const awakeNames = () => NAMES.filter((n) => brains[n] && brains[n].mode !== 'sleep' && brains[n].mode !== 'stun')
const isCalm = (b: Brain) => b.mode === 'patrol' || b.mode === 'suspect' || b.mode === 'search'

function clearRole(n: CreatureName) {
  const b = brains[n]
  if (b) {
    b.role = null
    b.roleGoal = null
    b.lookAt = null
  }
  delete pack.roles[n]
}

// ---- Tick ------------------------------------------------------------------------------------------------------------

/** One step of the pack; the creatures call it every frame and it runs once per game time. */
export function packTick(ctx: PackContext) {
  if (ctx.now === pack.lastTick) return
  pack.lastTick = ctx.now
  const { now, player } = ctx

  // Hiding: a new hide starts a fresh window and fresh checks.
  if (ctx.hideEntry) {
    if (!pack.hide) pack.hide = { entry: copy(ctx.hideEntry), zone: zoneAt(ctx.hideEntry)?.id ?? null, at: now, left: {} }
  } else if (pack.hide) {
    pack.hide = null
    pack.checked = {}
  }
  gateTick(ctx)

  const awake = awakeNames()
  const seers = awake.filter((n) => brains[n]!.mode === 'hunt' && brains[n]!.sees)
  let forced = false
  let s = pack.sighting

  if (seers.length) {
    const by = minBy(seers, (n) => dist(brains[n]!, player))
    if (!s || s.lost) {
      s = pack.sighting = {
        ...copy(player),
        vx: 0,
        vz: 0,
        dx: 0,
        dz: 0,
        speed: 0,
        firstAt: now,
        seenAt: now,
        by,
        zone: zoneAt(player)?.id ?? null,
        lost: false,
      }
      pack.search = {}
      pack.searchCentre = null
      pack.hunter = by
      debugLog(now, () => `${by}: grita y avisa a la manada (te vio en ${fmt(player)})`)
      packHooks.onShout?.(by, copy(brains[by]!), now)
      forced = true
    } else {
      const dt = now - s.seenAt
      if (dt > 0) {
        const k = Math.min(1, dt / 0.4)
        s.vx += ((player.x - s.x) / dt - s.vx) * k
        s.vz += ((player.z - s.z) / dt - s.vz) * k
      }
      s.speed = Math.hypot(s.vx, s.vz)
      if (s.speed > 0.4) {
        s.dx = s.vx / s.speed
        s.dz = s.vz / s.speed
      }
      s.x = player.x
      s.z = player.z
      s.seenAt = now
      s.by = by
      s.zone = zoneAt(player)?.id ?? s.zone
    }
    // Every awake creature knows the sighting: the calm ones join the hunt (quietly: only the first one shrieked).
    modeHooks.quiet = true
    for (const n of awake) {
      const b = brains[n]!
      if (!isCalm(b)) continue
      b.searchZone = null
      setMode(n, b, 'hunt', now, 'oye el aviso y se une a la caza')
      forced = true
    }
    modeHooks.quiet = false
    for (const n of awake) {
      const b = brains[n]!
      if (b.mode === 'hunt' && !b.sees) b.lastKnown = copy(s)
    }
    const key = seers.slice().sort().join()
    if (key !== pack.seers) forced = true
    pack.seers = key
  } else {
    pack.seers = ''
    if (s && !s.lost) {
      const hunting = awake.filter((n) => brains[n]!.mode === 'hunt')
      const h = pack.hunter ? brains[pack.hunter] : undefined
      if (!hunting.length || (h && h.mode === 'search')) lose(now, s, 'te perdió de vista')
      else if (!h || h.mode !== 'hunt') forced = true // the hunter was stabbed or went to pull the guard out
    }
    if (s && now - s.seenAt > PACK.forget) {
      debugLog(now, 'avistamiento caducado')
      if (!s.lost) lose(now, s, 'nadie te ve hace 10 s')
      s = pack.sighting = null
      pack.hunter = null
    }
  }

  const active = !!s && !s.lost
  for (const n of NAMES) if (!active || brains[n]?.mode !== 'hunt') if (pack.roles[n] || brains[n]?.role) clearRole(n)
  if (!active) {
    pack.closedExits = []
    pack.hunterExit = null
    pack.route = []
    return
  }
  if (forced || now - pack.lastAssign >= PACK.assignEvery) assignRoles(ctx)
  updateBlockers(now)
  if (gate.active) keepFair(zoneById(gate.zone)!) // the deal may have taken an exit: still one free
}

function lose(now: number, s: Sighting, why: string) {
  s.lost = true
  debugLog(now, () => `la manada ${why}: búsqueda repartida desde ${fmt(s)}`)
  for (const n of NAMES) clearRole(n)
  pack.closedExits = []
  pack.hunterExit = null
  distributeSearch(s, now)
}

// ---- Roles -----------------------------------------------------------------------------------------------------------

type Pick = { role: Role; goal: Point; target: string; exit: Exit | null; cell: Cell | null; cost: number }

/** Deals the roles for the current sighting. Exported for the node tests. */
export function assignRoles(ctx: PackContext) {
  const s = pack.sighting
  if (!s) return
  pack.lastAssign = ctx.now
  const P = copy(s)
  const members = NAMES.filter((n) => brains[n]?.mode === 'hunt')
  if (!members.length) return
  const zone = zoneAt(P)
  const exits = zone?.exits ?? []
  const next: Partial<Record<CreatureName, RoleInfo>> = {}
  const b = (n: CreatureName) => brains[n]!

  // The hunter: the one that sees the guard (kept if it still does), else the closest by path to the sighting.
  const seers = members.filter((n) => b(n).sees)
  const hunter =
    seers.length > 0
      ? pack.hunter && seers.includes(pack.hunter)
        ? pack.hunter
        : minBy(seers, (n) => dist(b(n), ctx.player))
      : pack.hunter && members.includes(pack.hunter)
        ? pack.hunter
        : minBy(members, (n) => pathCells(b(n), P))
  pack.hunter = hunter
  const hunters = [hunter, ...seers.filter((n) => n !== hunter && dist(b(n), ctx.player) < PACK.commitDist)]
  for (const h of hunters)
    next[h] = { role: 'cazadora', goal: b(h).lastKnown ?? P, target: 'te caza', exit: null, arrivedAt: null, entered: false }
  let rest = members.filter((n) => !hunters.includes(n))

  // With the key, the bear watches the main door.
  if (ctx.hasKey && rest.includes('oso')) {
    next.oso = { role: 'vigia', goal: DOOR_WATCH, target: 'vigila la puerta principal', exit: null, arrivedAt: null, entered: false }
    rest = rest.filter((n) => n !== 'oso')
  }

  // A blocker that already walked in keeps going in.
  for (const n of rest.slice()) {
    const prev = pack.roles[n]
    if (prev?.role === 'bloqueadora' && prev.entered) {
      next[n] = { ...prev, goal: P, exit: null, target: `entra a ${zone?.label ?? 'la zona'}` }
      rest = rest.filter((m) => m !== n)
    }
  }

  // The doorway the hunter comes in by, when it is outside the guard's zone.
  let hunterExit: Exit | null = null
  if (zone && exits.length && zoneAt(b(hunter)) !== zone)
    hunterExit = minBy(exits, (e) => pathCells(e.post, b(hunter)) + pathCells(e.post, P))
  // In the ally's room a hunter held outside comes in (later) by the exit it waits at, not by another one.
  if (zone && gate.active && gate.zone === zone.id && hunter !== gate.admitted) {
    const w = gate.waiting[hunter]
    if (w) hunterExit = exits.find((e) => e.id === w.exit) ?? hunterExit
  }
  pack.hunterExit = hunterExit?.id ?? null

  const route = predictRoute(P, s, ctx.objective, ctx.hasKey)
  pack.route = route.cells
  pack.routeKind = route.kind
  const single = exits.length <= 1
  const guardV = Math.max(ctx.guardSpeed, PACK.guardSpeed)
  const prevGoal = (n: CreatureName) => pack.roles[n]?.goal

  const cutOptions = (n: CreatureName): Pick[] => {
    const out: Pick[] = []
    route.cells.forEach((c, i) => {
      if (i < 2) return
      if (single && zone && (zoneOfCell(c) === zone || (exits[0] && cellsToExit(exits[0], c) < PACK.singleExitGap))) return
      const p = at(c)
      const mine = (pathCells(p, b(n)) * CELL) / ctx.speeds[n]
      if (!Number.isFinite(mine)) return
      const theirs = (i * CELL) / guardV
      const crossing = isExitCell(c) || cellAt(c.col, c.row) === 'D'
      const ex = exits.find((e) => cellsToExit(e, c) <= 1) ?? null
      let cost = mine + PACK.cutMargin < theirs ? i - (crossing ? 2 : 0) : 100 + (mine - theirs)
      const pg = prevGoal(n)
      if (pg && dist(pg, p) < 0.5) cost -= 1.5 // keep the same target when nothing better turns up
      out.push({ role: 'cortadora', goal: p, target: `corta en ${fmt(p)}`, exit: ex, cell: c, cost })
    })
    return out.sort((x, y) => x.cost - y.cost).slice(0, 6)
  }
  const blockOptions = (n: CreatureName): Pick[] =>
    single || !zone
      ? []
      : exits
          .filter((e) => e !== hunterExit)
          .map((e) => {
            let cost = pathCells(e.post, b(n))
            const pg = prevGoal(n)
            if (pg && dist(pg, e.post) < 0.5) cost -= 1.5
            const target = `bloquea ${e.door ? 'la' : 'el'} ${e.label} de ${zone.label}`
            return { role: 'bloqueadora' as Role, goal: e.post, target, exit: e, cell: e.postCell, cost }
          })
          .filter((o) => Number.isFinite(o.cost))

  // Fairness: the exits taken (the hunter's way in, cutters on an exit, blockers) never close every exit.
  // In the ally's room the creatures waiting outside (gate) hold their exits too.
  const waitingExits = gate.active && zone && gate.zone === zone.id ? Object.values(gate.waiting).map((w) => w!.exit) : []
  const fair = (picks: Pick[]) => {
    if (single) return picks.every((p) => p.role !== 'bloqueadora')
    const closed = new Set<string>(waitingExits)
    if (hunterExit) closed.add(hunterExit.id)
    for (const p of picks) if (p.exit) closed.add(p.exit.id)
    return closed.size < exits.length
  }
  const penalty = (picks: Pick[]) => {
    let pen = 0
    for (const p of picks) if (p.exit && hunterExit && p.exit.id === hunterExit.id) pen += PACK.doorPenalty
    return pen
  }
  const apart = (a: Pick, c: Pick) =>
    !(a.cell && c.cell && manhattan(a.cell, c.cell) <= 1) && !(a.exit && c.exit && a.exit.id === c.exit.id)

  let chosen: [CreatureName, Pick][] = []
  if (rest.length === 1) {
    const n = rest[0]
    const opts = [...cutOptions(n), ...blockOptions(n).map((o) => ({ ...o, cost: o.cost + 50 }))] // cutting first
    const ok = opts.filter((o) => fair([o])).map((o) => ({ o, c: o.cost + penalty([o]) }))
    if (ok.length) chosen = [[n, minBy(ok, (x) => x.c).o]]
  } else if (rest.length >= 2) {
    const [a, c] = rest
    const opts = { [a]: { cut: cutOptions(a), block: blockOptions(a) }, [c]: { cut: cutOptions(c), block: blockOptions(c) } } as Record<
      CreatureName,
      { cut: Pick[]; block: Pick[] }
    >
    let best: { pair: [CreatureName, Pick][]; cost: number } | null = null
    const consider = (x: CreatureName, px: Pick, y: CreatureName, py: Pick, extra: number) => {
      if (!apart(px, py) || !fair([px, py])) return
      const cost = px.cost + py.cost + penalty([px, py]) + extra
      if (!best || cost < best.cost) best = { pair: [[x, px], [y, py]], cost }
    }
    for (const [x, y] of [
      [a, c],
      [c, a],
    ] as [CreatureName, CreatureName][]) {
      for (const px of opts[x].cut) for (const py of opts[y].block) consider(x, px, y, py, 0) // cut + block
      for (const px of opts[x].cut) for (const py of opts[y].cut) consider(x, px, y, py, 8) // two cutters
    }
    if (best) chosen = (best as { pair: [CreatureName, Pick][] }).pair
    else {
      // Only one of them fits a role: the other hunts too.
      const one = rest.flatMap((n) => [...opts[n].cut, ...opts[n].block].filter((o) => fair([o])).map((o) => ({ n, o })))
      if (one.length) {
        const pick = minBy(one, (x) => x.o.cost + penalty([x.o]))
        chosen = [[pick.n, pick.o]]
      }
    }
  }
  // In a zone with a single exit only the hunter goes in: the others wait outside, PACK.singleExitGap cells (by path)
  // from the exit, so the guard still has a way out past them.
  if (single && zone && exits[0]) {
    const used = chosen.flatMap(([, p]) => (p.cell ? [p.cell] : []))
    const ring = ZONES.filter((z) => z !== zone)
      .flatMap((z) => z.cells)
      .filter((c) => pathCells(at(c), exits[0].post) === PACK.singleExitGap)
    for (const n of rest) {
      if (chosen.some(([m]) => m === n)) continue
      const cands = ring.filter((c) => used.every((u) => manhattan(u, c) > 1) && Number.isFinite(pathCells(at(c), b(n))))
      if (!cands.length) continue
      const c = minBy(cands, (x) => pathCells(at(x), b(n)))
      used.push(c)
      chosen.push([n, { role: 'cortadora', goal: at(c), target: `espera fuera de ${zone.label}`, exit: null, cell: c, cost: 0 }])
    }
  }
  for (const [n, p] of chosen) {
    const prev = pack.roles[n]
    const same = prev && prev.role === p.role && prev.exit === (p.exit?.id ?? null) && dist(prev.goal, p.goal) < 0.5
    next[n] = {
      role: p.role,
      goal: p.goal,
      target: p.target,
      exit: p.exit?.id ?? null,
      arrivedAt: same ? prev.arrivedAt : null,
      entered: false,
    }
  }
  // Whoever is left without a role hunts.
  for (const n of rest)
    if (!next[n]) next[n] = { role: 'cazadora', goal: b(n).lastKnown ?? P, target: 'te caza (sin otro papel)', exit: null, arrivedAt: null, entered: false }

  // Apply, and log what changed.
  for (const n of members) {
    const r = next[n]!
    const prev = pack.roles[n]
    const br = b(n)
    br.role = r.role
    br.roleGoal = r.role === 'cazadora' ? null : r.goal
    br.lookAt = r.role === 'vigia' ? DOOR_WATCH_LOOK : P
    if (!prev || prev.role !== r.role || prev.target !== r.target) {
      if (r.role !== 'cazadora' || !prev || prev.role !== 'cazadora') debugLog(ctx.now, () => `${n}: ${r.target}`)
    }
  }
  pack.roles = next
  pack.closedExits = [
    ...(hunterExit ? [hunterExit.id] : []),
    ...Object.values(next).flatMap((r) => (r && r.exit && !r.entered ? [r.exit] : [])),
  ]
}

/** Blockers: note the arrival at the exit, then walk in after PACK.blockWait s. */
function updateBlockers(now: number) {
  const s = pack.sighting
  if (!s) return
  for (const n of NAMES) {
    const r = pack.roles[n]
    const b = brains[n]
    if (!r || !b || r.role !== 'bloqueadora' || r.entered) continue
    if (r.arrivedAt === null && dist(b, r.goal) < 0.8) {
      r.arrivedAt = now
      debugLog(now, () => `${n}: espera en la salida`)
    }
    if (r.arrivedAt !== null && now - r.arrivedAt >= PACK.blockWait) {
      r.entered = true
      r.goal = copy(s)
      r.target = `entra a ${zoneAt(s)?.label ?? 'la zona'}`
      b.roleGoal = r.goal
      pack.closedExits = pack.closedExits.filter((id) => id !== r.exit)
      r.exit = null
      debugLog(now, () => `${n}: ${r.target}`)
    }
  }
}

/**
 * The guard's likely way from the sighting: the grid path to the objective (the key, or the main door with it) when
 * the guard is moving that way or standing still, otherwise straight on along their heading through the corridors.
 */
export function predictRoute(P: Point, s: { dx: number; dz: number; speed: number }, objective: Point | null, hasKey: boolean) {
  const moving = s.speed > 0.4 && Math.hypot(s.dx, s.dz) > 0.5
  if (objective) {
    const cells = followPath(P, objective, PACK.routeCells)
    if (cells.length >= 2) {
      const far = at(cells[Math.min(cells.length - 1, 2)])
      const vx = far.x - P.x
      const vz = far.z - P.z
      const agree = !moving || (vx * s.dx + vz * s.dz) / (Math.hypot(vx, vz) || 1) > -0.2
      if (agree) return { cells, kind: hasKey ? 'hacia la salida' : 'hacia la llave' }
    }
  }
  if (moving) return { cells: alongHeading(worldToCell(P.x, P.z), s.dx, s.dz, PACK.routeCells), kind: 'huida' }
  return { cells: [] as Cell[], kind: 'sin rumbo' }
}

function followPath(from: Point, to: Point, max: number): Cell[] {
  const out: Cell[] = []
  const goal = worldToCell(to.x, to.z)
  let pos = from
  let last = worldToCell(from.x, from.z)
  for (let i = 0; i < max; i++) {
    const t = stepToward(pos, to)
    if (!t) break
    const c = worldToCell(t.x, t.z)
    if (c.col === last.col && c.row === last.row) break
    out.push(c)
    if (c.col === goal.col && c.row === goal.row) break
    last = c
    pos = t
  }
  return out
}

function alongHeading(start: Cell, dx: number, dz: number, max: number): Cell[] {
  const out: Cell[] = []
  const seen = new Set([ckey(start)])
  let c = start
  let hx = dx
  let hz = dz
  for (let i = 0; i < max; i++) {
    let best: Cell | null = null
    let bestS = -0.3 // corridors bend: a side step is fine, going back is not
    for (const n of walkableNeighbors(c.col, c.row)) {
      if (seen.has(ckey(n))) continue
      const sc = (n.col - c.col) * hx + (n.row - c.row) * hz
      if (sc > bestS) {
        bestS = sc
        best = n
      }
    }
    if (!best) break
    // Follow the bend: the heading turns toward the step taken.
    hx = hx * 0.6 + (best.col - c.col) * 0.4
    hz = hz * 0.6 + (best.row - c.row) * 0.4
    const l = Math.hypot(hx, hz) || 1
    hx /= l
    hz /= l
    seen.add(ckey(best))
    out.push(best)
    c = best
  }
  return out
}

// ---- Distributed search and patrols ----------------------------------------------------------------------------------

function permutations<T>(xs: T[]): T[][] {
  if (xs.length <= 1) return [xs.slice()]
  return xs.flatMap((x, i) => permutations([...xs.slice(0, i), ...xs.slice(i + 1)]).map((p) => [x, ...p]))
}

/**
 * Sends every awake creature (not pulling the guard out) to check a different zone around `centre`: the zones
 * nearest by path, dealt to minimise the total walk. Returns the deal. Exported for the node tests.
 */
export function distributeSearch(centre: Point, now: number): Partial<Record<CreatureName, string>> {
  const who = NAMES.filter((n) => {
    const b = brains[n]
    return b && (b.mode === 'hunt' || isCalm(b))
  })
  pack.search = {}
  pack.searchCentre = copy(centre)
  if (!who.length) return pack.search
  const ranked = ZONES.map((z) => ({ z, d: pathCells(z.anchor, centre) }))
    .filter((r) => Number.isFinite(r.d))
    .sort((a, b) => a.d - b.d)
  const zones = ranked.slice(0, who.length).map((r) => r.z)
  const cost = new Map<string, number>()
  for (const n of who) for (const z of zones) cost.set(`${n}|${z.id}`, pathCells(z.anchor, brains[n]!))
  let bestPerm = who
  let bestCost = Infinity
  for (const perm of permutations(who)) {
    const c = perm.reduce((sum, n, i) => (i < zones.length ? sum + cost.get(`${n}|${zones[i].id}`)! : sum), 0)
    if (c < bestCost) {
      bestCost = c
      bestPerm = perm
    }
  }
  bestPerm.forEach((n, i) => {
    const z = zones[i]
    const b = brains[n]!
    if (!z) return
    b.role = null
    b.roleGoal = null
    b.lookAt = null
    b.searchZone = z.id
    pack.search[n] = z.id
    startSearch(n, b, z.anchor, now, `revisa ${z.label}`)
    b.goal = null
    const travel = (cost.get(`${n}|${z.id}`)! * CELL) / PARAMS.creatureWalk
    b.searchUntil = now + travel + PARAMS.searchTime
  })
  return pack.search
}

/**
 * The next patrol goal: a random cell of a zone nobody else is in or heading to. With the key the bear goes back to
 * its door watch. With the guard hidden and unseen, a creature near the hiding place walks off to a different far
 * zone once (the window to slip out).
 */
export function patrolGoal(name: CreatureName, pos: Point, hasKey: boolean, now: number, rnd: () => number = Math.random): Point {
  const b = brains[name]
  if (b) {
    b.searchZone = null
    b.lookAt = null
  }
  if (hasKey && name === 'oso') {
    if (b) b.lookAt = DOOR_WATCH_LOOK
    return DOOR_WATCH
  }
  const taken = new Set<string>()
  for (const n of NAMES) {
    if (n === name) continue
    const o = brains[n]
    if (!o || o.mode === 'sleep') continue
    const zo = zoneAt(o)
    if (zo) taken.add(zo.id)
    const zg = o.goal ? zoneAt(o.goal) : undefined
    if (zg) taken.add(zg.id)
  }
  // The ally's room while only one enemy may be in it: the others patrol elsewhere.
  if (gate.active && gate.zone && gate.admitted !== name) taken.add(gate.zone)
  const h = pack.hide
  if (h) for (const z of Object.values(h.left)) if (z) taken.add(z) // the zones the others walked off to
  if (h && !h.left[name] && pathCells(pos, h.entry) <= PACK.leaveCells) {
    const gone = new Set(Object.values(h.left))
    const far = ZONES.filter((z) => pathCells(z.anchor, h.entry) > PACK.leaveCells)
    const free = far.filter((z) => !taken.has(z.id) && !gone.has(z.id))
    const pool: Zone[] = free.length ? free : far
    if (pool.length) {
      const z = pool[Math.floor(rnd() * pool.length)]
      h.left[name] = z.id
      debugLog(now, () => `${name}: se aleja a ${z.label} (ventana para escapar)`)
      return randomCellIn(z, rnd)
    }
  }
  const here = zoneAt(pos)
  const free = ZONES.filter((z) => !taken.has(z.id) && z !== here)
  const pool = free.length ? free : ZONES
  return randomCellIn(pool[Math.floor(rnd() * pool.length)], rnd)
}

/** A random cell of the zone a creature checks in the distributed search, if it has one. */
export function searchGoal(b: Brain, rnd: () => number = Math.random): Point | null {
  const z = ZONES.find((zz) => zz.id === b.searchZone)
  return z ? randomCellIn(z, rnd) : null
}

// ---- The ally's room: one enemy at a time (stage 17) -----------------------------------------------------------------
//
// GAME.md, rule «Aliados»: with the ally ready and the guard in its room, a single enemy comes in at a time; the others
// wait outside and at least one exit always stays free. While the ally rests, the next one comes in.
//   Active: the ally is ready (ally.ts, allyStatus.holds) and the guard is in its room (hidden there too). It switches
//   off GATE.release s after the guard leaves (stepping in and out of a doorway does not flicker it), and at once when
//   the ally strikes home and rests.
//   Admission: one standing enemy holds the pass. When the gate switches on with several inside, the one most engaged
//   with the guard keeps it (hunting and seeing the guard, then hunting or pulling the guard out, then suspicious, then
//   searching, then patrolling; ties: the closest to the guard by path): the ally faces that one, the others walk out.
//   With nobody admitted, the first one that heads in (its goal is in the room, or its way crosses it) takes the pass.
//   The pass is freed when its holder is knocked down (knife or ally) or has been outside, not heading in, for
//   GATE.release s.
//   The others: whatever their mode or role (hunting, cutting, blocking, suspicious, searching, patrolling, pulling the
//   guard out), when their goal is in the room they go to a waiting cell outside instead; when only their way crosses
//   it they go round it if they can. A waiting cell lies GATE.waitCells cells by path beyond one exit (in
//   maintenance, its only exit, PACK.singleExitGap cells: the same ring the pack already keeps), never on a doorway,
//   apart from the other waiters, and the exits held (the hunter's way in, blockers, waiters) never close every exit:
//   a waiter that would close the last one shares an exit that is already held. Waiting there they stand and watch the
//   room; a suspicious one checks around where it stands, a patrolling one picks a patrol goal elsewhere.
//   Without the ally in the guard's zone nothing here runs and the pack behaves as before.

export const GATE = {
  release: 1, // s outside the room before the guard (or the enemy holding the pass) counts as gone
  settle: 3, // s a creature keeps going to its waiting cell after its goal leaves the room (see gateGoal)
  waitCells: 3, // cells by path from an exit to the waiting cell (3-exit rooms; maintenance uses PACK.singleExitGap)
}

export type Waiting = { exit: string; at: Point; cell: Cell; askedAt: number } // askedAt: last time its goal was in the room

export const gate = {
  active: false,
  zone: null as string | null,
  admitted: null as CreatureName | null,
  admittedAt: 0,
  holderOutSince: null as number | null,
  guardOutSince: null as number | null,
  waiting: {} as Partial<Record<CreatureName, Waiting>>,
  entries: 0, // times a creature took the pass (developer mode)
}

function clearGate() {
  gate.active = false
  gate.zone = null
  gate.admitted = null
  gate.admittedAt = 0
  gate.holderOutSince = null
  gate.guardOutSince = null
  gate.waiting = {}
}

const standing = (n: CreatureName) => {
  const b = brains[n]
  return !!b && b.mode !== 'sleep' && b.mode !== 'stun'
}
const inZone = (p: Point | null | undefined, z: Zone) => !!p && zoneAt(p) === z

/** Runs once per frame from packTick: switches the gate and frees or hands over the pass. */
function gateTick(ctx: PackContext) {
  const { now } = ctx
  const zone = zoneById(allyStatus.room)
  const guardIn = !!zone && zoneAt(ctx.hideEntry ?? ctx.player) === zone
  if (guardIn) gate.guardOutSince = null
  else if (gate.guardOutSince === null) gate.guardOutSince = now
  const want = !!zone && allyStatus.holds && (guardIn || (gate.active && now - gate.guardOutSince! < GATE.release))
  if (!want) {
    if (gate.active)
      debugLog(now, () => (allyStatus.holds ? 'saliste de la sala del aliado: entran todas' : 'el aliado descansa: entra la siguiente'))
    clearGate()
    return
  }
  if (!gate.active) {
    gate.active = true
    gate.zone = zone.id
    gate.admitted = null
    gate.waiting = {}
    const inside = NAMES.filter((n) => standing(n) && inZone(brains[n], zone))
    if (inside.length) {
      const keep = pickHolder(inside, ctx.player)
      admit(keep, now, inside.length > 1 ? `se queda en ${zone.label} (la que más te tenía encima); ${inside.filter((n) => n !== keep).join(' y ')} salen a esperar` : `ya estaba en ${zone.label}: tiene el paso`)
    }
    debugLog(now, () => `aliado listo y estás en ${zone.label}: entra un enemigo a la vez`)
  }
  // The holder: freed when down, or after a while outside without heading back in.
  const h = gate.admitted
  if (h) {
    const b = brains[h]
    if (!standing(h)) {
      gate.admitted = null
      debugLog(now, () => `${h}: en el suelo, suelta el paso`)
    } else if (!inZone(b, zone) && !inZone(b!.goal, zone)) {
      gate.holderOutSince ??= now
      if (now - gate.holderOutSince >= GATE.release) {
        gate.admitted = null
        debugLog(now, () => `${h}: salió de ${zone.label}, suelta el paso`)
      }
    } else gate.holderOutSince = null
  }
  if (!gate.admitted) {
    const inside = NAMES.filter((n) => standing(n) && inZone(brains[n], zone))
    if (inside.length) admit(pickHolder(inside, ctx.player), now, `toma el paso en ${zone.label}`)
  }
  for (const n of NAMES) if (gate.waiting[n] && (n === gate.admitted || !standing(n))) delete gate.waiting[n]
  keepFair(zone)
}

const ENGAGE: Record<string, number> = { hunt: 0, reveal: 1, suspect: 2, search: 3, patrol: 4 }
function pickHolder(inside: CreatureName[], player: Point): CreatureName {
  const rank = (n: CreatureName) => {
    const b = brains[n]!
    return (b.mode === 'hunt' && b.sees ? -1 : (ENGAGE[b.mode] ?? 5)) * 1000 + pathCells(b, player)
  }
  return minBy(inside, rank)
}

function admit(n: CreatureName, now: number, why: string) {
  gate.admitted = n
  gate.admittedAt = now
  gate.holderOutSince = null
  gate.entries++
  delete gate.waiting[n]
  debugLog(now, () => `${n}: ${why}`)
}

/** Whether a creature is held out of the ally's room right now (no blow, no pulling the guard out). */
export function gateHolds(name: CreatureName): boolean {
  return gate.active && gate.admitted !== name
}

export type GateStep = {
  step: Point // where to head this frame (a neighbouring cell centre, or the target itself)
  waiting: Waiting | null // null: only going round the room
  look: Point // where to watch from the waiting cell
}

/**
 * The gate for one creature this frame, given where its mode wants it to go. Null: no change (the gate is off, the
 * creature holds the pass, or its way does not touch the room). Otherwise the step to take instead: round the room, or
 * to its waiting cell. Taking the pass happens here too, for the first one that heads in.
 */
export function gateGoal(name: CreatureName, pos: Point, goal: Point, now: number): GateStep | null {
  if (!gate.active || gate.admitted === name) return null
  const zone = zoneById(gate.zone)
  if (!zone) return null
  const inside = inZone(pos, zone)
  const goalIn = inZone(goal, zone)
  // Turning away to its waiting cell, a hunting creature can lose sight of the guard, which sends it back to its role's
  // post; on the way it sees them again, and so on, pacing on the spot. Once sent to wait it settles there a moment.
  const waiting = gate.waiting[name]
  const settling = !!waiting && !!gate.admitted && now - waiting.askedAt < GATE.settle
  if (!inside && !goalIn && !settling) {
    // Only the way crosses the room: go round it while the usual way would cross it (the whole way, not just the next
    // step, or a creature would swing between the two routes at a corner).
    if (!pathCrosses(zone, pos, goal)) return null
    const round = avoidStep(zone, pos, goal)
    if (round) return { step: round, waiting: null, look: goal }
  }
  if (!gate.admitted && standing(name)) {
    admit(name, now, `entra a ${zone.label} (tiene el paso)`)
    return null
  }
  const w = gate.waiting[name] ?? assignWait(name, pos, zone)
  if (!w) return null // no waiting cell at all (not on this map): behave as before
  if (inside || goalIn) w.askedAt = now
  const step = inside ? (stepToward(pos, w.at) ?? w.at) : (avoidStep(zone, pos, w.at) ?? stepToward(pos, w.at) ?? w.at)
  return { step, waiting: w, look: zone.anchor }
}

/** The exits held right now in the ally's room: the hunter's way in, blockers, and waiters. */
export function heldExits(zone: Zone): Set<string> {
  const s = new Set<string>()
  const mine = (id: string) => id.startsWith(`${zone.id}:`) // the pack's deal may still be about the zone before
  if (pack.sighting && !pack.sighting.lost) for (const e of pack.closedExits) if (mine(e)) s.add(e)
  for (const w of Object.values(gate.waiting)) if (w && mine(w.exit)) s.add(w.exit)
  return s
}

/** Picks a waiting exit and cell for a creature, keeping at least one exit free. */
function assignWait(name: CreatureName, pos: Point, zone: Zone, forbid?: string): Waiting | null {
  const exits = zone.exits
  if (!exits.length) return null
  const held = heldExits(zone)
  const mine = gate.waiting[name]?.exit
  if (mine) held.delete(mine)
  const inside = inZone(pos, zone)
  const used = Object.entries(gate.waiting)
    .filter(([n]) => n !== name)
    .map(([, w]) => w!.cell)
  const opts = exits
    .filter((e) => e.id !== forbid)
    .map((e) => {
      const cell = waitCell(zone, e, used)
      if (!cell) return null
      const at = at_(cell)
      const cost = inside ? pathCells(pos, at) : avoidCells(zone, pos, at)
      return Number.isFinite(cost) ? { e, cell, at, cost } : null
    })
    .filter((o): o is { e: Exit; cell: Cell; at: Point; cost: number } => !!o)
    .sort((a, b) => a.cost - b.cost)
  if (!opts.length) return null
  const fairWith = (id: string) => exits.length <= 1 || new Set([...held, id]).size < exits.length
  const pick = opts.find((o) => fairWith(o.e.id)) ?? opts.find((o) => held.has(o.e.id)) ?? opts[0]
  const w = { exit: pick.e.id, at: pick.at, cell: pick.cell, askedAt: gate.waiting[name]?.askedAt ?? pack.lastTick }
  gate.waiting[name] = w
  debugLog(pack.lastTick, () => `${name}: espera fuera de ${zone.label}, ${pick.e.label} (${PACK_FMT(pick.at)})`)
  return w
}
const at_ = (c: Cell) => cellCenter(c.col, c.row)
const PACK_FMT = (p: Point) => `(${p.x.toFixed(1)}, ${p.z.toFixed(1)})`

/** A waiter whose exit closes the last free one moves to an exit already held. */
function keepFair(zone: Zone) {
  if (zone.exits.length <= 1) return
  const held = heldExits(zone)
  if (held.size < zone.exits.length) return
  const closed = new Set(pack.sighting && !pack.sighting.lost ? pack.closedExits.filter((id) => id.startsWith(`${zone.id}:`)) : [])
  // The waiter alone at an exit nobody else holds.
  for (const n of NAMES) {
    const w = gate.waiting[n]
    if (!w || closed.has(w.exit)) continue
    if (Object.entries(gate.waiting).some(([m, o]) => m !== n && o!.exit === w.exit)) continue
    const b = brains[n]
    if (!b) continue
    assignWait(n, b, zone, w.exit)
    if (heldExits(zone).size < zone.exits.length) return
  }
}

/**
 * A waiting cell beyond exit `e`: outside the room, not on a doorway, GATE.waitCells (maintenance: PACK.singleExitGap)
 * cells from the exit by a path that does not cross the room, at least as far from the room's other exits, and not
 * next to another waiter. Falls back to one cell further, then one closer (never under 2).
 */
function waitCell(zone: Zone, e: Exit, used: Cell[]): Cell | null {
  const gap = zone.exits.length <= 1 ? PACK.singleExitGap : GATE.waitCells
  const field = avoidField(zone, e.postCell)
  for (const want of [gap, gap + 1, gap - 1, gap + 2].filter((g) => g >= 2)) {
    const cands: Cell[] = []
    for (let row = 0; row < ROWS; row++)
      for (let col = 0; col < COLS; col++) {
        if (field[row * COLS + col] !== want) continue
        const c = { col, row }
        if (cellAt(col, row) === 'D' || isExitCell(c)) continue
        if (zone.exits.some((o) => o !== e && cellsToExit(o, c) < want)) continue
        if (used.some((u) => manhattan(u, c) <= 1)) continue
        cands.push(c)
      }
    if (cands.length) {
      // The one most in line with the exit (closest to its post as the crow flies): out of the way of side passages.
      const p = e.post
      return minBy(cands, (c) => Math.hypot(at_(c).x - p.x, at_(c).z - p.z) * 10 + c.col * 0.001 + c.row * 0.0001)
    }
  }
  return null
}

// Grid distances that do not cross a zone (its cells and its doorways), seeded at a cell (which may be in the zone).
const avoidFields = new Map<string, Float32Array>()
function avoidField(zone: Zone, seed: Cell): Float32Array {
  const k = `${zone.id}:${seed.row * COLS + seed.col}`
  const cached = avoidFields.get(k)
  if (cached) return cached
  const f = new Float32Array(ROWS * COLS).fill(Infinity)
  f[seed.row * COLS + seed.col] = 0
  const q: Cell[] = [seed]
  for (let h = 0; h < q.length; h++) {
    const c = q[h]
    const d = f[c.row * COLS + c.col] + 1
    for (const n of walkableNeighbors(c.col, c.row)) {
      const i = n.row * COLS + n.col
      if (f[i] <= d || zoneOfCell(n) === zone) continue
      f[i] = d
      q.push(n)
    }
  }
  avoidFields.set(k, f)
  if (avoidFields.size > 48) avoidFields.delete(avoidFields.keys().next().value!)
  return f
}

/** Whether the usual grid way from `from` to `to` passes through the zone. */
function pathCrosses(zone: Zone, from: Point, to: Point): boolean {
  let p = from
  for (let i = 0; i < ROWS * 2; i++) {
    const t = stepToward(p, to)
    if (!t) return false
    if (inZone(t, zone)) return true
    if (Math.hypot(t.x - to.x, t.z - to.z) < 1e-3 || Math.hypot(t.x - p.x, t.z - p.z) < 1e-3) return false
    p = t
  }
  return false
}

/** Steps from `from` to `to` without crossing the zone (Infinity if there is no such way). */
function avoidCells(zone: Zone, from: Point, to: Point): number {
  const t = worldToCell(to.x, to.z)
  const c = worldToCell(from.x, from.z)
  return avoidField(zone, t)[c.row * COLS + c.col]
}

/** The next step toward `to` that keeps out of the zone, or null when there is no such way. */
function avoidStep(zone: Zone, from: Point, to: Point): Point | null {
  const t = worldToCell(to.x, to.z)
  const f = avoidField(zone, t)
  const c = worldToCell(from.x, from.z)
  const here = f[c.row * COLS + c.col]
  if (!Number.isFinite(here)) return null
  if (here <= 1) return to
  let best: Point | null = null
  let bestD = here
  for (const n of walkableNeighbors(c.col, c.row)) {
    const d = f[n.row * COLS + n.col]
    if (d < bestD) {
      bestD = d
      best = cellCenter(n.col, n.row)
    }
  }
  return best
}
