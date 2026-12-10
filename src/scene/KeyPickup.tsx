import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import { Group, type PointLight } from 'three'
import { KEY_SPOT, KEY_TABLE } from '../game/level'
import { useGame } from '../game/store'

// The exit key on a small table at the far end of the building. It bobs and glows faintly so it reads in the dark
// north corridor; once taken it disappears (the light only dims to zero: removing a light recompiles shaders).
const LEG = 0.05

export default function KeyPickup() {
  const key = useRef<Group>(null)
  const glow = useRef<PointLight>(null)
  const w = KEY_TABLE.maxX - KEY_TABLE.minX
  const d = KEY_TABLE.maxZ - KEY_TABLE.minZ
  const h = KEY_TABLE.h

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
    <group position={[KEY_SPOT.x, 0, KEY_SPOT.z]}>
      {/* Table: top and four legs. */}
      <mesh position={[0, h - 0.03, 0]}>
        <boxGeometry args={[w, 0.06, d]} />
        <meshStandardMaterial color="#4a3a2c" roughness={0.8} />
      </mesh>
      {[
        [-1, -1],
        [1, -1],
        [-1, 1],
        [1, 1],
      ].map(([sx, sz]) => (
        <mesh key={`${sx}${sz}`} position={[sx * (w / 2 - LEG), (h - 0.06) / 2, sz * (d / 2 - LEG)]}>
          <boxGeometry args={[LEG, h - 0.06, LEG]} />
          <meshStandardMaterial color="#3a2d22" roughness={0.8} />
        </mesh>
      ))}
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
      <pointLight ref={glow} position={[0, h + 0.5, 0.3]} color="#ffd27a" intensity={1.6} distance={4} decay={1.6} />
    </group>
  )
}
