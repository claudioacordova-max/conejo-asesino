import { useAnimations, useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { Group, LoopOnce, type AnimationAction, type Mesh } from 'three'
import { chaseTarget } from '../game/chase'
import { cellCenter, type Point } from '../game/level'
import { isLive, useGame } from '../game/store'
import { playerPosition } from './Player'

// Creatures modelled in Blender (art-source/<name>/build_<name>.py). Each waits in its room, then hunts the player
// through the building along the grid path (game/chase.ts). Touching the player ends the run.
export type CreatureName = 'conejo' | 'gato' | 'oso'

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
const CATCH_DISTANCE = 0.85 // m between the creature and the player
const TURN_RATE = 8
const SEPARATION = 1.1 // m: creatures push apart so they do not merge into one

/** Live creature positions, for separation between them. */
const positions: Partial<Record<CreatureName, Point>> = {}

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
    positions[name] = { x: cfg.spawn.x, z: cfg.spawn.z }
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
    const hunting = state.phase === 'inside' && state.elapsed >= cfg.wakeAfter
    if (!isLive(state) || !hunting) {
      play('idle')
      return
    }

    const p = g.position
    const dxp = playerPosition.x - p.x
    const dzp = playerPosition.z - p.z
    if (dxp * dxp + dzp * dzp < CATCH_DISTANCE * CATCH_DISTANCE) {
      g.rotation.y = Math.atan2(dxp, dzp)
      state.caught(name)
      return
    }

    const target = chaseTarget(p, playerPosition)
    if (!target) {
      play('idle')
      return
    }
    let mx = target.x - p.x
    let mz = target.z - p.z
    const len = Math.hypot(mx, mz)
    if (len > 1e-4) {
      const step = Math.min(len, cfg.speed * delta)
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
    positions[name] = { x: p.x, z: p.z }

    if (Math.hypot(mx, mz) > 1e-4) {
      const facing = Math.atan2(mx, mz)
      const diff = Math.atan2(Math.sin(facing - g.rotation.y), Math.cos(facing - g.rotation.y))
      g.rotation.y += diff * Math.min(1, TURN_RATE * delta)
    }
    play('run', cfg.speed / CLIP_RUN_SPEED)
  })

  return (
    <group ref={root}>
      <primitive object={scene} />
    </group>
  )
}

for (const name of Object.keys(CREATURES) as CreatureName[]) useGLTF.preload(url(name))
