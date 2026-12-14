import { pathCells, stepToward } from './chase'
import { debugLog } from './debug'
import { CELL, cellAt, cellCenter, walkableNeighbors, worldToCell, type Cell, type Point } from './level'
import { PARAMS, brains, modeHooks, setMode, startSearch, type Brain, type CreatureName, type Role } from './perception'
import {
  DOOR_WATCH,
  DOOR_WATCH_LOOK,
  ZONES,
  cellsToExit,
  isExitCell,
  randomCellIn,
  zoneAt,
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
      if (!hunting.length || (h && h.mode === 'search')) lose(now, s, 'te perdieron de vista')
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
  const fair = (picks: Pick[]) => {
    if (single) return picks.every((p) => p.role !== 'bloqueadora')
    const closed = new Set<string>()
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
