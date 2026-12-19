import { useAnimations, useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending,
  CanvasTexture,
  CylinderGeometry,
  DoubleSide,
  Group,
  LoopOnce,
  LoopRepeat,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  PlaneGeometry,
  SRGBColorSpace,
  type AnimationAction,
} from 'three'
import { ALLY, ally, allyTick, faceSpot, gift, type AllyEnemy } from '../game/ally'
import { VICTORY, WINDOW, beatAt, ending } from '../game/ending'
import { allyKnockDown, isStunned } from '../game/combat'
import { HIDE_SPOTS, mulberry32 } from '../game/level'
import type { AllyKind } from '../game/items'
import { brains, type CreatureName } from '../game/perception'
import { creatures, playerPosition } from '../game/senses'
import { isLive, useGame } from '../game/store'
import { zoneAt } from '../game/zones'
import { allyHelped } from './Ending'
import { addGlowingEyes, type Eye } from './eyes'
import { glowTexture } from './textures'

// The run's ally (GAME.md, «Aliados»): the fox or the dog, only the one drawn (its GLB is loaded only then). Its
// behaviour is game/ally.ts; this draws it, plays its clips and hangs its drawn face beside the room's busiest door.
//   idle at its post, run toward an enemy, attack once per blow, walk back, stun (its exhausted pose) while resting.
const NAMES: CreatureName[] = ['conejo', 'gato', 'oso']
const CLIP_WALK_SPEED = 1.4 // m/s the walk clip was authored at (same rig as the creatures)
const CLIP_RUN_SPEED = 5

// Warm amber eyes, unlike the enemies' ember red. Measured on the current GLBs (front surface + 1 cm, model space):
//   zorro: the vertical iris of the almond eye, centre (±0.151, 1.763), face at z 0.137 (art-source/zorro/build_zorro.py)
//   perro: the round pupils, (-0.128, 1.975) and (0.131, 1.974), face at z 0.150 (art-source/perro/build_perro.py)
// If the models are rebuilt, measure again and adjust here.
export const ALLY_EYES: Record<AllyKind, Eye[]> = {
  zorro: [-1, 1].map((s) => ({ x: s * 0.151, y: 1.763, z: 0.147, w: 0.034, h: 0.058, round: true })),
  perro: [
    { x: -0.128, y: 1.975, z: 0.16, w: 0.06, h: 0.057, round: true },
    { x: 0.131, y: 1.974, z: 0.16, w: 0.06, h: 0.057, round: true },
  ],
}
const ALLY_EYE_LOOK = { color: '#ffb547', opacity: 0.7, halo: 0.15 }

const url = (kind: AllyKind) => `/models/${kind}.glb`

function AllyBody({ kind }: { kind: AllyKind }) {
  const root = useRef<Group>(null)
  const { scene, animations } = useGLTF(url(kind))
  const { actions } = useAnimations(animations, root)
  const current = useRef<AnimationAction | null>(null)
  const lastStrike = useRef(-Infinity)
  const run = useGame((s) => s.run)

  useMemo(() => {
    scene.traverse((o) => {
      if ((o as Mesh).isMesh) o.frustumCulled = false // skinned bounds are computed at rest
    })
    addGlowingEyes(scene, ALLY_EYES[kind], ALLY_EYE_LOOK)
  }, [scene, kind])

  useEffect(() => {
    const attack = actions.attack
    if (attack) {
      attack.setLoop(LoopOnce, 1)
      attack.clampWhenFinished = true
    }
    actions.stun?.setLoop(LoopRepeat, Infinity)
  }, [actions])

  useLayoutEffect(() => {
    if (root.current) root.current.rotation.order = 'YXZ' // the gesture nods about its own x axis
    root.current?.position.set(ally.x, 0, ally.z)
    root.current?.rotation.set(0, ally.facing, 0)
    lastStrike.current = -Infinity
    current.current = null
  }, [run])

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
    // Paused, on the street or after the run: frozen in place (its clock is the game's elapsed time).
    if (isLive(state) && state.phase === 'inside') {
      const now = state.elapsed
      const enemies: AllyEnemy[] = NAMES.flatMap((n) => {
        const c = creatures[n]
        const b = brains[n]
        if (!c || !b) return []
        return [{ name: n, x: c.x, z: c.z, standing: c.awake && b.mode !== 'sleep' && b.mode !== 'stun' && !isStunned(n, now) }]
      })
      const spot = state.hiddenIn === null ? null : HIDE_SPOTS[state.hiddenIn]
      allyTick({
        now,
        dt: delta,
        guardZone: zoneAt(spot ? spot.entry : playerPosition)?.id ?? null,
        guard: playerPosition,
        enemies,
        knockDown: allyKnockDown,
        guardHidden: spot !== null,
        giveCell: () => useGame.getState().giftCell(),
      })
    }
    // Victory: if it helped, it says goodbye from a facade window, moving to the beat (game/ending.ts WINDOW).
    if (ending.kind === 'victoria' && ending.t >= VICTORY.building && allyHelped()) {
      const b = beatAt(ending.t)
      const bob = ending.reduced ? 0 : 0.05 * b.pulse
      g.position.set(WINDOW.x, WINDOW.sill - 0.85 * WINDOW.scale + bob, WINDOW.z)
      g.rotation.set(0, b.beat < 0 || ending.reduced ? 0 : 0.18 * Math.sin(((b.beat % 2) + b.phase) * Math.PI), 0)
      g.scale.setScalar(WINDOW.scale)
      play('idle')
      return
    }
    g.scale.setScalar(1)
    g.position.set(ally.x, 0, ally.z)
    g.rotation.set(ally.state === 'dando' ? giftNod(state.elapsed) : 0, ally.facing, 0)
    if (state.screen === 'paused') return

    if (ally.state === 'golpeando') {
      if (ally.strikeAt !== lastStrike.current && actions.attack) {
        lastStrike.current = ally.strikeAt
        const a = actions.attack
        a.timeScale = 0.8 / Math.max(0.1, ALLY.attackTime) // the clip's hit frame stays on ALLY.hitTime's beat
        a.reset().fadeIn(0.08).play()
        if (current.current !== a) current.current?.fadeOut(0.08)
        current.current = a
      }
    } else if (ally.state === 'dando') play('idle')
    else if (ally.state === 'descansando') play(actions.stun ? 'stun' : 'idle', actions.stun ? 1 : 0.3)
    else if (ally.moving > 0.05) {
      if (ally.state === 'acercandose') play('run', Math.max(0.5, ally.moving / CLIP_RUN_SPEED))
      else play('walk', Math.max(0.5, ally.moving / CLIP_WALK_SPEED))
    } else play('idle')
  })

  return (
    <group ref={root}>
      <primitive object={scene} />
    </group>
  )
}

/** The gesture while giving the battery: a short nod and lean toward the guard (rad about x). */
function giftNod(now: number): number {
  const t = now - (gift.startAt ?? now)
  const u = Math.min(1, Math.max(0, t / ALLY.giftGesture))
  return 0.22 * Math.sin(Math.PI * u) * (t < ALLY.giftThrow ? 1 : 0.7)
}

// ---- The battery in the air (stage 19) ----------------------------------------------------------------------------
// From the ally's hand to the guard in an arc, glowing a little; the store adds it when it lands (game/ally.ts).
const cellGeo = new CylinderGeometry(0.035, 0.035, 0.12, 10)
const glowGeo = new PlaneGeometry(0.5, 0.5)
function FlyingCell() {
  const group = useRef<Group>(null)
  const glow = useRef<Mesh>(null)
  const cell = useRef<Mesh>(null)
  const mats = useMemo(
    () => ({
      body: new MeshStandardMaterial({ color: '#1b1b1d', roughness: 0.5, metalness: 0.3, emissive: '#b8642a', emissiveIntensity: 0.25 }),
      glow: new MeshBasicMaterial({ map: glowTexture(), color: '#ffc46b', transparent: true, opacity: 0.55, blending: AdditiveBlending, depthWrite: false }),
    }),
    [],
  )
  useFrame(({ camera }) => {
    const g = group.current
    if (!g) return
    const now = useGame.getState().elapsed
    const flying = gift.flyAt !== null && ending.kind === null
    g.visible = flying
    if (!flying) return
    const u = Math.min(1, Math.max(0, (now - gift.flyAt!) / ALLY.giftFlight))
    const to = playerPosition
    g.position.set(gift.from.x + (to.x - gift.from.x) * u, 1.15 + Math.sin(Math.PI * u) * 0.7, gift.from.z + (to.z - gift.from.z) * u)
    cell.current?.rotation.set(u * 9, u * 4, 0) // tumbles in the air
    glow.current?.quaternion.copy(camera.quaternion)
  })
  return (
    <group ref={group} visible={false}>
      <mesh ref={cell} geometry={cellGeo} material={mats.body} />
      <mesh ref={glow} geometry={glowGeo} material={mats.glow} />
    </group>
  )
}

// ---- The drawn face ---------------------------------------------------------------------------------------------------
// GAME.md: beside the door of the ally's room, its face drawn on the wall, with no on-screen hint. Dark charcoal strokes
// on a canvas texture (fox and dog differ), on the corridor side of the busiest doorway, lit by the scene's own lights.

const FACE_SIZE = 0.78 // m
const FACE_Y = 1.55 // m, centre height
const FACE_OUT = 0.012 // m off the wall face; with polygon offset it never fights the wall

type Stroke = [number, number][]

/** A charcoal line: several thin, jittered passes with grainy dabs, never a clean vector line. */
function charcoal(g: CanvasRenderingContext2D, pts: Stroke, width: number, rand: () => number, s: number) {
  for (let pass = 0; pass < 4; pass++) {
    g.beginPath()
    g.lineWidth = width * (0.45 + rand() * 0.5)
    g.strokeStyle = `rgba(18,15,12,${0.28 + rand() * 0.3})`
    const j = () => (rand() - 0.5) * width * 0.9
    pts.forEach(([x, y], i) => (i ? g.lineTo(x * s + j(), y * s + j()) : g.moveTo(x * s + j(), y * s + j())))
    g.stroke()
  }
  // Grain: dabs along the line, so the stroke breaks up like charcoal on a rough wall.
  for (let i = 1; i < pts.length; i++) {
    const [ax, ay] = pts[i - 1]
    const [bx, by] = pts[i]
    const n = Math.ceil((Math.hypot(bx - ax, by - ay) * s) / 2)
    for (let k = 0; k < n; k++) {
      const t = k / n
      g.fillStyle = `rgba(14,12,10,${0.15 + rand() * 0.35})`
      g.fillRect((ax + (bx - ax) * t) * s + (rand() - 0.5) * width * 1.6, (ay + (by - ay) * t) * s + (rand() - 0.5) * width * 1.6, 1 + rand() * 2, 1 + rand() * 2)
    }
  }
}

const arc = (cx: number, cy: number, rx: number, ry: number, a0: number, a1: number, n = 14): Stroke =>
  Array.from({ length: n + 1 }, (_, i) => {
    const a = a0 + ((a1 - a0) * i) / n
    return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]
  })

// Unit square (0..1, y down). The fox: a pointed head with tall ears, almond eyes and a narrow snout. The dog: a box
// head with folded ears, round eyes, a big nose and a smile.
const FACES: Record<AllyKind, { strokes: [Stroke, number][]; fills: Stroke[] }> = {
  zorro: {
    strokes: [
      [[[0.18, 0.12], [0.27, 0.45], [0.2, 0.55], [0.5, 0.92], [0.8, 0.55], [0.73, 0.45], [0.82, 0.12], [0.6, 0.36], [0.4, 0.36], [0.18, 0.12]], 5],
      [[[0.24, 0.22], [0.3, 0.38]], 3],
      [[[0.76, 0.22], [0.7, 0.38]], 3],
      [[[0.31, 0.55], [0.38, 0.5], [0.45, 0.55], [0.38, 0.58], [0.31, 0.55]], 4],
      [[[0.69, 0.55], [0.62, 0.5], [0.55, 0.55], [0.62, 0.58], [0.69, 0.55]], 4],
      [[[0.5, 0.5], [0.5, 0.78]], 2.5],
      [[[0.42, 0.66], [0.5, 0.74], [0.58, 0.66]], 3],
      [[[0.43, 0.83], [0.5, 0.88], [0.57, 0.83]], 3],
    ],
    fills: [
      [[0.375, 0.5], [0.39, 0.5], [0.39, 0.58], [0.375, 0.58]],
      [[0.61, 0.5], [0.625, 0.5], [0.625, 0.58], [0.61, 0.58]],
      [[0.47, 0.84], [0.53, 0.84], [0.5, 0.89]],
    ],
  },
  perro: {
    strokes: [
      [[[0.24, 0.2], [0.76, 0.18], [0.8, 0.62], [0.72, 0.86], [0.28, 0.86], [0.2, 0.62], [0.24, 0.2]], 5],
      [[[0.25, 0.22], [0.08, 0.3], [0.12, 0.62], [0.22, 0.5]], 4],
      [[[0.75, 0.2], [0.92, 0.28], [0.88, 0.6], [0.78, 0.48]], 4],
      [arc(0.37, 0.44, 0.075, 0.075, 0, Math.PI * 2, 16), 3.5],
      [arc(0.63, 0.44, 0.075, 0.075, 0, Math.PI * 2, 16), 3.5],
      [[[0.29, 0.33], [0.37, 0.3], [0.44, 0.33]], 3],
      [[[0.56, 0.33], [0.63, 0.3], [0.71, 0.33]], 3],
      [arc(0.5, 0.63, 0.07, 0.045, 0, Math.PI * 2, 14), 3.5],
      [[[0.5, 0.68], [0.5, 0.74]], 3],
      [arc(0.5, 0.7, 0.13, 0.08, 0.25, Math.PI - 0.25), 3],
    ],
    fills: [arc(0.38, 0.45, 0.032, 0.035, 0, Math.PI * 2, 10), arc(0.62, 0.45, 0.032, 0.035, 0, Math.PI * 2, 10), arc(0.5, 0.63, 0.05, 0.03, 0, Math.PI * 2, 10)],
  },
}

const faceTextures: Partial<Record<AllyKind, CanvasTexture>> = {}
function faceTexture(kind: AllyKind) {
  const cached = faceTextures[kind]
  if (cached) return cached
  const S = 256
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = S
  const g = canvas.getContext('2d')!
  const rand = mulberry32(kind === 'zorro' ? 171 : 172)
  g.lineCap = 'round'
  g.lineJoin = 'round'
  // A faint smudge behind the drawing, where the charcoal was rubbed.
  const smudge = g.createRadialGradient(S / 2, S / 2, S * 0.1, S / 2, S / 2, S * 0.48)
  smudge.addColorStop(0, 'rgba(20,17,14,0.12)')
  smudge.addColorStop(1, 'rgba(20,17,14,0)')
  g.fillStyle = smudge
  g.fillRect(0, 0, S, S)
  const face = FACES[kind]
  for (const f of face.fills) {
    g.beginPath()
    f.forEach(([x, y], i) => (i ? g.lineTo(x * S, y * S) : g.moveTo(x * S, y * S)))
    g.closePath()
    g.fillStyle = 'rgba(16,13,11,0.8)'
    g.fill()
  }
  for (const [pts, w] of face.strokes) charcoal(g, pts, w, rand, S)
  // The rough wall shows through: knock grain out of the strokes.
  for (let i = 0; i < 2600; i++) {
    g.clearRect(rand() * S, rand() * S, 1 + rand() * 1.5, 1 + rand() * 1.5)
  }
  const tex = new CanvasTexture(canvas)
  tex.colorSpace = SRGBColorSpace
  tex.anisotropy = 4
  faceTextures[kind] = tex
  return tex
}

const faceGeo = new PlaneGeometry(FACE_SIZE, FACE_SIZE)

function DrawnFace({ kind, room }: { kind: AllyKind; room: string }) {
  const spot = useMemo(() => faceSpot(room), [room])
  const material = useMemo(
    () =>
      new MeshStandardMaterial({
        map: faceTexture(kind),
        transparent: true,
        depthWrite: false,
        roughness: 1,
        metalness: 0,
        side: DoubleSide,
        polygonOffset: true,
        polygonOffsetFactor: -2,
        polygonOffsetUnits: -2,
      }),
    [kind],
  )
  useEffect(() => () => material.dispose(), [material])
  // A slight tilt and a hand-drawn offset, the same every run for a room.
  const tilt = ((room.charCodeAt(0) + room.length) % 5) * 0.03 - 0.06
  return (
    <mesh
      geometry={faceGeo}
      material={material}
      position={[spot.x + spot.nx * FACE_OUT, FACE_Y, spot.z + spot.nz * FACE_OUT]}
      rotation={[0, Math.atan2(spot.nx, spot.nz), tilt]}
      renderOrder={1}
    />
  )
}

export default function Ally() {
  const kind = useGame((s) => s.allyKind)
  const room = useGame((s) => s.allyRoom)
  const run = useGame((s) => s.run)
  if (run === 0) return null // nothing drawn before the first run
  return (
    <>
      <DrawnFace kind={kind} room={room} />
      <AllyBody key={kind} kind={kind} />
      <FlyingCell />
    </>
  )
}
