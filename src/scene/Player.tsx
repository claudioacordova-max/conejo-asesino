import { useAnimations, useGLTF, useKeyboardControls } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { Suspense, useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { Group, LoopOnce, Object3D, SpotLight, Vector3, type AnimationAction, type Mesh } from 'three'
import { look, moveInput } from '../game/controls'
import { Control } from '../game/input'
import { KEY_SPOT, START, cameraBlocked, collideCircle, hasEntered, isOutside } from '../game/level'
import { entranceClosed, isLive, useGame } from '../game/store'

// Security guard (Blender model, art-source/guardia/build_guardia.py) with a third-person camera that orbits it.
// Movement is camera-relative: pushing the joystick forward walks away from the camera.
const WALK_SPEED = 4 // m/s, provisional until the designer sets it in GAME.md
export const PLAYER_RADIUS = 0.35
const CAMERA_DISTANCE = 4.5
const HIDE_BODY_BELOW = 1.0 // m: closer than this the camera is at the guard's head and the body is hidden
const CAMERA_TARGET_HEIGHT = 1.4
const CAMERA_STEP = 0.15 // m between collision samples along the camera ray
const TURN_RATE = 12 // how fast the body faces the walking direction
const MODEL_URL = '/models/guardia.glb'
// Speeds the clips were authored at (m/s): the playback rate follows the real speed so feet do not slide.
const CLIP_WALK_SPEED = 1.4
const CLIP_RUN_SPEED = 4
const RUN_ABOVE = 2.4 // m/s: switch walk -> run
const KEY_PICK_RADIUS = 1.3 // m from the key's table centre

/** Player position on the ground, shared with the scene (lamp selection, later the creatures). */
export const playerPosition = { x: START.x, z: START.z }
/** Current ground speed (m/s) and whether the body is drawn, read by the guard model each frame. */
const motion = { speed: 0, showBody: true }

const dir = new Vector3()
const target = new Vector3()
const ray = new Vector3()

export default function Player() {
  const body = useRef<Group>(null)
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
    const closed = entranceClosed(state)

    if (!isLive(state)) motion.speed = 0
    if (isLive(state)) {
      const keys = getKeys()
      let ix = moveInput.x + (keys.right ? 1 : 0) - (keys.left ? 1 : 0)
      let iy = moveInput.y + (keys.forward ? 1 : 0) - (keys.back ? 1 : 0)
      const len = Math.hypot(ix, iy)
      if (len > 1) {
        ix /= len
        iy /= len
      }

      motion.speed = len > 0.05 ? WALK_SPEED * Math.min(len, 1) : 0
      if (len > 0.05) {
        // Camera forward on the ground is (-sin yaw, -cos yaw); right is (cos yaw, -sin yaw).
        const s = Math.sin(look.yaw)
        const c = Math.cos(look.yaw)
        dir.set(ix * c - iy * s, 0, -ix * s - iy * c)
        player.position.addScaledVector(dir, WALK_SPEED * len * delta)
        const facing = Math.atan2(dir.x, dir.z)
        const diff = Math.atan2(Math.sin(facing - player.rotation.y), Math.cos(facing - player.rotation.y))
        player.rotation.y += diff * Math.min(1, TURN_RATE * delta)
      }

      // Walls, props and (once inside) the closed main door.
      collideCircle(player.position, PLAYER_RADIUS, closed)
      if (state.phase === 'street' && hasEntered(player.position, PLAYER_RADIUS)) state.enterBuilding()
      if (!state.hasKey && Math.hypot(player.position.x - KEY_SPOT.x, player.position.z - KEY_SPOT.z) < KEY_PICK_RADIUS)
        state.pickKey()
      if (state.hasKey && isOutside(player.position)) state.win()
    }
    playerPosition.x = player.position.x
    playerPosition.z = player.position.z

    // Third-person camera: orbit at (yaw, pitch); pulled in when a wall, the ceiling or a lintel is in the way.
    target.set(player.position.x, CAMERA_TARGET_HEIGHT, player.position.z)
    const horiz = Math.cos(look.pitch)
    ray.set(Math.sin(look.yaw) * horiz, Math.sin(look.pitch), Math.cos(look.yaw) * horiz)
    // The target (head height above the player's centre) is always in open space, so distance 0 is always safe.
    const inside = closed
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
    motion.showBody = cameraDistance.current > HIDE_BODY_BELOW
  })

  return (
    <group ref={body}>
      <Suspense fallback={null}>
        <GuardModel />
      </Suspense>
      {/* Faint fill light over the guard so the guard and the darkest stretches stay readable. */}
      <pointLight position={[0, 2.5, -0.2]} color="#d8c8b0" intensity={2.6} distance={9} decay={1.5} />
    </group>
  )
}

// The rigged guard: picks idle / walk / run from the ground speed and carries a flashlight beam on the
// `linterna_luz` bone (its local +Y is the beam direction).
function GuardModel() {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(MODEL_URL)
  const { actions } = useAnimations(animations, root)
  const current = useRef<AnimationAction | null>(null)

  const meshes = useMemo(() => {
    const list: Mesh[] = []
    scene.traverse((o) => {
      if ((o as Mesh).isMesh) {
        // Skinned bounds are computed at rest; disable culling so animated poses never pop out.
        o.frustumCulled = false
        list.push(o as Mesh)
      }
    })
    return list
  }, [scene])

  const beam = useMemo(() => {
    const light = new SpotLight('#fff1d6', 14, 16, 0.42, 0.55, 1.4)
    const aim = new Object3D()
    aim.position.set(0, 1, 0)
    light.target = aim
    return { light, aim }
  }, [])

  useEffect(() => {
    const tip = scene.getObjectByName('linterna_luz')
    if (!tip) return
    tip.add(beam.light, beam.aim)
    return () => {
      tip.remove(beam.light, beam.aim)
    }
  }, [scene, beam])

  useFrame(() => {
    const caught = useGame.getState().outcome === 'caught'
    const name = caught ? 'caught' : motion.speed > RUN_ABOVE ? 'run' : motion.speed > 0 ? 'walk' : 'idle'
    const next = actions[name]
    if (next && next !== current.current) {
      if (caught) {
        next.setLoop(LoopOnce, 1)
        next.clampWhenFinished = true
      }
      next.reset().fadeIn(0.15).play()
      current.current?.fadeOut(0.2)
      current.current = next
    }
    if (actions.walk) actions.walk.timeScale = Math.max(0.6, motion.speed / CLIP_WALK_SPEED)
    if (actions.run) actions.run.timeScale = Math.max(0.6, motion.speed / CLIP_RUN_SPEED)
    // Hide only the meshes when the camera is at the head: hiding lights would recompile shaders.
    for (const m of meshes) m.visible = motion.showBody
  })

  return (
    <group ref={root}>
      <primitive object={scene} />
    </group>
  )
}

useGLTF.preload(MODEL_URL)
