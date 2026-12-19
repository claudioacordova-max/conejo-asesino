import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  BoxGeometry,
  BufferGeometry,
  Color,
  DoubleSide,
  Float32BufferAttribute,
  Group,
  InstancedMesh,
  MeshStandardMaterial,
  Object3D,
  PlaneGeometry,
} from 'three'
import {
  BOXES,
  CELL,
  COLS,
  DESK,
  ENTRANCE,
  ENTRANCE_TOP,
  FACADE_H,
  LEVEL_MAP,
  LINTEL_Y,
  PAPERS,
  ROWS,
  WALL_H,
  cellAt,
  cellMin,
  isInteriorChar,
  isSolidChar,
  isStreetChar,
  mulberry32,
} from '../game/level'
import { doorAngle, ending, endingFx } from '../game/ending'
import { entranceClosed, useGame } from '../game/store'
import {
  asphaltTexture,
  cardboardTexture,
  ceilingTexture,
  doorTexture,
  facadeTextures,
  floorTextures,
  paperTexture,
  sidewalkTexture,
  signTexture,
  wallTexture,
} from './textures'

// The static building and street, built once from LEVEL_MAP into a single merged mesh (one draw call per material),
// plus instanced props (boxes, papers), the reception desk and the main entrance door.

const enum M {
  wall,
  facade,
  otherBuildings,
  floor,
  ceiling,
  sidewalk,
  asphalt,
  door,
  paint,
}

type V3 = [number, number, number]

class QuadBuilder {
  private groups: { pos: number[]; nor: number[]; uv: number[] }[] = []

  quad(group: number, p: V3[], n: V3, uv: [number, number][]) {
    const g = (this.groups[group] ??= { pos: [], nor: [], uv: [] })
    // Two triangles (0,1,2) (0,2,3); expanded so groups stay contiguous without an index buffer.
    for (const i of [0, 1, 2, 0, 2, 3]) {
      g.pos.push(...p[i])
      g.nor.push(...n)
      g.uv.push(...uv[i])
    }
  }

  /** Vertical quad on a wall edge: centre (cx, cz), facing n, width w, from y0 to y1. UVs in world units / scale. */
  wall(group: number, cx: number, cz: number, n: V3, w: number, y0: number, y1: number, us: number, vs: number, inset = 0) {
    const rx = n[2]
    const rz = -n[0] // right vector when looking at the face
    const x = cx + n[0] * inset
    const z = cz + n[2] * inset
    const h = w / 2
    const p: V3[] = [
      [x - rx * h, y0, z - rz * h],
      [x + rx * h, y0, z + rz * h],
      [x + rx * h, y1, z + rz * h],
      [x - rx * h, y1, z - rz * h],
    ]
    const along = (q: V3) => (q[0] * rx + q[2] * rz) / us
    const uv: [number, number][] =
      us > 0
        ? p.map((q) => [along(q), q[1] / vs] as [number, number])
        : [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 1],
          ]
    this.quad(group, p, n, uv)
  }

  /** Horizontal cell-sized quad at height y, facing up or down. UVs in world units / scale. */
  flat(group: number, x0: number, z0: number, x1: number, z1: number, y: number, up: boolean, scale: number) {
    const p: V3[] = up
      ? [
          [x0, y, z1],
          [x1, y, z1],
          [x1, y, z0],
          [x0, y, z0],
        ]
      : [
          [x0, y, z0],
          [x1, y, z0],
          [x1, y, z1],
          [x0, y, z1],
        ]
    this.quad(group, p, [0, up ? 1 : -1, 0], p.map((q) => [q[0] / scale, -q[2] / scale] as [number, number]))
  }

  build() {
    const geo = new BufferGeometry()
    const pos: number[] = []
    const nor: number[] = []
    const uv: number[] = []
    this.groups.forEach((g, i) => {
      if (!g) return
      geo.addGroup(pos.length / 3, g.pos.length / 3, i)
      pos.push(...g.pos)
      nor.push(...g.nor)
      uv.push(...g.uv)
    })
    geo.setAttribute('position', new Float32BufferAttribute(pos, 3))
    geo.setAttribute('normal', new Float32BufferAttribute(nor, 3))
    geo.setAttribute('uv', new Float32BufferAttribute(uv, 2))
    geo.computeBoundingSphere()
    return geo
  }
}

const DIRS: { dc: number; dr: number; n: V3 }[] = [
  { dc: 1, dr: 0, n: [1, 0, 0] },
  { dc: -1, dr: 0, n: [-1, 0, 0] },
  { dc: 0, dr: 1, n: [0, 0, 1] },
  { dc: 0, dr: -1, n: [0, 0, -1] },
]

const WALL_U = 6 // m per wall texture repeat
const FACADE_U = 16 // m per facade texture repeat (4 × 4 windows)

function buildLevelGeometry() {
  const b = new QuadBuilder()
  for (let row = 0; row < ROWS; row++) {
    for (let col = 0; col < COLS; col++) {
      const ch = LEVEL_MAP[row][col]
      const m = cellMin(col, row)
      const x0 = m.x
      const z0 = m.z
      const x1 = x0 + CELL
      const z1 = z0 + CELL
      const cx = x0 + CELL / 2
      const cz = z0 + CELL / 2

      if (isSolidChar(ch)) {
        for (const d of DIRS) {
          const nb = cellAt(col + d.dc, row + d.dr)
          if (isSolidChar(nb) || row + d.dr >= ROWS || row + d.dr < 0 || col + d.dc < 0 || col + d.dc >= COLS) continue
          const ex = cx + (d.n[0] * CELL) / 2
          const ez = cz + (d.n[2] * CELL) / 2
          if (isStreetChar(nb)) {
            const group = ch === 'X' ? M.otherBuildings : M.facade
            b.wall(group, ex, ez, d.n, CELL, 0, FACADE_H, FACADE_U, FACADE_U)
          } else {
            b.wall(M.wall, ex, ez, d.n, CELL, 0, WALL_H, WALL_U, WALL_H)
            if (ch === 'd') b.wall(M.door, ex, ez, d.n, 1.1, 0, 2.2, 0, 0, 0.03)
          }
        }
        continue
      }

      if (isInteriorChar(ch)) {
        b.flat(M.floor, x0, z0, x1, z1, 0, true, 4)
        b.flat(M.ceiling, x0, z0, x1, z1, WALL_H, false, 4)
        if (ch === 'D') {
          // Lintel over the doorway: underside plus the faces toward the two spaces it joins.
          b.flat(M.wall, x0, z0, x1, z1, LINTEL_Y, false, 4)
          for (const d of DIRS) {
            if (isSolidChar(cellAt(col + d.dc, row + d.dr))) continue
            b.wall(M.wall, cx + (d.n[0] * CELL) / 2, cz + (d.n[2] * CELL) / 2, d.n, CELL, LINTEL_Y, WALL_H, WALL_U, WALL_H)
          }
        }
        if (ch === 'E') {
          b.flat(M.wall, x0, z0, x1, z1, ENTRANCE_TOP, false, 4)
          b.wall(M.facade, cx, z1, [0, 0, 1], CELL, ENTRANCE_TOP, FACADE_H, FACADE_U, FACADE_U)
          b.wall(M.wall, cx, z0, [0, 0, -1], CELL, ENTRANCE_TOP, WALL_H, WALL_U, WALL_H)
        }
        continue
      }

      if (ch === '=') b.flat(M.asphalt, x0, z0, x1, z1, 0, true, 4)
      else if (isStreetChar(ch)) b.flat(M.sidewalk, x0, z0, x1, z1, 0, true, 4)
    }
  }

  // Dashed centre line along the road.
  const roadRows = LEVEL_MAP.map((l, r) => (l.includes('=') ? r : -1)).filter((r) => r >= 0)
  const zMid = (cellMin(0, roadRows[0]).z + cellMin(0, roadRows[roadRows.length - 1]).z + CELL) / 2
  const xMin = cellMin(1, 0).x
  const xMax = cellMin(COLS - 1, 0).x
  for (let x = xMin + 1; x + 2 <= xMax; x += 4) b.flat(M.paint, x, zMid - 0.08, x + 2, zMid + 0.08, 0.004, true, 4)
  return b.build()
}

function useLevelMaterials() {
  return useMemo(() => {
    const floor = floorTextures()
    const facade = facadeTextures()
    const mats: MeshStandardMaterial[] = []
    mats[M.wall] = new MeshStandardMaterial({ map: wallTexture(), roughness: 0.92 })
    mats[M.facade] = new MeshStandardMaterial({ map: facade.map, color: '#d8d2c8', roughness: 0.95 })
    mats[M.otherBuildings] = new MeshStandardMaterial({
      map: facade.map,
      color: '#8a857e',
      roughness: 0.95,
      emissive: '#ffffff',
      emissiveMap: facade.emissive,
      emissiveIntensity: 0.9,
    })
    mats[M.floor] = new MeshStandardMaterial({ map: floor.map, roughnessMap: floor.roughness, roughness: 1, metalness: 0.05 })
    mats[M.ceiling] = new MeshStandardMaterial({ map: ceilingTexture(), roughness: 1 })
    mats[M.sidewalk] = new MeshStandardMaterial({ map: sidewalkTexture(), roughness: 0.85 })
    mats[M.asphalt] = new MeshStandardMaterial({ map: asphaltTexture(), roughness: 0.55 })
    mats[M.door] = new MeshStandardMaterial({ map: doorTexture(), roughness: 0.8 })
    mats[M.paint] = new MeshStandardMaterial({ color: '#8f8668', roughness: 0.8 })
    return mats
  }, [])
}

function Boxes() {
  const ref = useRef<InstancedMesh>(null)
  const mat = useMemo(() => new MeshStandardMaterial({ map: cardboardTexture(), roughness: 0.95 }), [])
  useLayoutEffect(() => {
    const o = new Object3D()
    const rand = mulberry32(5)
    const c = new Color()
    BOXES.forEach((box, i) => {
      o.position.set(box.x, box.y + box.h / 2, box.z)
      o.rotation.set(0, box.rot, 0)
      o.scale.set(box.w, box.h, box.d)
      o.updateMatrix()
      ref.current!.setMatrixAt(i, o.matrix)
      ref.current!.setColorAt(i, c.setScalar(0.7 + rand() * 0.35))
    })
    ref.current!.instanceMatrix.needsUpdate = true
    if (ref.current!.instanceColor) ref.current!.instanceColor.needsUpdate = true
  }, [])
  return (
    <instancedMesh ref={ref} args={[undefined, mat, BOXES.length]}>
      <boxGeometry />
    </instancedMesh>
  )
}

function Papers() {
  const ref = useRef<InstancedMesh>(null)
  const geo = useMemo(() => new PlaneGeometry(0.22, 0.3).rotateX(-Math.PI / 2), [])
  const mat = useMemo(() => new MeshStandardMaterial({ map: paperTexture(), roughness: 0.9, color: '#bdb6a6' }), [])
  useLayoutEffect(() => {
    const o = new Object3D()
    PAPERS.forEach((p, i) => {
      o.position.set(p.x, 0.008 + (i % 3) * 0.002, p.z)
      o.rotation.set(0, p.rot, 0)
      o.scale.setScalar(p.s)
      o.updateMatrix()
      ref.current!.setMatrixAt(i, o.matrix)
    })
    ref.current!.instanceMatrix.needsUpdate = true
  }, [])
  return <instancedMesh ref={ref} args={[geo, mat, PAPERS.length]} />
}

// Main entrance: two leaves hinged at the doorway sides, open inward at the start; they swing shut once inside.
const LEAF_W = (ENTRANCE.maxX - ENTRANCE.minX) / 2
const leafGeometry = new BoxGeometry(LEAF_W - 0.04, ENTRANCE_TOP - 0.02, 0.07)
// A dark glass pane in each leaf, on both faces: behind it the creatures' eyes glow after the victory's slam.
const PANE = { w: 0.92, h: 0.52, y: 1.9 }
const paneGeometry = new PlaneGeometry(PANE.w, PANE.h)
const paneMaterial = new MeshStandardMaterial({ color: '#0b0c0f', roughness: 0.15, metalness: 0.4 })

function EntranceDoor() {
  const left = useRef<Group>(null)
  const right = useRef<Group>(null)
  const angle = useRef(Math.PI / 2)
  const mat = useMemo(() => new MeshStandardMaterial({ map: doorTexture(), color: '#8a7a68', roughness: 0.7 }), [])
  const run = useGame((s) => s.run)

  useLayoutEffect(() => {
    angle.current = Math.PI / 2
  }, [run])

  useFrame((_, delta) => {
    const closed = entranceClosed(useGame.getState())
    const goal = closed ? 0 : Math.PI / 2
    // The victory slams it shut on the creatures (game/ending.ts).
    if (ending.kind === 'victoria') angle.current = doorAngle(ending.t)
    else angle.current += (goal - angle.current) * Math.min(1, delta * 5)
    if (left.current) left.current.rotation.y = angle.current
    if (right.current) right.current.rotation.y = -angle.current
  })

  const z = ENTRANCE.innerZ + 0.06
  return (
    <>
      <group ref={left} position={[ENTRANCE.minX, 0, z]}>
        <mesh geometry={leafGeometry} material={mat} position={[LEAF_W / 2, ENTRANCE_TOP / 2, 0]} />
        <mesh geometry={paneGeometry} material={paneMaterial} position={[LEAF_W / 2, PANE.y, 0.037]} />
        <mesh geometry={paneGeometry} material={paneMaterial} position={[LEAF_W / 2, PANE.y, -0.037]} rotation={[0, Math.PI, 0]} />
      </group>
      <group ref={right} position={[ENTRANCE.maxX, 0, z]}>
        <mesh geometry={leafGeometry} material={mat} position={[-LEAF_W / 2, ENTRANCE_TOP / 2, 0]} />
        <mesh geometry={paneGeometry} material={paneMaterial} position={[-LEAF_W / 2, PANE.y, 0.037]} />
        <mesh geometry={paneGeometry} material={paneMaterial} position={[-LEAF_W / 2, PANE.y, -0.037]} rotation={[0, Math.PI, 0]} />
      </group>
    </>
  )
}

export const BUILDING_NAME = 'EDIFICIO MIRAFLORES'

export default function Level() {
  const geometry = useMemo(buildLevelGeometry, [])
  const materials = useLevelMaterials()
  const sign = useMemo(() => signTexture(BUILDING_NAME), [])
  // The defeat's top view: the ceiling goes once the camera rises past it (visibility only, no recompile).
  useFrame(() => {
    const ceiling = materials[M.ceiling]
    if (ceiling.visible === endingFx.hideCeiling) ceiling.visible = !endingFx.hideCeiling
  })

  return (
    <>
      <mesh geometry={geometry} material={materials} />
      <Boxes />
      <Papers />
      <EntranceDoor />
      {/* Reception desk. */}
      <mesh position={[(DESK.minX + DESK.maxX) / 2, DESK.h / 2, (DESK.minZ + DESK.maxZ) / 2]}>
        <boxGeometry args={[DESK.maxX - DESK.minX, DESK.h, DESK.maxZ - DESK.minZ]} />
        <meshStandardMaterial color="#3b2f25" roughness={0.75} />
      </mesh>
      {/* Building sign over the entrance. */}
      <mesh position={[0, ENTRANCE_TOP + 0.55, ENTRANCE.outerZ + 0.03]}>
        <planeGeometry args={[4.6, 0.86]} />
        <meshBasicMaterial map={sign} color="#d8c6a2" side={DoubleSide} />
      </mesh>
    </>
  )
}
