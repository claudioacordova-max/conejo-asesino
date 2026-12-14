import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import {
  AdditiveBlending,
  CylinderGeometry,
  Group,
  MeshStandardMaterial,
  SpriteMaterial,
} from 'three'
import { ITEM_SPOTS } from '../game/level'
import { useGame } from '../game/store'
import { glowTexture } from './textures'

// The batteries for the flashlight (GAME.md, rule «Pilas»): 2 or 3 per run on places drawn at the start (game/items.ts),
// never where the key or the knife lie. Made in code: a short D cell (black body, copper top band, the + terminal),
// standing upright, turning slowly and bobbing like the key, with a faint warm emission and a glow sprite so it is
// found in the dark. No lights: emissive materials and one additive sprite each.
const SCALE = 2 // larger than a real D cell (34 x 61 mm), so it reads from the camera
const R = 0.017 * SCALE
const BODY_H = 0.04 * SCALE
const BAND_H = 0.021 * SCALE

const geo = {
  body: new CylinderGeometry(R, R, BODY_H, 16),
  band: new CylinderGeometry(R * 1.005, R * 1.005, BAND_H, 16),
  nub: new CylinderGeometry(R * 0.32, R * 0.36, 0.006 * SCALE, 10),
}
let mats: { body: MeshStandardMaterial; band: MeshStandardMaterial; nub: MeshStandardMaterial; glow: SpriteMaterial } | null = null
const materials = () =>
  (mats ??= {
    body: new MeshStandardMaterial({ color: '#1c1c1e', roughness: 0.45, metalness: 0.2, emissive: '#2a2622', emissiveIntensity: 0.6 }),
    band: new MeshStandardMaterial({ color: '#c8742c', roughness: 0.35, metalness: 0.55, emissive: '#7a3a0c', emissiveIntensity: 0.9 }),
    nub: new MeshStandardMaterial({ color: '#d8d8d8', roughness: 0.3, metalness: 0.6, emissive: '#5a5a5a', emissiveIntensity: 0.7 }),
    glow: new SpriteMaterial({
      map: glowTexture(),
      color: '#ffb066',
      transparent: true,
      opacity: 0.32,
      blending: AdditiveBlending,
      depthWrite: false,
    }),
  })

export default function CellPickups() {
  const spots = useGame((s) => s.cellSpots)
  return (
    <>
      {spots.map((i) => (
        <CellPickup key={i} spot={i} />
      ))}
    </>
  )
}

function CellPickup({ spot }: { spot: number }) {
  const holder = useRef<Group>(null)
  const at = ITEM_SPOTS[spot]
  const m = useMemo(materials, [])
  const phase = spot * 1.7

  useFrame(({ clock }) => {
    const g = holder.current
    if (!g) return
    const taken = useGame.getState().cellsTaken.includes(spot)
    const t = clock.elapsedTime
    g.visible = !taken
    if (taken) return
    g.rotation.y = t * 1.3 + phase
    g.position.y = at.y + 0.1 + Math.sin(t * 2.2 + phase) * 0.025
  })

  return (
    <group position={[at.x, 0, at.z]}>
      <group ref={holder}>
        <mesh geometry={geo.body} material={m.body} position={[0, BODY_H / 2, 0]} />
        <mesh geometry={geo.band} material={m.band} position={[0, BODY_H + BAND_H / 2, 0]} />
        <mesh geometry={geo.nub} material={m.nub} position={[0, BODY_H + BAND_H + 0.003 * SCALE, 0]} />
        <sprite material={m.glow} position={[0, (BODY_H + BAND_H) / 2, 0]} scale={[0.42, 0.42, 1]} />
      </group>
    </group>
  )
}
