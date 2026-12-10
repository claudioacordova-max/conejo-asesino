import { useAnimations, useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { Group, type Mesh } from 'three'
import { cellMin, ENTRANCE } from '../game/level'
import { useGame } from '../game/store'
import { playerPosition } from './Player'

// Killer rabbit (Blender model, art-source/conejo/build_conejo.py). Display placement for now: it stands in the
// main corridor facing the reception, in its idle loop, slowly turning to face the player once they are inside.
// No chase yet: its rules and speeds are still open questions in GAME.md.
const MODEL_URL = '/models/conejo.glb'
const WATCH_RANGE = 16 // m: within this distance it turns to face the player
const TURN_RATE = 1.5

const MAIN_CORRIDOR_ROW = 12 // rows 12-13 of LEVEL_MAP
const spawn = { x: (ENTRANCE.minX + ENTRANCE.maxX) / 2, z: cellMin(0, MAIN_CORRIDOR_ROW + 1).z }

export default function Rabbit() {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(MODEL_URL)
  const { actions } = useAnimations(animations, root)
  const run = useGame((s) => s.run)

  useMemo(() => {
    scene.traverse((o) => {
      // Skinned bounds are computed at rest; disable culling so animated poses never pop out.
      if ((o as Mesh).isMesh) o.frustumCulled = false
    })
  }, [scene])

  useEffect(() => {
    actions.idle?.reset().fadeIn(0.2).play()
    root.current?.rotation.set(0, 0, 0) // faces +z: south, toward the reception
  }, [actions, run])

  useFrame((_, rawDelta) => {
    const g = root.current
    if (!g) return
    const delta = Math.min(rawDelta, 0.1)
    if (useGame.getState().phase !== 'inside') return
    const dx = playerPosition.x - spawn.x
    const dz = playerPosition.z - spawn.z
    if (dx * dx + dz * dz > WATCH_RANGE * WATCH_RANGE) return
    const facing = Math.atan2(dx, dz)
    const diff = Math.atan2(Math.sin(facing - g.rotation.y), Math.cos(facing - g.rotation.y))
    g.rotation.y += diff * Math.min(1, TURN_RATE * delta)
  })

  return (
    <group ref={root} position={[spawn.x, 0, spawn.z]}>
      <primitive object={scene} />
    </group>
  )
}

useGLTF.preload(MODEL_URL)
