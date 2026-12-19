import { useAnimations, useGLTF, useKeyboardControls } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { Suspense, useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import {
  Group,
  LoopOnce,
  Object3D,
  AdditiveBlending,
  ConeGeometry,
  DoubleSide,
  LoopRepeat,
  Mesh as ThreeMesh,
  MeshBasicMaterial,
  PointLight,
  Quaternion,
  SpotLight,
  Vector3,
  type AnimationAction,
  type Mesh,
} from 'three'
import { clipPhase, crossedHalf } from '../audio/cues'
import { guardStep } from '../audio/engine'
import { guard, stabbing, updateStab } from '../game/combat'
import { PITCH_MIN, beam, look, moveInput } from '../game/controls'
import { Control } from '../game/input'
import { beamFactor } from '../game/battery'
import { HIDE_SPOTS, ITEM_SPOTS, KEY_SPOTS, START, cameraBlocked, collideCircle, hasEntered, isOutside } from '../game/level'
import { devEnabled } from '../game/debug'
import { DANCE_SPOT, danceClip, danceTime, defeatFall, ending, endingFx, guardVictory, orbitShot } from '../game/ending'
import { lightClock, updateGuardLight } from '../game/light'
import { paceFor, speedFor, type HeldPace, type Pace } from '../game/pace'
import { guardNoise, updateGuardNoise } from '../game/perception'
import { nearestHideSpot, playerPosition } from '../game/senses'
import { entranceClosed, isLive, useGame } from '../game/store'
import { useKnife } from './knife'
import { beamTexture } from './textures'

// Security guard (Blender model, art-source/guardia/build_guardia.py) with a third-person camera that orbits it.
// Movement is camera-relative: pushing the joystick forward walks away from the camera. The push picks one of
// three paces (sneak, walk, run; game/pace.ts) that sets the speed, the animation and the footstep noise.
// The flashlight is held steady in the right hand and aims where the camera looks (see aimArm).
export const PLAYER_RADIUS = 0.35
const CAMERA_DISTANCE = 4.5
const HIDE_BODY_BELOW = 1.0 // m: closer than this the camera is at the guard's head and the body is hidden
const CAMERA_TARGET_HEIGHT = 1.4
const CAMERA_STEP = 0.15 // m between collision samples along the camera ray
const TURN_RATE = 12 // how fast the body faces the walking direction
const MODEL_URL = '/models/guardia.glb'
// Speeds the clips were authored at (m/s): the playback rate follows the real speed so feet do not slide.
const CLIP_SNEAK_SPEED = 1.3
const CLIP_WALK_SPEED = 1.4
const CLIP_RUN_SPEED = 4
const PACE_CLIP = { quieto: 'idle', sigilo: 'sneak', caminar: 'walk', correr: 'run' } as const
// Flashlight aim (provisional): the beam follows the camera's view within this much yaw either side of the body;
// beyond it the arm stays at the limit, and a standing guard turns to follow.
const BEAM_YAW_LIMIT = 0.95 // rad, about 55°
const BODY_FOLLOW_RATE = 7
const BEAM_PITCH_GAIN = 0.5 // beam pitch per camera pitch: looking down more points the beam lower (gently, so it reaches far)
const BEAM_PITCH_MIN = -0.7 // rad, at most about 40° down
const BEAM_PITCH_MAX = 0.1
const BEAM_SMOOTH = 10 // 1/s: the beam eases to the camera's view, so it never trembles
// The beam (designer: the flashlight has to be useful): reaches 8–10 m down a dark corridor, wide enough to see doors
// and walls at the sides while running. Off, the building stays very dark, so switching it off is a real cost.
const BEAM_INTENSITY = 45
const BEAM_DISTANCE = 22 // m
const BEAM_ANGLE = 0.56 // rad, ~32° half-angle
const BEAM_PENUMBRA = 0.6
const BEAM_DECAY = 1.1
// Faint fill light over the guard: with the flashlight off it drops low, so «you can hardly see» (GAME.md) while
// nearby walls and doors still read, very dark, in the ambient light. Only the intensity changes (no recompiles).
const FILL_ON = 2.6
const FILL_OFF = 0.7
const FILL_AT = new Vector3(0, 2.5, -0.2)
// The victory dance: the same light comes round with the camera, so the guard never dances as a dark silhouette.
const FILL_DANCE = 13
const KEY_PICK_RADIUS = 1.3 // m from the key, the knife or a battery
// Hidden view: under a desk the eye is low, looking out from under the top; in a wardrobe it looks out through the
// door's slats. The look drag turns the view at most this far either side of straight out.
const HIDDEN_EYE = { escritorio: { y: 0.42, out: -0.08 }, armario: { y: 1.58, out: 0.06 } }
const HIDDEN_YAW = 0.85

export { playerPosition }
/** Current ground speed (m/s), body yaw and whether the body is drawn, read by the guard model each frame. */
const motion = { speed: 0, facing: START.facing, showBody: true }
let lastPace: Pace = 'quieto'

const dir = new Vector3()
const target = new Vector3()
const ray = new Vector3()

const wrapAngle = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))
/** The camera's forward direction on the ground, as a yaw (0 = +z): where the beam wants to point. */
const beamGoalYaw = () => look.yaw + Math.PI
/** The beam's pitch for the camera's pitch: the camera looks down at the guard, the beam a little less. */
const beamGoalPitch = () =>
  Math.min(BEAM_PITCH_MAX, Math.max(BEAM_PITCH_MIN, -(look.pitch - PITCH_MIN) * BEAM_PITCH_GAIN - 0.04))

const UP = new Vector3(0, 1, 0)
const NO_TURN = new Quaternion()
const qTurn = new Quaternion()
const qBone = new Quaternion()
const qParent = new Quaternion()
const vNow = new Vector3()
const vWant = new Vector3()

/**
 * Points the flashlight: after the animation mixer has posed the arm, turns the upper arm about the shoulder so the
 * beam bone's +Y (the light's direction) points at (yaw, pitch) in the world. The whole arm turns rigidly, so the
 * hand keeps the firm grip authored in Blender; the clips' own torso sway is cancelled as well. `weight` blends from
 * the clip's pose (0) to fully aimed (1).
 */
function aimArm(upper: Object3D, tip: Object3D, yaw: number, pitch: number, weight: number) {
  if (weight <= 0 || !upper.parent) return
  tip.getWorldQuaternion(qBone)
  vNow.copy(UP).applyQuaternion(qBone)
  vWant.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch))
  qTurn.setFromUnitVectors(vNow, vWant)
  if (weight < 1) qTurn.slerpQuaternions(NO_TURN, qBone.copy(qTurn), weight)
  upper.getWorldQuaternion(qBone)
  upper.parent.getWorldQuaternion(qParent)
  upper.quaternion.copy(qParent.invert().multiply(qTurn.multiply(qBone)))
}

/** The flashlight is lit (on, with charge) and how strong its beam is now (low battery dims and flickers it). */
function flashlightBeam(s: { flashlightOn: boolean; battery: number }): number {
  return s.flashlightOn && s.battery > 0 ? beamFactor(s.battery, lightClock.t) : 0
}

/**
 * Once per frame: what the creatures' eyes need about the guard's light (zone light, beam on, where the beam lands;
 * game/light.ts), and the fill light over the guard, eased between on and off.
 */
function shareLight(s: { flashlightOn: boolean; battery: number }, hidden: boolean, fill: PointLight | null, delta: number) {
  const on = s.flashlightOn && s.battery > 0
  updateGuardLight(playerPosition, on, flashlightBeam(s), beam.yaw, beam.pitch, hidden)
  if (fill) fill.intensity += ((on ? FILL_ON : FILL_OFF) - fill.intensity) * Math.min(1, delta * 5)
}

export default function Player() {
  const body = useRef<Group>(null)
  const cameraDistance = useRef(CAMERA_DISTANCE)
  const snapCamera = useRef(true)
  const wasHidden = useRef<number | null>(null)
  const fill = useRef<PointLight>(null)
  const run = useGame((s) => s.run)
  const [, getKeys] = useKeyboardControls<Control>()

  useLayoutEffect(() => {
    body.current?.position.set(START.x, 0, START.z)
    body.current?.rotation.set(0, START.facing, 0)
    if (body.current) body.current.rotation.order = 'YXZ' // the defeat lays the body back about its own x axis
    playerPosition.x = START.x
    playerPosition.z = START.z
    snapCamera.current = true
    wasHidden.current = null
    // Dev server or ?dev: lets the browser console move the guard when testing rooms.
    if (import.meta.env.DEV || devEnabled) (window as unknown as { __guard?: unknown }).__guard = body.current
  }, [run])

  useFrame(({ camera }, rawDelta) => {
    const player = body.current
    if (!player) return
    const delta = Math.min(rawDelta, 0.1)
    const state = useGame.getState()
    const closed = entranceClosed(state)

    // The endings (game/ending.ts): the scripted guard; the camera is src/scene/Ending.tsx's.
    if (ending.kind) {
      motion.showBody = true
      lastPace = 'quieto'
      updateGuardNoise('quieto', 0, 0)
      if (ending.kind === 'victoria') {
        const pose = guardVictory(ending.t)
        player.position.set(pose.x, 0, pose.z)
        player.rotation.set(0, pose.facing, 0)
        motion.speed = pose.speed
      } else {
        const fall = defeatFall(ending.t)
        player.rotation.x = -fall.tilt
        player.position.y = fall.lift
        motion.speed = 0
      }
      motion.facing = player.rotation.y
      playerPosition.x = player.position.x
      playerPosition.z = player.position.z
      if (fill.current) {
        const dance = danceTime(ending.t)
        if (dance !== null) {
          const { pos } = orbitShot(dance)
          fill.current.position.set((pos.x - DANCE_SPOT.x) * 0.5, 2, (pos.z - DANCE_SPOT.z) * 0.5) // the body faces 0: local = world
        } else fill.current.position.copy(FILL_AT)
        fill.current.intensity += ((dance !== null ? FILL_DANCE : FILL_ON) - fill.current.intensity) * Math.min(1, delta * 5)
      }
      return
    }
    fill.current?.position.copy(FILL_AT)

    // Hiding: the body waits at the hiding place's entry, invisible, and the camera looks out from inside.
    const hidden = state.hiddenIn
    if (hidden !== wasHidden.current) {
      const spot = HIDE_SPOTS[hidden ?? wasHidden.current!]
      player.position.set(spot.entry.x, 0, spot.entry.z)
      player.rotation.y = Math.atan2(spot.front.x, spot.front.z)
      if (hidden !== null) {
        look.yaw = player.rotation.y + Math.PI // camera behind the eye, so the view looks out of the front
        look.pitch = 0.24
      }
      snapCamera.current = true
      wasHidden.current = hidden
    }
    if (hidden !== null) {
      motion.speed = 0
      lastPace = 'quieto'
      updateGuardNoise('quieto', 0, 0)
      motion.showBody = false
      const spot = HIDE_SPOTS[hidden]
      const eye = HIDDEN_EYE[spot.kind]
      const out = Math.atan2(spot.front.x, spot.front.z) + Math.PI
      const off = Math.atan2(Math.sin(look.yaw - out), Math.cos(look.yaw - out))
      look.yaw = out + Math.max(-HIDDEN_YAW, Math.min(HIDDEN_YAW, off))
      const reach = spot.prop.def.d / 2 + eye.out
      camera.position.set(
        spot.prop.x + spot.front.x * reach,
        eye.y,
        spot.prop.z + spot.front.z * reach,
      )
      target.set(camera.position.x - Math.sin(look.yaw), eye.y - (look.pitch - 0.24) * 0.6, camera.position.z - Math.cos(look.yaw))
      camera.lookAt(target)
      playerPosition.x = player.position.x
      playerPosition.z = player.position.z
      shareLight(state, true, fill.current, delta)
      return
    }

    let pace: Pace = 'quieto'
    let push = 0
    if (!isLive(state)) motion.speed = 0
    if (isLive(state)) {
      const keys = getKeys()
      const kx = (keys.right ? 1 : 0) - (keys.left ? 1 : 0)
      const ky = (keys.forward ? 1 : 0) - (keys.back ? 1 : 0)
      let ix = moveInput.x + kx
      let iy = moveInput.y + ky
      const len = Math.hypot(ix, iy)
      if (len > 1) {
        ix /= len
        iy /= len
      }
      push = Math.min(len, 1)
      // Keyboard: WASD walks, Shift runs, C sneaks. The joystick: the push picks the pace (game/pace.ts).
      const held: HeldPace = kx || ky ? (keys.run ? 'correr' : keys.sneak ? 'sigilo' : 'caminar') : null

      const now = state.elapsed
      const striking = stabbing(now)
      pace = striking ? 'quieto' : paceFor(push, lastPace, held)
      motion.speed = speedFor(pace, push, held)
      if (striking) {
        // The stab commits: no walking, the body turns fast to where the stab aims (aim assist in combat.ts).
        const diff = Math.atan2(Math.sin(guard.facing - player.rotation.y), Math.cos(guard.facing - player.rotation.y))
        player.rotation.y += diff * Math.min(1, 30 * delta)
      } else if (pace !== 'quieto') {
        // Camera forward on the ground is (-sin yaw, -cos yaw); right is (cos yaw, -sin yaw).
        const s = Math.sin(look.yaw)
        const c = Math.cos(look.yaw)
        dir.set(ix * c - iy * s, 0, -ix * s - iy * c).normalize()
        player.position.addScaledVector(dir, motion.speed * delta)
        const facing = Math.atan2(dir.x, dir.z)
        const diff = Math.atan2(Math.sin(facing - player.rotation.y), Math.cos(facing - player.rotation.y))
        player.rotation.y += diff * Math.min(1, TURN_RATE * delta)
      } else {
        // Standing: when the camera looks further round than the arm can aim, the body turns in place to follow.
        const rel = wrapAngle(beamGoalYaw() - player.rotation.y)
        const over = Math.abs(rel) - BEAM_YAW_LIMIT
        if (over > 0) player.rotation.y += Math.sign(rel) * over * Math.min(1, BODY_FOLLOW_RATE * delta)
      }
      lastPace = pace

      if (!striking) guard.facing = player.rotation.y
      updateStab(now)

      // Walls, props and (once inside) the closed main door.
      collideCircle(player.position, PLAYER_RADIUS, closed)
      if (state.phase === 'street' && hasEntered(player.position, PLAYER_RADIUS)) state.enterBuilding()
      const key = KEY_SPOTS[state.keySpot]
      if (!state.hasKey && Math.hypot(player.position.x - key.x, player.position.z - key.z) < KEY_PICK_RADIUS)
        state.pickKey()
      const knife = KEY_SPOTS[state.knifeSpot]
      if (!state.hasKnife && Math.hypot(player.position.x - knife.x, player.position.z - knife.z) < KEY_PICK_RADIUS)
        state.pickKnife()
      for (const i of state.cellSpots) {
        const cell = ITEM_SPOTS[i]
        if (!state.cellsTaken.includes(i) && Math.hypot(player.position.x - cell.x, player.position.z - cell.z) < KEY_PICK_RADIUS)
          state.pickCell(i)
      }
      const near = state.phase === 'inside' ? nearestHideSpot() : null
      state.setNear(near)
      if (state.hasKey && isOutside(player.position)) state.win()
    }
    playerPosition.x = player.position.x
    playerPosition.z = player.position.z
    motion.facing = player.rotation.y
    if (!isLive(state)) lastPace = 'quieto'
    updateGuardNoise(pace, motion.speed, push) // the one pace: animation, footsteps, hearing (game/perception.ts)
    shareLight(useGame.getState(), false, fill.current, delta)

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
      {/* Faint fill light over the guard so the guard and the darkest stretches stay readable (low with the light off). */}
      <pointLight ref={fill} position={[0, 2.5, -0.2]} color="#d8c8b0" intensity={FILL_ON} distance={9} decay={1.5} />
    </group>
  )
}

// The rigged guard: plays idle / sneak / walk / run for the pace and carries a flashlight beam on the
// `linterna_luz` bone (its local +Y is the beam direction), aimed with the camera after the mixer runs. With the
// knife: the knife hangs from `cuchillo_mano` (left hand) and the attack button plays `stab`.
// glTF bone names lose their dots in three.js (PropertyBinding.sanitizeNodeName): `upperarm.R` -> `upperarmR`.
const bone = (root: Object3D, name: string) => root.getObjectByName(name.replace(/\./g, '')) ?? root.getObjectByName(name)
function GuardModel() {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(MODEL_URL)
  const { actions, mixer } = useAnimations(animations, root)
  const current = useRef<AnimationAction | null>(null)
  const endSerial = useRef(-1)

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

  const flashlight = useMemo(() => {
    const light = new SpotLight('#fff1d6', BEAM_INTENSITY, BEAM_DISTANCE, BEAM_ANGLE, BEAM_PENUMBRA, BEAM_DECAY)
    // A SpotLight starts at (0, 1, 0) (Object3D.DEFAULT_UP): put it at the bone (the flashlight's lens) and the target
    // ahead along +Y. With both at (0, 1, 0) the beam had no direction and lit almost nothing.
    light.position.set(0, 0, 0)
    const aim = new Object3D()
    aim.position.set(0, 1, 0)
    light.target = aim
    return { light, aim }
  }, [])

  // The dance's visible beam (game/ending.ts endingFx.beamCone): an open additive cone along the beam, so the sweep of
  // the flashlight reads in the street's haze. Same material setup as the lamps' beams (one shader program).
  const cone = useMemo(() => {
    const length = 7
    const geo = new ConeGeometry(Math.tan(BEAM_ANGLE * 0.8) * length, length, 18, 1, true)
    geo.translate(0, -length / 2, 0)
    geo.rotateX(Math.PI) // apex at the lens, opening along +Y (the beam)
    const mat = new MeshBasicMaterial({
      map: beamTexture(),
      color: '#ffe6b8',
      transparent: true,
      opacity: 0,
      blending: AdditiveBlending,
      depthWrite: false,
      side: DoubleSide,
      fog: true,
    })
    const mesh = new ThreeMesh(geo, mat)
    mesh.visible = false
    mesh.frustumCulled = false
    return mesh
  }, [])

  useEffect(() => {
    const tip = scene.getObjectByName('linterna_luz')
    if (!tip) return
    tip.add(flashlight.light, flashlight.aim, cone)
    return () => {
      tip.remove(flashlight.light, flashlight.aim, cone)
    }
  }, [scene, flashlight, cone])

  const arm = useMemo(() => ({ upper: bone(scene, 'upperarm.R'), tip: bone(scene, 'linterna_luz') }), [scene])
  const aimWeight = useRef(1)
  const aimSnap = useRef(true)
  const run = useGame((s) => s.run)
  useEffect(() => {
    aimSnap.current = true
  }, [run])

  const knife = useKnife()
  useEffect(() => {
    const grip = scene.getObjectByName('cuchillo_mano') ?? bone(scene, 'hand.L')
    if (!grip) return
    grip.add(knife)
    return () => {
      grip.remove(knife)
    }
  }, [scene, knife])

  const stepClip = useRef<AnimationAction | null>(null)
  const stepPhase = useRef(0)
  const lastStab = useRef(-Infinity)
  useEffect(() => {
    const stab = actions.stab
    if (!stab) return
    stab.setLoop(LoopOnce, 1)
    stab.clampWhenFinished = true
  }, [actions])

  useFrame((_, rawDelta) => {
    const delta = Math.min(rawDelta, 0.1)
    const state = useGame.getState()
    knife.visible = state.hasKnife && motion.showBody
    // Off: intensity 0 instead of removing the light, which would recompile every lit material. A low battery dims it
    // and makes it flicker (game/battery.ts).
    // The endings override it: on during the victory whatever the battery, blinking on the floor after a defeat.
    flashlight.light.intensity = BEAM_INTENSITY * (endingFx.flashlight ?? flashlightBeam(state))
    cone.visible = endingFx.beamCone > 0
    ;(cone.material as MeshBasicMaterial).opacity = endingFx.beamCone
    const caught = state.outcome === 'caught'

    // Victory: the scripted clips. The dance clips follow the ending's clock (the music's when it plays): their time
    // is set each frame and the mixer re-evaluated, never left to run on its own. A missing clip falls back to idle.
    if (ending.kind === 'victoria') {
      const pose = guardVictory(ending.t)
      const dc = danceClip(ending.t)
      const want = (dc && actions[dc.clip] ? dc.clip : null) ?? (actions[pose.clip] ? pose.clip : 'idle')
      const next = actions[want]
      const jumped = endSerial.current !== ending.serial
      endSerial.current = ending.serial
      if (next && next !== current.current) {
        if (jumped && ending.skipped) {
          // Skip: straight to the dance's frame 0, no blend from the run.
          mixer.stopAllAction()
          next.reset().play()
        } else {
          next.reset().fadeIn(dc ? 0.1 : 0.15).play()
          current.current?.fadeOut(dc ? 0.1 : 0.2)
        }
        current.current = next
      }
      if (next && dc && want === dc.clip) {
        next.setLoop(dc.clip === 'dance' ? LoopRepeat : LoopOnce, dc.clip === 'dance' ? Infinity : 1)
        next.clampWhenFinished = true
        next.timeScale = 0
        next.time = dc.time
        mixer.update(0)
      } else if (next && next === actions.run) next.timeScale = Math.max(0.6, pose.speed / CLIP_RUN_SPEED)
      else if (next && next === actions.walk) next.timeScale = Math.max(0.6, pose.speed / CLIP_WALK_SPEED)
      // The arm follows the animation (no aim): the flashlight sweeps with the dance.
      aimWeight.current = Math.max(0, aimWeight.current - delta / 0.25)
      if (arm.upper && arm.tip) aimArm(arm.upper, arm.tip, beam.yaw, beam.pitch, aimWeight.current)
      for (const m of meshes) m.visible = true
      return
    }
    endSerial.current = ending.serial
    // A new stab restarts the clip even if the previous one is still the current action.
    if (state.stabAt !== lastStab.current && actions.stab) {
      lastStab.current = state.stabAt
      if (state.stabAt > -Infinity) {
        actions.stab.reset().fadeIn(0.05).play()
        if (current.current !== actions.stab) current.current?.fadeOut(0.05)
        current.current = actions.stab
      }
    }
    const striking = stabbing(state.elapsed) && actions.stab
    const name = caught ? 'caught' : striking ? 'stab' : PACE_CLIP[guardNoise.pace]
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
    if (actions.sneak) actions.sneak.timeScale = Math.max(0.5, motion.speed / CLIP_SNEAK_SPEED)
    if (actions.walk) actions.walk.timeScale = Math.max(0.6, motion.speed / CLIP_WALK_SPEED)
    if (actions.run) actions.run.timeScale = Math.max(0.6, motion.speed / CLIP_RUN_SPEED)
    // Footsteps: one on each half cycle of the sneak, walk or run clip, so they follow the real cadence
    // (audio/cues.ts); how they sound comes from the pace.
    const gait = current.current
    if (gait && (gait === actions.sneak || gait === actions.walk || gait === actions.run) && motion.speed > 0) {
      const phase = clipPhase(gait.time, gait.getClip().duration)
      if (gait !== stepClip.current) {
        if (!stepClip.current) guardStep() // the first step when setting off
        stepClip.current = gait
      } else if (crossedHalf(stepPhase.current, phase)) guardStep()
      stepPhase.current = phase
    } else stepClip.current = null

    // Flashlight aim: the camera's view, held within reach of the arm, eased so the beam never trembles.
    const rel = Math.max(-BEAM_YAW_LIMIT, Math.min(BEAM_YAW_LIMIT, wrapAngle(beamGoalYaw() - motion.facing)))
    const goalYaw = motion.facing + rel
    const goalPitch = beamGoalPitch()
    if (aimSnap.current) {
      beam.yaw = goalYaw
      beam.pitch = goalPitch
      aimSnap.current = false
    } else {
      const k = 1 - Math.exp(-BEAM_SMOOTH * delta)
      beam.yaw += wrapAngle(goalYaw - beam.yaw) * k
      beam.pitch += (goalPitch - beam.pitch) * k
    }
    beam.rel = wrapAngle(beam.yaw - motion.facing)
    beam.atLimit = Math.abs(wrapAngle(beamGoalYaw() - motion.facing)) > BEAM_YAW_LIMIT
    // Caught: let the clip's cowering arm take over.
    aimWeight.current = caught ? Math.max(0, aimWeight.current - delta / 0.25) : Math.min(1, aimWeight.current + delta / 0.25)
    if (arm.upper && arm.tip) aimArm(arm.upper, arm.tip, beam.yaw, beam.pitch, aimWeight.current)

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
