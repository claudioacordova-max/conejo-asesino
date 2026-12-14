import { useAnimations, useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { Group, LoopOnce, type AnimationAction, type Mesh } from 'three'
import { randomWalkable, stepToward } from '../game/chase'
import { ATTACK_HIT_TIME, ATTACK_REACH, ATTACK_START, isStunned } from '../game/combat'
import { HIDE_SPOTS, cellCenter, lineOfSight, type HideKind, type Point } from '../game/level'
import {
  CHECK_RADIUS,
  SEARCH_TIME,
  UNHIDE_GRACE,
  creatures,
  playerPosition,
  sees,
  type CreatureName,
} from '../game/senses'
import { isLive, useGame } from '../game/store'
import { lightenSteel } from './knife'

// Creatures modelled in Blender (art-source/<name>/build_<name>.py). Each waits in its room, then hunts the player
// through the building along the grid path (game/chase.ts). Touching the player ends the run.
//
// While the guard hides (game/senses.ts), each awake creature is in one of these modes:
//   hunt    knows where the guard is and runs at them (the normal state)
//   reveal  saw the guard hide, or found its kind of hiding place: goes there and pulls the guard out
//   search  lost the guard: runs to the hiding place's entry, then walks around it for SEARCH_TIME
//   roam    walks from one random cell to another until the guard comes out
// Two more, from the knife combat (game/combat.ts):
//   hunt, winding up: close to the guard it stops and swings; the blow lands ATTACK_HIT_TIME later if still in reach
//   stun    stabbed by the guard: down and wounded for STUN_TIME, then it hunts again
export type { CreatureName }
type Mode = 'sleep' | 'hunt' | 'reveal' | 'search' | 'roam' | 'stun'
type Brain = { mode: Mode; goal: Point | null; searchUntil: number | null; centre: Point | null; windupAt: number | null }

type Config = {
  spawn: Point
  wakeAfter: number // s inside the building before it starts hunting
  speed: number // m/s while hunting (the player tops out at 4)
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
const WALK_SPEED = 1.5 // m/s while searching or roaming
const CLIP_WALK_SPEED = 1.4 // m/s the walk clips were authored at
const REACHED = 0.4 // m: close enough to a goal
const REVEAL_REACH = 1.0 // m from the hiding place's entry: the guard is pulled out

/** Which hiding place each creature checks on its own (the rabbit checks none). */
const CHECKS: Partial<Record<CreatureName, HideKind>> = { oso: 'armario', gato: 'escritorio' }

const positions = creatures
const brains: Partial<Record<CreatureName, Brain>> = {}

const url = (name: CreatureName) => `/models/${name}.glb`

export default function Creature({ name }: { name: CreatureName }) {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(url(name))
  const { actions } = useAnimations(animations, root)
  const current = useRef<AnimationAction | null>(null)
  const run = useGame((s) => s.run)
  const cfg = CREATURES[name]

  useMemo(() => {
    scene.traverse((o) => {
      // Skinned bounds are computed at rest; disable culling so animated poses never pop out.
      if ((o as Mesh).isMesh) o.frustumCulled = false
    })
    lightenSteel(scene) // the rabbit's knife
  }, [scene])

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
    brains[name] = { mode: 'sleep', goal: null, searchUntil: null, centre: null, windupAt: null }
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

    // Stabbed: down and wounded, blind and harmless, until it recovers.
    const now = state.elapsed
    if (isStunned(name, now)) {
      brain.mode = 'stun'
      brain.windupAt = null
      positions[name] = { x: p.x, z: p.z, awake: false }
      if (actions.stun) play('stun')
      else play('idle', 0.2)
      return
    }
    if (brain.mode === 'stun') Object.assign(brain, { mode: 'hunt', goal: null, searchUntil: null })

    // Mode changes.
    const hiddenIn = state.hiddenIn
    const spot = hiddenIn === null ? null : HIDE_SPOTS[hiddenIn]
    if (brain.mode === 'sleep') brain.mode = spot ? 'roam' : 'hunt'
    if (spot) {
      if (brain.mode === 'hunt') {
        if (state.seenBy.includes(name)) brain.mode = 'reveal'
        else Object.assign(brain, { mode: 'search', goal: spot.entry, centre: spot.entry, searchUntil: null })
      }
      if (
        brain.mode !== 'reveal' &&
        CHECKS[name] === spot.kind &&
        Math.hypot(spot.entry.x - p.x, spot.entry.z - p.z) < CHECK_RADIUS &&
        lineOfSight(p, spot.entry)
      )
        brain.mode = 'reveal'
    } else if (brain.mode !== 'hunt') {
      if (sees(p, playerPosition) || state.elapsed - state.unhiddenAt >= UNHIDE_GRACE) brain.mode = 'hunt'
    }

    // Goal and speed for the mode.
    let goal: Point
    let speed = cfg.speed
    if (brain.mode !== 'hunt') brain.windupAt = null
    if (brain.mode === 'hunt') {
      const dxp = playerPosition.x - p.x
      const dzp = playerPosition.z - p.z
      const d = Math.hypot(dxp, dzp)
      if (brain.windupAt !== null) {
        // Winding up: stand, face the guard, and land the blow if they are still in reach.
        g.rotation.y = Math.atan2(dxp, dzp)
        positions[name] = { x: p.x, z: p.z, awake: true }
        if (now - brain.windupAt >= ATTACK_HIT_TIME) {
          brain.windupAt = null
          if (d < ATTACK_REACH) state.caught(name)
        }
        return
      }
      if (d < ATTACK_START) {
        brain.windupAt = now
        g.rotation.y = Math.atan2(dxp, dzp)
        swing()
        return
      }
      goal = playerPosition
    } else if (brain.mode === 'reveal' && spot) {
      if (Math.hypot(spot.entry.x - p.x, spot.entry.z - p.z) < REVEAL_REACH) {
        g.rotation.y = Math.atan2(spot.prop.x - p.x, spot.prop.z - p.z)
        state.caught(name)
        return
      }
      goal = spot.entry
    } else {
      if (brain.mode === 'reveal') brain.mode = 'roam'
      if (!brain.goal || Math.hypot(brain.goal.x - p.x, brain.goal.z - p.z) < REACHED) {
        if (brain.mode === 'search' && brain.searchUntil === null) brain.searchUntil = state.elapsed + SEARCH_TIME
        if (brain.mode === 'search' && state.elapsed > brain.searchUntil!) brain.mode = 'roam'
        brain.goal = brain.mode === 'search' ? randomWalkable(brain.centre!, 3) : randomWalkable()
      }
      goal = brain.goal
      // Running to where the guard vanished, walking while looking around or roaming.
      if (brain.mode === 'roam' || brain.searchUntil !== null) speed = WALK_SPEED
    }

    const target = stepToward(p, goal)
    if (!target) {
      brain.goal = null
      play('idle')
      return
    }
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
    if (speed === WALK_SPEED) play('walk', speed / CLIP_WALK_SPEED)
    else play('run', speed / CLIP_RUN_SPEED)
  })

  return (
    <group ref={root}>
      <primitive object={scene} />
    </group>
  )
}

for (const name of Object.keys(CREATURES) as CreatureName[]) useGLTF.preload(url(name))
