import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { Group, type Mesh, type MeshStandardMaterial, type PointLight } from 'three'
import { KEY_SPOTS } from '../game/level'
import { useGame } from '../game/store'
import { useKnife } from './knife'

// The knife the guard can find: on another of the KEY_SPOTS tables (drawn every run, never the key's). Like the key,
// it turns slowly above the table with a faint cold glow so it reads in the dark, and disappears once taken.
export default function KnifePickup() {
  const holder = useRef<Group>(null)
  const glow = useRef<PointLight>(null)
  const spot = KEY_SPOTS[useGame((s) => s.knifeSpot)]
  const base = useKnife()
  const knife = useMemo(() => {
    const k = base
    k.scale.setScalar(1.8) // larger than in the hand, so it reads from the camera
    // Its own materials with a faint glow (the knife in the hand stays plain).
    k.traverse((o) => {
      const m = o as Mesh
      if (!m.isMesh) return
      const mat = m.material as MeshStandardMaterial
      mat.emissive.set(mat.metalness > 0.5 ? '#6f8299' : '#2a2a2a')
      mat.emissiveIntensity = 0.7
      m.material = mat
    })
    k.rotation.z = Math.PI / 2 // lying flat-ish, blade sideways
    return k
  }, [base])

  useFrame(({ clock }) => {
    const taken = useGame.getState().hasKnife
    const t = clock.elapsedTime
    if (holder.current) {
      holder.current.visible = !taken
      holder.current.rotation.y = t * 1.1
      holder.current.position.y = spot.y + 0.3 + Math.sin(t * 2.2 + 1) * 0.03
    }
    if (glow.current) glow.current.intensity = taken ? 0 : 1.4 + Math.sin(t * 3 + 1) * 0.3
  })

  return (
    <group position={[spot.x, 0, spot.z]}>
      <group ref={holder}>
        <primitive object={knife} />
      </group>
      <pointLight ref={glow} position={[0, spot.y + 0.5, 0]} color="#bcd4ff" intensity={1.4} distance={4} decay={1.6} />
    </group>
  )
}
