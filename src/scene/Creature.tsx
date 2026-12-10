import { useAnimations, useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { Group, type Mesh } from 'three'
import { cellCenter, cellMin } from '../game/level'
import { useGame } from '../game/store'
import { playerPosition } from './Player'

// Creatures modelled in Blender (art-source/<name>/build_<name>.py). Display placement for now: each stands in the
// main corridor facing the reception, in its idle loop, slowly turning to face the player once they are inside.
// No chase yet: their rules and speeds are still open questions in GAME.md.
export type CreatureName = 'conejo' | 'gato' | 'oso'

const WATCH_RANGE = 16 // m: within this distance it turns to face the player
const TURN_RATE = 1.5
const MAIN_CORRIDOR_Z = cellMin(0, 13).z // boundary between rows 12 and 13 of LEVEL_MAP

/** Display spots along the main corridor: the rabbit in front of the reception, cat to the west, bear to the east. */
export const DISPLAY_SPOTS: Record<CreatureName, { x: number; z: number }> = {
  conejo: { x: cellMin(14, 0).x, z: MAIN_CORRIDOR_Z },
  gato: { x: cellCenter(6, 0).x, z: MAIN_CORRIDOR_Z },
  oso: { x: cellCenter(21, 0).x, z: MAIN_CORRIDOR_Z },
}

const url = (name: CreatureName) => `/models/${name}.glb`

export default function Creature({ name }: { name: CreatureName }) {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(url(name))
  const { actions } = useAnimations(animations, root)
  const run = useGame((s) => s.run)
  const spot = DISPLAY_SPOTS[name]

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
    const dx = playerPosition.x - spot.x
    const dz = playerPosition.z - spot.z
    if (dx * dx + dz * dz > WATCH_RANGE * WATCH_RANGE) return
    const facing = Math.atan2(dx, dz)
    const diff = Math.atan2(Math.sin(facing - g.rotation.y), Math.cos(facing - g.rotation.y))
    g.rotation.y += diff * Math.min(1, TURN_RATE * delta)
  })

  return (
    <group ref={root} position={[spot.x, 0, spot.z]}>
      <primitive object={scene} />
    </group>
  )
}

for (const name of Object.keys(DISPLAY_SPOTS) as CreatureName[]) useGLTF.preload(url(name))
