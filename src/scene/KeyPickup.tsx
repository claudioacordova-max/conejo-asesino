import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import { Group, type PointLight } from 'three'
import { KEY_SPOTS } from '../game/level'
import { useGame } from '../game/store'

// The exit key, on one of the tables or desks of KEY_SPOTS (drawn anew every run; the furniture is in Furniture.tsx).
// It bobs and glows faintly so it reads in the dark; once taken it disappears (the light only dims to zero: removing
// a light recompiles shaders).

export default function KeyPickup() {
  const key = useRef<Group>(null)
  const glow = useRef<PointLight>(null)
  const spot = KEY_SPOTS[useGame((s) => s.keySpot)]
  const h = spot.y

  useFrame(({ clock }) => {
    const taken = useGame.getState().hasKey
    const t = clock.elapsedTime
    if (key.current) {
      key.current.visible = !taken
      key.current.rotation.y = t * 1.2
      key.current.position.y = h + 0.16 + Math.sin(t * 2.2) * 0.03
    }
    if (glow.current) glow.current.intensity = taken ? 0 : 1.6 + Math.sin(t * 3) * 0.3
  })

  return (
    <group position={[spot.x, 0, spot.z]}>
      {/* The key: ring bow, shaft and two teeth, brass with a little emission. */}
      <group ref={key} rotation={[0, 0, 0]}>
        <group rotation={[0, 0, Math.PI / 2]}>
          <mesh position={[0, 0.1, 0]}>
            <torusGeometry args={[0.055, 0.016, 6, 14]} />
            <meshStandardMaterial color="#d9b44a" emissive="#7a5a10" emissiveIntensity={0.8} metalness={0.7} roughness={0.35} />
          </mesh>
          <mesh position={[0, -0.02, 0]}>
            <boxGeometry args={[0.022, 0.19, 0.022]} />
            <meshStandardMaterial color="#d9b44a" emissive="#7a5a10" emissiveIntensity={0.8} metalness={0.7} roughness={0.35} />
          </mesh>
          <mesh position={[0.03, -0.09, 0]}>
            <boxGeometry args={[0.04, 0.02, 0.02]} />
            <meshStandardMaterial color="#d9b44a" emissive="#7a5a10" emissiveIntensity={0.8} metalness={0.7} roughness={0.35} />
          </mesh>
          <mesh position={[0.025, -0.05, 0]}>
            <boxGeometry args={[0.03, 0.02, 0.02]} />
            <meshStandardMaterial color="#d9b44a" emissive="#7a5a10" emissiveIntensity={0.8} metalness={0.7} roughness={0.35} />
          </mesh>
        </group>
      </group>
      <pointLight ref={glow} position={[0, h + 0.5, 0]} color="#ffd27a" intensity={1.6} distance={4} decay={1.6} />
    </group>
  )
}
