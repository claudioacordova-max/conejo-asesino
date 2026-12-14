import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import {
  AdditiveBlending,
  CircleGeometry,
  Color,
  DoubleSide,
  Group,
  InstancedMesh,
  Mesh,
  MeshBasicMaterial,
  Object3D,
  OctahedronGeometry,
  PlaneGeometry,
  RingGeometry,
  SphereGeometry,
  type BufferGeometry,
} from 'three'
import { LIGHT_RES, LIGHT_W, guardLight, lightAt, lightMap, sampleCenter } from '../game/light'
import { PARAMS, brains, guardNoise, noises, type CreatureName } from '../game/perception'
import { playerPosition } from '../game/senses'
import { useGame } from '../game/store'
import { MODE_COLOR, useDev } from './devState'

// Developer mode 3D drawings (?dev), each switchable from the panel:
//   cones   each creature's view cone at its current range, coloured by alert mode
//   noise   the guard's footstep radius (straight line; the creatures measure it along the grid path) and the last
//           one-off noise (hiding place, stab) for a moment
//   points  each creature's last known point (diamond in its mode colour, high) and current goal (white, low)
//   light   the light map (floor tiles, brighter = more lit; the flickering lamps pulse) and where the beam lands
//           (yellow spheres: the spots the creatures can notice)
// Unlit, fog-free and drawn last so they read in the dark; nothing here exists unless ?dev is on.
const NAMES: CreatureName[] = ['conejo', 'gato', 'oso']
const NOISE_SHOW = 1.5 // s a one-off noise ring stays

function overlay(color: string, opacity: number) {
  return new MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, fog: false, side: DoubleSide })
}

function flat(geometry: BufferGeometry) {
  geometry.rotateX(-Math.PI / 2)
  return geometry
}

/** A unit circular sector of `deg` degrees centred on +Z, lying on the floor. */
function sector(deg: number) {
  const half = (deg * Math.PI) / 360
  return flat(new CircleGeometry(1, 32, -Math.PI / 2 - half, 2 * half))
}

export default function DevScene() {
  const scene = useMemo(() => {
    const root = new Group()
    const add = (m: Mesh, order = 10) => {
      m.renderOrder = order
      root.add(m)
      return m
    }
    let coneDeg = PARAMS.coneDeg
    let coneGeo = sector(coneDeg)
    const ring = flat(new RingGeometry(0.94, 1, 64))
    const diamond = new OctahedronGeometry(0.18)
    const perCreature = NAMES.map((name) => ({
      name,
      cone: add(new Mesh(coneGeo, overlay('#4ade80', 0.16))),
      known: add(new Mesh(diamond, overlay('#ef4444', 0.95)), 11),
      goal: add(new Mesh(diamond, overlay('#ffffff', 0.8)), 11),
    }))
    const steps = add(new Mesh(ring, overlay('#38bdf8', 0.55)))
    const burst = add(new Mesh(ring, overlay('#f0abfc', 0.7)))

    // Light: every light-map sample with some light, as a floor tile tinted by its level (refreshed a few times per
    // second, so the flickering lamps show), and the beam's samples as small spheres.
    const litCells: number[] = []
    for (let k = 0; k < lightMap.fixed.length; k++)
      if (lightMap.fixed[k] > 0.02 || lightMap.flickering.some((f) => f.level[k] > 0.02)) litCells.push(k)
    const tile = flat(new PlaneGeometry(LIGHT_RES * 0.92, LIGHT_RES * 0.92))
    const tilesMat = overlay('#ffffff', 0.55)
    tilesMat.blending = AdditiveBlending // unlit tiles add nothing
    const tiles = new InstancedMesh(tile, tilesMat, litCells.length)
    tiles.renderOrder = 9
    tiles.frustumCulled = false
    const o = new Object3D()
    litCells.forEach((k, n) => {
      const c = sampleCenter(k % LIGHT_W, Math.floor(k / LIGHT_W))
      o.position.set(c.x, 0.04, c.z)
      o.updateMatrix()
      tiles.setMatrixAt(n, o.matrix)
      tiles.setColorAt(n, new Color('#000000'))
    })
    root.add(tiles)
    const dot = new SphereGeometry(0.14, 8, 6)
    const beamDots = [0, 1, 2].map(() => add(new Mesh(dot, overlay('#fde047', 0.9)), 12))
    const tint = new Color()
    let sinceTiles = Infinity

    const update = (_: unknown, delta: number) => {
      const draw = useDev.getState().draw
      const inside = useGame.getState().phase === 'inside'
      tiles.visible = draw.light
      sinceTiles += delta
      if (draw.light && sinceTiles > 0.15) {
        sinceTiles = 0
        litCells.forEach((k, n) => {
          const v = lightAt(sampleCenter(k % LIGHT_W, Math.floor(k / LIGHT_W)))
          tiles.setColorAt(n, tint.setRGB(v, v * 0.8, v * 0.35))
        })
        if (tiles.instanceColor) tiles.instanceColor.needsUpdate = true
      }
      beamDots.forEach((d, i) => {
        const q = guardLight.samples[i]
        d.visible = draw.light && !!q
        if (q) d.position.set(q.x, 0.25, q.z)
      })
      if (PARAMS.coneDeg !== coneDeg) {
        coneDeg = PARAMS.coneDeg
        coneGeo.dispose()
        coneGeo = sector(coneDeg)
        for (const c of perCreature) c.cone.geometry = coneGeo
      }
      for (const c of perCreature) {
        const b = brains[c.name]
        const awake = inside && !!b && b.mode !== 'sleep' && b.mode !== 'stun'
        c.cone.visible = draw.cones && awake
        c.known.visible = draw.points && inside && !!b?.lastKnown
        c.goal.visible = draw.points && awake && !!b?.goal
        if (!b) continue
        const color = MODE_COLOR[b.mode]
        ;(c.cone.material as MeshBasicMaterial).color.set(color)
        ;(c.cone.material as MeshBasicMaterial).opacity = b.sees ? 0.32 : 0.16
        c.cone.position.set(b.x, 0.05, b.z)
        c.cone.rotation.y = b.facing
        c.cone.scale.set(b.viewRange, 1, b.viewRange)
        if (b.lastKnown) {
          c.known.position.set(b.lastKnown.x, 1.2, b.lastKnown.z)
          ;(c.known.material as MeshBasicMaterial).color.set(color)
        }
        if (b.goal) c.goal.position.set(b.goal.x, 0.35, b.goal.z)
      }
      steps.visible = draw.noise && inside && guardNoise.radius > 0
      steps.position.set(playerPosition.x, 0.07, playerPosition.z)
      steps.scale.setScalar(Math.max(0.01, guardNoise.radius))
      const last = noises[noises.length - 1]
      const age = last ? useGame.getState().elapsed - last.at : Infinity
      burst.visible = draw.noise && inside && age >= 0 && age < NOISE_SHOW
      if (last && burst.visible) {
        burst.position.set(last.x, 0.08, last.z)
        burst.scale.setScalar(last.radius)
        ;(burst.material as MeshBasicMaterial).opacity = 0.8 * (1 - age / NOISE_SHOW)
      }
    }
    const dispose = () => {
      coneGeo.dispose()
      ring.dispose()
      diamond.dispose()
      tile.dispose()
      dot.dispose()
      tiles.dispose()
      root.traverse((o) => ((o as Mesh).material as MeshBasicMaterial | undefined)?.dispose?.())
    }
    return { root, update, dispose }
  }, [])

  useEffect(() => scene.dispose, [scene])
  useFrame(scene.update)

  return <primitive object={scene.root} />
}
