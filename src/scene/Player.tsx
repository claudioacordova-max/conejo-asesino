import { useKeyboardControls } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useRef } from 'react'
import { Group, Vector3 } from 'three'
import { look, moveInput } from '../game/controls'
import { Control } from '../game/input'
import { START, cameraBlocked, collideCircle, hasEntered } from '../game/level'
import { useGame } from '../game/store'

// Placeholder security guard (capsule + head) with a third-person camera that orbits it.
// Movement is camera-relative: pushing the joystick forward walks away from the camera.
const WALK_SPEED = 4 // m/s, provisional until the designer sets it in GAME.md
export const PLAYER_RADIUS = 0.35
const CAMERA_DISTANCE = 4.5
const HIDE_BODY_BELOW = 1.0 // m: closer than this the camera is at the guard's head and the body is hidden
const CAMERA_TARGET_HEIGHT = 1.4
const CAMERA_STEP = 0.15 // m between collision samples along the camera ray
const TURN_RATE = 12 // how fast the body faces the walking direction

/** Player position on the ground, shared with the scene (lamp selection, later the creatures). */
export const playerPosition = { x: START.x, z: START.z }

const dir = new Vector3()
const target = new Vector3()
const ray = new Vector3()

export default function Player() {
  const body = useRef<Group>(null)
  const model = useRef<Group>(null) // meshes only: hiding it must not hide the light (that would recompile shaders)
  const cameraDistance = useRef(CAMERA_DISTANCE)
  const snapCamera = useRef(true)
  const run = useGame((s) => s.run)
  const [, getKeys] = useKeyboardControls<Control>()

  useLayoutEffect(() => {
    body.current?.position.set(START.x, 0, START.z)
    body.current?.rotation.set(0, START.facing, 0)
    playerPosition.x = START.x
    playerPosition.z = START.z
    snapCamera.current = true
  }, [run])

  useFrame(({ camera }, rawDelta) => {
    const player = body.current
    if (!player) return
    const delta = Math.min(rawDelta, 0.1)
    const state = useGame.getState()
    const closed = state.phase === 'inside'

    if (state.screen === 'playing') {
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

      // Walls, props and (once inside) the closed main door.
      collideCircle(player.position, PLAYER_RADIUS, closed)
      if (!closed && hasEntered(player.position, PLAYER_RADIUS)) state.enterBuilding()
    }
    playerPosition.x = player.position.x
    playerPosition.z = player.position.z

    // Third-person camera: orbit at (yaw, pitch); pulled in when a wall, the ceiling or a lintel is in the way.
    target.set(player.position.x, CAMERA_TARGET_HEIGHT, player.position.z)
    const horiz = Math.cos(look.pitch)
    ray.set(Math.sin(look.yaw) * horiz, Math.sin(look.pitch), Math.cos(look.yaw) * horiz)
    // The target (head height above the player's centre) is always in open space, so distance 0 is always safe.
    const inside = useGame.getState().phase === 'inside'
    let free = CAMERA_DISTANCE
    for (let d = CAMERA_STEP; d <= CAMERA_DISTANCE; d += CAMERA_STEP) {
      if (cameraBlocked(target.x + ray.x * d, target.y + ray.y * d, target.z + ray.z * d, inside)) {
        free = d - CAMERA_STEP
        break
      }
    }
    // Pull in at once (never show the inside of a wall); ease back out when the way clears.
    if (snapCamera.current || free < cameraDistance.current) cameraDistance.current = free
    else cameraDistance.current += (free - cameraDistance.current) * (1 - Math.exp(-4 * delta))
    snapCamera.current = false
    camera.position.copy(target).addScaledVector(ray, cameraDistance.current)
    camera.lookAt(target)
    if (model.current) model.current.visible = cameraDistance.current > HIDE_BODY_BELOW
  })

  return (
    <group ref={body}>
      <group ref={model}>
        <mesh position={[0, 0.85, 0]}>
          <capsuleGeometry args={[PLAYER_RADIUS, 0.9, 4, 10]} />
          <meshStandardMaterial color="#56657c" roughness={0.8} />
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
      </group>
      {/* Faint fill light over the guard so the guard and the darkest stretches stay readable. */}
      <pointLight position={[0, 2.5, -0.2]} color="#d8c8b0" intensity={2.6} distance={9} decay={1.5} />
    </group>
  )
}
