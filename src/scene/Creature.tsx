import { useAnimations, useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending,
  CircleGeometry,
  Group,
  LoopOnce,
  Mesh,
  MeshBasicMaterial,
  Object3D,
  PlaneGeometry,
  Quaternion,
  Vector3,
  type AnimationAction,
} from 'three'
import { clipPhase, crossedHalf } from '../audio/cues'
import { creatureStep } from '../audio/engine'
import { randomWalkable, stepToward } from '../game/chase'
import { ATTACK_HIT_TIME, ATTACK_REACH, ATTACK_START, isStunned } from '../game/combat'
import { debugLog } from '../game/debug'
import { ENTRANCE, HIDE_SPOTS, KEY_SPOTS, cellCenter, lineOfSight, type HideKind, type Point } from '../game/level'
import { pack, packTick, patrolGoal, searchGoal } from '../game/pack'
import {
  PARAMS,
  brains,
  guardNoise,
  newBrain,
  noises,
  perceive,
  setMode,
  startSearch,
  type CreatureName,
} from '../game/perception'
import { CHECK_RADIUS, creatures, playerPosition } from '../game/senses'
import { isLive, useGame } from '../game/store'
import { lightenSteel } from './knife'
import { glowTexture } from './textures'

// Creatures modelled in Blender (art-source/<name>/build_<name>.py). Each waits in its room, then patrols the building
// along the grid paths (game/chase.ts). What they see and hear, and the alert modes, are in game/perception.ts:
//   patrol   walks from one random cell to another: it does not know where the guard is
//   suspect  walks to a point where it glimpsed or heard the guard
//   hunt     runs at the guard while it sees them, then on to the last place it saw them
//   search   walks around the last known point for a while, then patrols again
// Hiding (game/senses.ts):
//   reveal   saw the guard hide, or found them in its kind of hiding place: goes there and pulls the guard out
// Knife combat (game/combat.ts):
//   hunt, winding up: close to the guard it stops and swings; the blow lands ATTACK_HIT_TIME later if still in reach
//   stun     stabbed by the guard: down and wounded for STUN_TIME, then it goes to where it was stabbed
export type { CreatureName }

type Config = {
  spawn: Point
  wakeAfter: number // s inside the building before it starts patrolling
  speed: number // m/s while hunting (the player tops out at 4); the developer mode can change it
}

// Provisional numbers chosen by the agent (GAME.md, Números): all slower than the player, waking one after another.
export const CREATURES: Record<CreatureName, Config> = {
  conejo: { spawn: cellCenter(7, 9), wakeAfter: 3, speed: 3.2 }, // room A2, west
  gato: { spawn: cellCenter(21, 6), wakeAfter: 15, speed: 3.5 }, // room B1, east
  oso: { spawn: cellCenter(25, 16), wakeAfter: 30, speed: 2.6 }, // office, next to the reception
}

const CLIP_RUN_SPEED = 5 // m/s the run clips were authored at
const TURN_RATE = 8
const SEPARATION = 1.1 // m: creatures push apart so they do not merge into one
const CLIP_WALK_SPEED = 1.4 // m/s the walk clips were authored at
const REACHED = 0.4 // m: close enough to a patrol or search goal
const REVEAL_REACH = 1.0 // m from the hiding place's entry: the guard is pulled out

/** Which hiding place each creature checks on its own (the rabbit checks none). */
const CHECKS: Partial<Record<CreatureName, HideKind>> = { oso: 'armario', gato: 'escritorio' }

/** The hiding place of a kind nearest to a point. */
function nearestSpot(kind: HideKind, p: Point): number {
  let best = -1
  let bestD = Infinity
  HIDE_SPOTS.forEach((s, i) => {
    const d = Math.hypot(s.entry.x - p.x, s.entry.z - p.z)
    if (s.kind === kind && d < bestD) {
      bestD = d
      best = i
    }
  })
  return best
}

/** Where the guard is probably heading, for the pack's cutter: the key, or the main door once they hold it. */
const DOOR_INSIDE: Point = { x: (ENTRANCE.minX + ENTRANCE.maxX) / 2, z: ENTRANCE.innerZ + 1 }
const speeds = () => ({ conejo: CREATURES.conejo.speed, gato: CREATURES.gato.speed, oso: CREATURES.oso.speed })
const STAND = 0.35 // m: a creature this close to its post stands and watches

const positions = creatures

// Eyes that glow faintly in the dark (GAME.md, rule «Linterna»), so the player sees them coming with the light off.
// Unlit emissive patches on the face (no lights), hung from the `head` bone so they follow its tilt. Positions are the
// painted eyes in the Blender scripts (art-source/<name>/build_<name>.py: eye centres on the head's front face),
// in model space (glTF: x across, y up, z = front), about 1 cm in front of the crumpled face's most forward point
// (measured on the GLB vertices around each eye: rabbit 0.093, cat 0.096, bear 0.152).
// Agent's choice (provisional): a dim ember red, not fogged, so they read across a dark room without shouting.
type Eye = { x: number; y: number; z: number; w: number; h: number; round: boolean }
const EYES: Record<CreatureName, Eye[]> = {
  // Horizontal rectangles 0.1 x 0.05 at x ±0.1, z = 1.64 + 0.62 * 0.53 (face at y -0.08 in Blender).
  conejo: [-1, 1].map((s) => ({ x: s * 0.1, y: 1.969, z: 0.104, w: 0.08, h: 0.034, round: false })),
  // Round, slightly uneven eyes (r ~0.065): the glow is the pupil-sized centre.
  gato: [
    { x: -0.106, y: 1.93, z: 0.107, w: 0.06, h: 0.058, round: true },
    { x: 0.11, y: 1.909, z: 0.107, w: 0.054, h: 0.05, round: true },
  ],
  // Big sleepy eyes (r 0.094) with a drooping lid: the glow sits in the lower half, under the lid.
  oso: [-1, 1].map((s) => ({ x: s * 0.158, y: 1.915, z: 0.163, w: 0.11, h: 0.045, round: true })),
}
const EYE_COLOR = '#ff5a3a'
const EYE_OPACITY = 0.75
const EYE_HALO_OPACITY = 0.16
const eyeGeo = { round: new CircleGeometry(0.5, 16), flat: new PlaneGeometry(1, 1) }
let eyeMats: { core: MeshBasicMaterial; halo: MeshBasicMaterial } | null = null
const eyeMaterials = () =>
  (eyeMats ??= {
    core: new MeshBasicMaterial({ color: EYE_COLOR, transparent: true, opacity: EYE_OPACITY, fog: false, depthWrite: false }),
    halo: new MeshBasicMaterial({
      map: glowTexture(),
      color: EYE_COLOR,
      transparent: true,
      opacity: EYE_HALO_OPACITY,
      blending: AdditiveBlending,
      fog: false,
      depthWrite: false,
    }),
  })

/** Hangs the glowing eyes on the head bone, once per model (the scene must still be in its rest pose). */
function addGlowingEyes(scene: Object3D, name: CreatureName) {
  if (scene.userData.eyes) return
  const head = scene.getObjectByName('head')
  if (!head) return
  scene.userData.eyes = true
  scene.updateMatrixWorld(true)
  const mats = eyeMaterials()
  // Facing the model's front (+z): the bone's world rotation undone, the model's applied.
  const facing = head.getWorldQuaternion(new Quaternion()).invert().multiply(scene.getWorldQuaternion(new Quaternion()))
  for (const e of EYES[name]) {
    const at = head.worldToLocal(scene.localToWorld(new Vector3(e.x, e.y, e.z)))
    const core = new Mesh(e.round ? eyeGeo.round : eyeGeo.flat, mats.core)
    core.scale.set(e.w, e.h, 1)
    const halo = new Mesh(eyeGeo.flat, mats.halo)
    halo.scale.set(e.w * 3, e.h * 3.5, 1)
    halo.position.z = -0.002
    const eye = new Group()
    eye.add(halo, core)
    eye.position.copy(at)
    eye.quaternion.copy(facing)
    eye.renderOrder = 2
    for (const m of [core, halo]) {
      m.frustumCulled = false
      m.renderOrder = 2
    }
    head.add(eye)
  }
}

const url = (name: CreatureName) => `/models/${name}.glb`

export default function Creature({ name }: { name: CreatureName }) {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(url(name))
  const { actions } = useAnimations(animations, root)
  const current = useRef<AnimationAction | null>(null)
  const stepClip = useRef<AnimationAction | null>(null)
  const stepPhase = useRef(0)
  const run = useGame((s) => s.run)
  const cfg = CREATURES[name]

  useMemo(() => {
    scene.traverse((o) => {
      // Skinned bounds are computed at rest; disable culling so animated poses never pop out.
      if ((o as Mesh).isMesh) o.frustumCulled = false
    })
    lightenSteel(scene) // the rabbit's knife
    addGlowingEyes(scene, name)
  }, [scene, name])

  useEffect(() => {
    const attack = actions.attack
    if (attack) {
      attack.setLoop(LoopOnce, 1)
      attack.clampWhenFinished = true
    }
  }, [actions])

  useLayoutEffect(() => {
    root.current?.position.set(cfg.spawn.x, 0, cfg.spawn.z)
    root.current?.rotation.set(0, Math.PI, 0)
    positions[name] = { x: cfg.spawn.x, z: cfg.spawn.z, awake: false }
    brains[name] = newBrain(cfg.spawn, Math.PI)
  }, [run, cfg, name])

  const play = (clip: string, timeScale = 1) => {
    const next = actions[clip]
    if (!next) return
    next.timeScale = timeScale
    if (next === current.current) return
    next.reset().fadeIn(0.2).play()
    current.current?.fadeOut(0.2)
    current.current = next
  }

  // The attack clip plays once from the start on every wind-up.
  const swing = () => {
    const attack = actions.attack
    if (!attack) return
    attack.timeScale = 1
    attack.reset().fadeIn(0.1).play()
    if (current.current !== attack) current.current?.fadeOut(0.1)
    current.current = attack
  }

  // Waiting at a pack post (cut cell, exit, door watch): stand, idle, and turn to watch `look`.
  const stand = (look: Point | null, delta: number) => {
    const g = root.current!
    const p = g.position
    brains[name]!.speed = 0
    positions[name] = { x: p.x, z: p.z, awake: true }
    if (look && Math.hypot(look.x - p.x, look.z - p.z) > 0.1) {
      const facing = Math.atan2(look.x - p.x, look.z - p.z)
      const diff = Math.atan2(Math.sin(facing - g.rotation.y), Math.cos(facing - g.rotation.y))
      g.rotation.y += diff * Math.min(1, TURN_RATE * 0.5 * delta)
    }
    play('idle')
  }

  useFrame((_, rawDelta) => {
    const g = root.current
    if (!g) return
    const delta = Math.min(rawDelta, 0.1)
    const state = useGame.getState()

    if (state.outcome === 'caught') {
      if (state.caughtBy === name) play('attack')
      else play('idle')
      return
    }
    const awake = state.phase === 'inside' && state.elapsed >= cfg.wakeAfter
    const brain = brains[name]!
    const p = g.position
    if (!isLive(state) || !awake) {
      play('idle')
      return
    }

    // Stabbed: down and wounded, blind, deaf and harmless, until it recovers.
    const now = state.elapsed
    if (isStunned(name, now)) {
      if (brain.mode !== 'stun') {
        brain.lastKnown = { x: playerPosition.x, z: playerPosition.z } // it knows where the stab came from
        setMode(name, brain, 'stun', now, 'derribada')
      }
      brain.meter = 0
      brain.sees = false
      brain.hearing = false
      brain.speed = 0
      brain.lastNoise = noises.length ? noises[noises.length - 1].id : brain.lastNoise
      positions[name] = { x: p.x, z: p.z, awake: false }
      if (actions.stun) play('stun')
      else play('idle', 0.2)
      return
    }
    if (brain.mode === 'stun') setMode(name, brain, 'suspect', now, 'se recupera, va adonde la apuñalaron')
    if (brain.mode === 'sleep') setMode(name, brain, 'patrol', now, 'despierta y patrulla')

    // What it sees and hears this frame, and the alert mode that follows (game/perception.ts).
    const hiddenIn = state.hiddenIn
    const spot = hiddenIn === null ? null : HIDE_SPOTS[hiddenIn]
    perceive(name, brain, { pos: p, facing: g.rotation.y, player: playerPosition, hidden: spot !== null, now, dt: delta })
    // The pack: shared sighting, roles and distributed search (game/pack.ts); runs once per frame for all three.
    packTick({
      now,
      player: playerPosition,
      hideEntry: spot ? spot.entry : null,
      hasKey: state.hasKey,
      objective: state.hasKey ? DOOR_INSIDE : (KEY_SPOTS[state.keySpot] ?? null),
      guardSpeed: guardNoise.speed,
      speeds: speeds(),
    })

    // Hiding places: one that saw the guard get in pulls them out. The bear and the cat check their kind of hiding
    // place when they pass close, but only one per hide (the nearest they pass), so a hide is never a dead end.
    const kind = CHECKS[name]
    if (spot) {
      if (brain.mode !== 'reveal' && state.seenBy.includes(name)) {
        brain.lastKnown = { ...spot.entry }
        setMode(name, brain, 'reveal', now, 'te vio esconderte, va a sacarte')
      } else if (brain.mode !== 'reveal' && kind && !pack.checked[name]) {
        const near = nearestSpot(kind, p)
        const entry = HIDE_SPOTS[near]?.entry
        if (entry && Math.hypot(entry.x - p.x, entry.z - p.z) < CHECK_RADIUS && lineOfSight(p, entry)) {
          pack.checked[name] = true
          if (HIDE_SPOTS[near] === spot) {
            brain.lastKnown = { ...spot.entry }
            setMode(name, brain, 'reveal', now, `revisa el ${spot.kind} y te encuentra`)
          } else debugLog(now, () => `${name}: revisa un ${kind} cercano, vacío (no revisa más en esta escondida)`)
        }
      }
    } else if (brain.mode === 'reveal') {
      startSearch(name, brain, brain.lastKnown ?? p, now, 'saliste antes de que llegara, busca')
    }

    // Goal and speed for the mode: running while hunting or going to pull the guard out, walking otherwise.
    let goal: Point
    let speed = PARAMS.creatureWalk
    if (brain.mode === 'hunt') {
      speed = cfg.speed
      const dxp = playerPosition.x - p.x
      const dzp = playerPosition.z - p.z
      const d = Math.hypot(dxp, dzp)
      if (brain.windupAt !== null) {
        // Winding up: stand, face the guard, and land the blow if they are still in reach.
        g.rotation.y = Math.atan2(dxp, dzp)
        positions[name] = { x: p.x, z: p.z, awake: true }
        brain.speed = 0
        if (now - brain.windupAt >= ATTACK_HIT_TIME) {
          brain.windupAt = null
          if (d < ATTACK_REACH && state.hiddenIn === null) state.caught(name)
        }
        return
      }
      if (!spot && d < ATTACK_START && lineOfSight(p, playerPosition)) {
        brain.windupAt = now
        brain.speed = 0
        g.rotation.y = Math.atan2(dxp, dzp)
        swing()
        return
      }
      // Pack roles: cutters, blockers and the door watch go to their posts and wait there watching; the hunter goes to
      // the last point as before.
      if (brain.roleGoal && !brain.sees) {
        if (Math.hypot(brain.roleGoal.x - p.x, brain.roleGoal.z - p.z) < STAND) {
          stand(brain.lookAt, delta)
          return
        }
        goal = brain.roleGoal
      } else goal = brain.lastKnown ?? playerPosition
    } else if (brain.mode === 'reveal' && spot) {
      speed = cfg.speed
      if (Math.hypot(spot.entry.x - p.x, spot.entry.z - p.z) < REVEAL_REACH) {
        g.rotation.y = Math.atan2(spot.prop.x - p.x, spot.prop.z - p.z)
        state.caught(name)
        return
      }
      goal = spot.entry
    } else if (brain.mode === 'suspect' && brain.lastKnown) {
      goal = brain.lastKnown
    } else {
      if (brain.mode !== 'search') setMode(name, brain, 'patrol', now, 'patrulla')
      // With the key the bear patrols to its door watch and stands there.
      if (brain.mode === 'patrol' && brain.lookAt && brain.goal && Math.hypot(brain.goal.x - p.x, brain.goal.z - p.z) < STAND) {
        stand(brain.lookAt, delta)
        if (!state.hasKey) brain.goal = null
        return
      }
      if (!brain.goal || Math.hypot(brain.goal.x - p.x, brain.goal.z - p.z) < REACHED)
        brain.goal =
          brain.mode === 'search'
            ? (searchGoal(brain) ?? randomWalkable(brain.lastKnown ?? p, PARAMS.searchRadius))
            : patrolGoal(name, p, state.hasKey, now)
      goal = brain.goal
    }
    brain.goal = goal

    const target = stepToward(p, goal)
    if (!target) {
      // No way there (it should not happen on this map): look around where it stands instead.
      if (brain.mode === 'hunt' || brain.mode === 'suspect') startSearch(name, brain, p, now, 'no puede llegar, busca aquí')
      else brain.goal = null
      brain.speed = 0
      play('idle')
      return
    }
    brain.speed = speed
    let mx = target.x - p.x
    let mz = target.z - p.z
    const len = Math.hypot(mx, mz)
    if (len > 1e-4) {
      const step = Math.min(len, speed * delta)
      mx = (mx / len) * step
      mz = (mz / len) * step
    }
    // Keep a little distance from the other creatures.
    for (const [other, q] of Object.entries(positions)) {
      if (other === name || !q) continue
      const ox = p.x - q.x
      const oz = p.z - q.z
      const d = Math.hypot(ox, oz)
      if (d > 1e-4 && d < SEPARATION) {
        mx += (ox / d) * (SEPARATION - d) * 0.5 * delta * 4
        mz += (oz / d) * (SEPARATION - d) * 0.5 * delta * 4
      }
    }
    p.x += mx
    p.z += mz
    positions[name] = { x: p.x, z: p.z, awake: true }

    if (Math.hypot(mx, mz) > 1e-4) {
      const facing = Math.atan2(mx, mz)
      const diff = Math.atan2(Math.sin(facing - g.rotation.y), Math.cos(facing - g.rotation.y))
      g.rotation.y += diff * Math.min(1, TURN_RATE * delta)
    }
    if (brain.mode !== 'hunt' && brain.mode !== 'reveal') play('walk', speed / CLIP_WALK_SPEED)
    else play('run', speed / CLIP_RUN_SPEED)

    // Footsteps close to the guard: one on each half cycle of the walk or run clip (audio/engine.ts limits the range).
    const gait = current.current
    if (gait && (gait === actions.walk || gait === actions.run)) {
      const phase = clipPhase(gait.time, gait.getClip().duration)
      if (gait === stepClip.current && crossedHalf(stepPhase.current, phase)) creatureStep(name, p, gait === actions.run)
      stepClip.current = gait
      stepPhase.current = phase
    }
  })

  return (
    <group ref={root}>
      <primitive object={scene} />
    </group>
  )
}

for (const name of Object.keys(CREATURES) as CreatureName[]) useGLTF.preload(url(name))
