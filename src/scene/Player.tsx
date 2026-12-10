import { useKeyboardControls } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import { Group, Vector3 } from 'three'
import { look, moveInput } from '../game/controls'
import { Control } from '../game/input'
import { useGame } from '../game/store'
import { trees, WORLD_RADIUS } from './World'

// Placeholder character (capsule + head) with a third-person camera that orbits it.
// Movement is camera-relative: pushing the joystick forward walks away from the camera.
const WALK_SPEED = 4 // m/s, provisional until the designer sets it in GAME.md
const PLAYER_RADIUS = 0.35
const CAMERA_DISTANCE = 4.5
const CAMERA_TARGET_HEIGHT = 1.4
const TURN_RATE = 12 // how fast the body faces the walking direction

const dir = new Vector3()
const target = new Vector3()
const desiredCamera = new Vector3()

export default function Player() {
  const body = useRef<Group>(null)
  const run = useGame((s) => s.run)
  const [, getKeys] = useKeyboardControls<Control>()

  useEffect(() => {
    body.current?.position.set(0, 0, 0)
    body.current?.rotation.set(0, 0, 0)
  }, [run])

  useFrame(({ camera }, rawDelta) => {
    const player = body.current
    if (!player) return
    const delta = Math.min(rawDelta, 0.1)
    const playing = useGame.getState().screen === 'playing'

    if (playing) {
      const keys = getKeys()
      let ix = moveInput.x + (keys.right ? 1 : 0) - (keys.left ? 1 : 0)
      let iy = moveInput.y + (keys.forward ? 1 : 0) - (keys.back ? 1 : 0)
      const len = Math.hypot(ix, iy)
      if (len > 1) {
        ix /= len
        iy /= len
      }

      if (len > 0.05) {
        // Camera forward on the ground is (-sin yaw, -cos yaw); right is (cos yaw, -sin yaw).
        const s = Math.sin(look.yaw)
        const c = Math.cos(look.yaw)
        dir.set(ix * c - iy * s, 0, -ix * s - iy * c)
        player.position.addScaledVector(dir, WALK_SPEED * delta)
        const facing = Math.atan2(dir.x, dir.z)
        const diff = Math.atan2(Math.sin(facing - player.rotation.y), Math.cos(facing - player.rotation.y))
        player.rotation.y += diff * Math.min(1, TURN_RATE * delta)
      }

      // Push out of tree trunks and keep inside the forest.
      for (const t of trees) {
        const dx = player.position.x - t.x
        const dz = player.position.z - t.z
        const min = PLAYER_RADIUS + t.r
        const d2 = dx * dx + dz * dz
        if (d2 < min * min && d2 > 1e-6) {
          const d = Math.sqrt(d2)
          player.position.x = t.x + (dx / d) * min
          player.position.z = t.z + (dz / d) * min
        }
      }
      const r = Math.hypot(player.position.x, player.position.z)
      if (r > WORLD_RADIUS) player.position.multiplyScalar(WORLD_RADIUS / r)
    }

    // Third-person camera: orbit behind the player at (yaw, pitch), eased.
    target.set(player.position.x, CAMERA_TARGET_HEIGHT, player.position.z)
    const horiz = Math.cos(look.pitch) * CAMERA_DISTANCE
    desiredCamera.set(
      target.x + Math.sin(look.yaw) * horiz,
      target.y + Math.sin(look.pitch) * CAMERA_DISTANCE,
      target.z + Math.cos(look.yaw) * horiz,
    )
    camera.position.lerp(desiredCamera, 1 - Math.exp(-10 * delta))
    camera.lookAt(target)
  })

  return (
    <group ref={body}>
      <mesh position={[0, 0.85, 0]}>
        <capsuleGeometry args={[PLAYER_RADIUS, 0.9, 4, 10]} />
        <meshStandardMaterial color="#8a8f99" roughness={0.8} />
      </mesh>
      <mesh position={[0, 1.62, 0]}>
        <sphereGeometry args={[0.22, 14, 10]} />
        <meshStandardMaterial color="#c9b29a" roughness={0.7} />
      </mesh>
      {/* Nose marker so the facing direction reads at a glance. */}
      <mesh position={[0, 1.62, 0.2]}>
        <boxGeometry args={[0.08, 0.08, 0.1]} />
        <meshStandardMaterial color="#c9b29a" />
      </mesh>
      {/* Faint light carried by the player: the only warm light in the forest. */}
      <pointLight position={[0, 3.2, 1.6]} color="#ffcf8a" intensity={5} distance={14} decay={1.4} />
    </group>
  )
}
