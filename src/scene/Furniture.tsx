import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { BufferGeometry, Euler, Group, Matrix4, Quaternion, Vector3, type Material, type Mesh, type Object3D } from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { HIDE_SPOTS, PLACED, type Placed } from '../game/level'
import { BASE_KITS, THEME_KITS, type Kit } from '../game/rooms'
import { useGame } from '../game/store'
import StaticScreen, { type Screen } from './StaticScreen'

// The rooms' furniture (game/rooms.ts), from Blender kits. Every prop of a kit shares one material, so each kit is
// merged into a single static mesh per material: a whole building of furniture in a handful of draw calls. Only the
// wardrobe doors stay separate, to swing open, and the old monitor's screen, to show static.
//
// Loading: the furniture kits are preloaded with the rest of the models. The three decoration kits (the rooms where an
// ally can appear) start loading only once the furniture is on screen and the browser is idle, each on its own: the
// game opens in the street, so they are in place long before the guard reaches those rooms.
const url = (kit: Kit) => `/models/${kit}.glb`
const DOOR_NAMES = ['armario_puerta_L', 'armario_puerta_R'] as const
const SCREEN_NAME = 'monitor_pantalla'
const DOOR_OPEN = 1.75 // rad when the guard is pulled out
const DOOR_PEEK = 1.1 // rad while the guard gets in or out
const DOOR_PEEK_TIME = 0.55 // s

function placementMatrix(p: Placed) {
  const tip = p.tip ? -Math.PI / 2 : 0
  return new Matrix4().compose(
    new Vector3(p.x, p.tip ? p.def.d / 2 : (p.y ?? 0), p.z),
    new Quaternion().setFromEuler(new Euler(tip, p.rotY, 0, 'YXZ')),
    new Vector3(1, 1, 1),
  )
}

const isDoor = (o: Object3D | null): boolean => !!o && (DOOR_NAMES.some((n) => o.name.startsWith(n)) || isDoor(o.parent))
const isScreen = (o: Object3D | null): boolean => !!o && (o.name.startsWith(SCREEN_NAME) || isScreen(o.parent))

type Door = { matrix: Matrix4; node: Object3D; side: 1 | -1; spot: number }

function buildKit(scene: Object3D, kit: Kit) {
  scene.updateMatrixWorld(true)
  const byMaterial = new Map<Material, BufferGeometry[]>()
  const doors: Door[] = []
  const screens: Screen[] = []
  for (const p of PLACED) {
    if (p.def.kit !== kit) continue
    const node = scene.getObjectByName(p.n)
    if (!node) {
      console.warn(`[furniture] ${kit} has no node "${p.n}"`)
      continue
    }
    const toWorld = placementMatrix(p).multiply(node.matrixWorld.clone().invert())
    node.traverse((o) => {
      const mesh = o as Mesh
      if (!mesh.isMesh || isDoor(mesh)) return
      if (isScreen(mesh)) {
        screens.push({ geometry: mesh.geometry, matrix: new Matrix4().multiplyMatrices(toWorld, mesh.matrixWorld) })
        return
      }
      const geometry = mesh.geometry.clone().applyMatrix4(new Matrix4().multiplyMatrices(toWorld, mesh.matrixWorld))
      const material = mesh.material as Material
      if (!byMaterial.has(material)) byMaterial.set(material, [])
      byMaterial.get(material)!.push(geometry)
    })
    const spot = HIDE_SPOTS.findIndex((s) => s.prop === p)
    for (const name of DOOR_NAMES) {
      const door = node.getObjectByName(name)
      if (!door) continue
      const clone = door.clone()
      clone.position.set(0, 0, 0)
      clone.quaternion.identity()
      clone.scale.set(1, 1, 1)
      doors.push({ matrix: toWorld.clone().multiply(door.matrixWorld), node: clone, side: name.endsWith('L') ? -1 : 1, spot })
    }
  }
  const merged: { geometry: BufferGeometry; material: Material }[] = []
  for (const [material, list] of byMaterial) {
    // Merging needs the same attributes everywhere: keep the common ones, and index all or none.
    const names = Object.keys(list[0].attributes).filter((a) => list.every((g) => g.attributes[a]))
    const indexed = list.every((g) => g.index)
    const parts = list.map((g) => {
      const part = indexed ? g : g.index ? g.toNonIndexed() : g
      for (const a of Object.keys(part.attributes)) if (!names.includes(a)) part.deleteAttribute(a)
      return part
    })
    const geometry = mergeGeometries(parts)
    if (geometry) merged.push({ geometry, material })
    else parts.forEach((g) => merged.push({ geometry: g, material }))
  }
  return { merged, doors, screens }
}

function WardrobeDoor({ door }: { door: Door }) {
  const hinge = useRef<Group>(null)
  const last = useRef<{ hidden: number | null; at: number }>({ hidden: null, at: -10 })

  useFrame(({ clock }, delta) => {
    if (!hinge.current) return
    const s = useGame.getState()
    const t = clock.elapsedTime
    if (s.hiddenIn !== last.current.hidden) {
      if (s.hiddenIn === door.spot || last.current.hidden === door.spot) last.current.at = t
      last.current.hidden = s.hiddenIn
    }
    const pulled = s.outcome === 'caught' && s.revealedSpot === door.spot
    const angle = pulled ? DOOR_OPEN : t - last.current.at < DOOR_PEEK_TIME ? DOOR_PEEK : 0
    // Doors open outwards: the left one turns clockwise seen from above, the right one anticlockwise.
    const goal = door.side * angle
    hinge.current.rotation.y += (goal - hinge.current.rotation.y) * Math.min(1, delta * 10)
  })

  return (
    <group matrix={door.matrix} matrixAutoUpdate={false}>
      <group ref={hinge}>
        <primitive object={door.node} />
      </group>
    </group>
  )
}

function KitFurniture({ kit }: { kit: Kit }) {
  const { scene } = useGLTF(url(kit))
  const { merged, doors, screens } = useMemo(() => buildKit(scene, kit), [scene, kit])
  return (
    <>
      {merged.map((m, i) => (
        <mesh key={i} geometry={m.geometry} material={m.material} />
      ))}
      {doors.map((d, i) => (
        <WardrobeDoor key={i} door={d} />
      ))}
      {screens.length > 0 && <StaticScreen screens={screens} />}
    </>
  )
}

/** Mounted once everything in its Suspense boundary has loaded. */
function Loaded({ onLoad }: { onLoad: () => void }) {
  useEffect(onLoad, [onLoad])
  return null
}

export default function Furniture() {
  const [themes, setThemes] = useState(false)
  const baseLoaded = useMemo(
    () => () => {
      // Wait for an idle moment after the furniture's first frames (the merge above takes a few ms).
      const go = () => setThemes(true)
      if ('requestIdleCallback' in window) window.requestIdleCallback(go, { timeout: 1500 })
      else setTimeout(go, 300)
    },
    [],
  )
  return (
    <>
      <Suspense fallback={null}>
        {BASE_KITS.map((k) => (
          <KitFurniture key={k} kit={k} />
        ))}
        <Loaded onLoad={baseLoaded} />
      </Suspense>
      {themes &&
        THEME_KITS.map((k) => (
          <Suspense key={k} fallback={null}>
            <KitFurniture kit={k} />
          </Suspense>
        ))}
    </>
  )
}

for (const k of BASE_KITS) useGLTF.preload(url(k))
