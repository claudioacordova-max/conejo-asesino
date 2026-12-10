import { useLayoutEffect, useMemo, useRef } from 'react'
import { Color, InstancedMesh, Object3D } from 'three'

// Night forest: ground, scattered trees, moonlight and fog. Trees are instanced (two draw calls for all of them).
export const WORLD_RADIUS = 45 // the player cannot walk past this distance from the center
const TREE_COUNT = 260
const CLEARING_RADIUS = 6 // empty space around the spawn point

export type Tree = { x: number; z: number; r: number; h: number }

// Deterministic pseudo-random so the forest is the same in every run.
function mulberry32(seed: number) {
  return () => {
    seed |= 0
    seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export const trees: Tree[] = (() => {
  const rand = mulberry32(1337)
  const list: Tree[] = []
  while (list.length < TREE_COUNT) {
    const angle = rand() * Math.PI * 2
    const dist = CLEARING_RADIUS + Math.sqrt(rand()) * (WORLD_RADIUS + 10 - CLEARING_RADIUS)
    const x = Math.cos(angle) * dist
    const z = Math.sin(angle) * dist
    if (list.some((t) => (t.x - x) ** 2 + (t.z - z) ** 2 < 2.2 ** 2)) continue
    list.push({ x, z, r: 0.22 + rand() * 0.18, h: 5 + rand() * 5 })
  }
  return list
})()

function Trees() {
  const trunks = useRef<InstancedMesh>(null)
  const crowns = useRef<InstancedMesh>(null)
  const tints = useMemo(() => {
    const rand = mulberry32(7)
    return trees.map(() => new Color('#1b2a22').multiplyScalar(0.7 + rand() * 0.6))
  }, [])

  useLayoutEffect(() => {
    const o = new Object3D()
    trees.forEach((t, i) => {
      o.position.set(t.x, t.h / 2, t.z)
      o.scale.set(t.r, t.h, t.r)
      o.rotation.set(0, 0, 0)
      o.updateMatrix()
      trunks.current!.setMatrixAt(i, o.matrix)

      o.position.set(t.x, t.h * 0.78, t.z)
      o.scale.set(t.r * 7, t.h * 0.7, t.r * 7)
      o.updateMatrix()
      crowns.current!.setMatrixAt(i, o.matrix)
      crowns.current!.setColorAt(i, tints[i])
    })
    trunks.current!.instanceMatrix.needsUpdate = true
    crowns.current!.instanceMatrix.needsUpdate = true
    if (crowns.current!.instanceColor) crowns.current!.instanceColor.needsUpdate = true
  }, [tints])

  return (
    <>
      <instancedMesh ref={trunks} args={[undefined, undefined, trees.length]}>
        <cylinderGeometry args={[0.7, 1, 1, 6]} />
        <meshStandardMaterial color="#2a211c" roughness={1} />
      </instancedMesh>
      <instancedMesh ref={crowns} args={[undefined, undefined, trees.length]}>
        <coneGeometry args={[1, 1, 7]} />
        <meshStandardMaterial roughness={1} />
      </instancedMesh>
    </>
  )
}

export default function World() {
  return (
    <>
      <color attach="background" args={['#0c111a']} />
      <fog attach="fog" args={['#0c111a', 8, 36]} />
      <hemisphereLight args={['#4a5c85', '#0d100b', 0.9]} />
      <directionalLight position={[-20, 30, -10]} intensity={0.9} color="#9fb4ff" />

      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[WORLD_RADIUS + 20, 48]} />
        <meshStandardMaterial color="#141a12" roughness={1} />
      </mesh>

      <Trees />
    </>
  )
}
