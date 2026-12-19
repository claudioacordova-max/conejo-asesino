import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending,
  Color,
  CylinderGeometry,
  DoubleSide,
  InstancedMesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  Object3D,
  PlaneGeometry,
  PointLight,
  SphereGeometry,
} from 'three'
import { LAMPS, WALL_H, isBlocked, worldToCell, type Lamp } from '../game/level'
import { endingFx } from '../game/ending'
import { flicker, lightClock } from '../game/light'
import { useGame } from '../game/store'
import { playerPosition } from './Player'
import { beamTexture, glowTexture } from './textures'

// Every lamp is drawn cheaply (instanced shade, emissive bulb, additive beam and floor pool), but only the few
// nearest lamps the player can see get a real PointLight: a fixed pool, so shaders never recompile.
const LIGHT_POOL = 4 // + the player's own fill light = 5 real point lights
const REASSIGN_EVERY = 0.2 // s

const lit = LAMPS.map((l, i) => ({ l, i })).filter(({ l }) => l.kind !== 'broken')
const hanging = LAMPS.filter((l) => l.kind === 'hanging' || l.kind === 'broken')
const street = LAMPS.filter((l) => l.kind === 'street')

const WARM = new Color('#ffd3a0')
const STREET = new Color('#ffb46a')

const style = (l: Lamp) =>
  l.kind === 'street'
    ? { intensity: 30, distance: 16, pool: 6.5, beamBottom: 2.6 }
    : l.kind === 'door'
      ? { intensity: 26, distance: 12, pool: 5, beamBottom: 0 }
      : { intensity: 13, distance: 10, pool: 4, beamBottom: 1.5 }

// Flicker (game/light.ts): mostly on, with short irregular drop-outs; the creatures' eyes use the same one.

// Grid line of sight (DDA-ish sampling), so a lamp behind a wall does not light this side of it.
function lineOfSight(ax: number, az: number, bx: number, bz: number, closed: boolean) {
  const dist = Math.hypot(bx - ax, bz - az)
  const steps = Math.ceil(dist / 0.5)
  for (let s = 1; s < steps; s++) {
    const t = s / steps
    const c = worldToCell(ax + (bx - ax) * t, az + (bz - az) * t)
    if (isBlocked(c.col, c.row, closed)) return false
  }
  return true
}

function useInstances(count: number, place: (o: Object3D, i: number) => void, deps: unknown[] = []) {
  const ref = useRef<InstancedMesh>(null)
  useLayoutEffect(() => {
    const o = new Object3D()
    for (let i = 0; i < count; i++) {
      o.position.set(0, 0, 0)
      o.rotation.set(0, 0, 0)
      o.scale.set(1, 1, 1)
      place(o, i)
      o.updateMatrix()
      ref.current!.setMatrixAt(i, o.matrix)
    }
    ref.current!.instanceMatrix.needsUpdate = true
  }, deps)
  return ref
}

type Slot = { lamp: number; level: number }

export default function Lamps() {
  const geos = useMemo(
    () => ({
      cord: new CylinderGeometry(0.012, 0.012, 1, 4),
      shade: new CylinderGeometry(0.1, 0.38, 0.26, 14, 1, true),
      bulb: new SphereGeometry(0.085, 8, 6),
      beam: new CylinderGeometry(0.22, 1, 1, 16, 1, true), // open truncated cone, scaled per lamp
      pool: new PlaneGeometry(1, 1).rotateX(-Math.PI / 2),
      post: new CylinderGeometry(0.07, 0.1, 1, 6),
      head: new CylinderGeometry(0.18, 0.32, 0.22, 8),
    }),
    [],
  )
  const mats = useMemo(() => {
    const glow = glowTexture()
    const beam = beamTexture()
    return {
      metal: new MeshStandardMaterial({ color: '#2b2a27', roughness: 0.6, metalness: 0.4, side: DoubleSide }),
      bulb: new MeshBasicMaterial({ color: '#fff0d0' }),
      beam: new MeshBasicMaterial({
        map: beam,
        color: '#ffcf8f',
        transparent: true,
        opacity: 0.045,
        blending: AdditiveBlending,
        depthWrite: false,
        side: DoubleSide,
        fog: true,
      }),
      pool: new MeshBasicMaterial({
        map: glow,
        color: '#ffb468',
        transparent: true,
        opacity: 0.3,
        blending: AdditiveBlending,
        depthWrite: false,
      }),
    }
  }, [])

  // Shades, cords, posts and heads: static.
  const cords = useInstances(hanging.length, (o, i) => {
    const l = hanging[i]
    const top = WALL_H
    const bottom = l.y + 0.13
    o.position.set(l.x, (top + bottom) / 2, l.z)
    o.scale.set(1, top - bottom, 1)
  })
  const shades = useInstances(hanging.length, (o, i) => {
    const l = hanging[i]
    o.position.set(l.x, l.y, l.z)
    if (l.kind === 'broken') o.rotation.set(0.25, 0, 0.15) // hangs crooked
  })
  const posts = useInstances(street.length, (o, i) => {
    o.position.set(street[i].x, (street[i].y + 0.1) / 2, street[i].z)
    o.scale.set(1, street[i].y + 0.1, 1)
  })
  const heads = useInstances(street.length, (o, i) => o.position.set(street[i].x, street[i].y + 0.08, street[i].z))

  // Bulbs, beams and pools: per lit lamp, with colour updated for flickering ones.
  // (The entrance lamp's bulb stays hidden: it would poke out through the building sign.)
  const bulbs = useInstances(lit.length, (o, i) => {
    const { l } = lit[i]
    o.position.set(l.x, l.y - 0.07, l.z)
    o.scale.setScalar(l.kind === 'door' ? 0 : 1)
  })
  const beamLamps = lit.filter(({ l }) => style(l).beamBottom > 0)
  const beams = useInstances(beamLamps.length, (o, i) => {
    const { l } = beamLamps[i]
    const s = style(l)
    const h = l.y - 0.05
    o.position.set(l.x, h / 2, l.z)
    o.scale.set(s.beamBottom, h, s.beamBottom)
  })
  const pools = useInstances(lit.length, (o, i) => {
    const s = style(lit[i].l)
    o.position.set(lit[i].l.x, 0.012, lit[i].l.z)
    o.scale.set(s.pool, 1, s.pool)
  })

  const lights = useRef<(PointLight | null)[]>([])
  const slots = useRef<Slot[]>(Array.from({ length: LIGHT_POOL }, () => ({ lamp: -1, level: 0 })))
  const wanted = useRef<number[]>([])
  const sinceAssign = useRef(REASSIGN_EVERY)
  const color = useMemo(() => new Color(), [])
  const lastPulse = useRef(1)

  useFrame(({ clock }, rawDelta) => {
    const delta = Math.min(rawDelta, 0.1)
    const t = clock.elapsedTime
    lightClock.t = t
    const closed = useGame.getState().phase === 'inside'

    // Pick the nearest visible lamps every few frames.
    sinceAssign.current += delta
    if (sinceAssign.current >= REASSIGN_EVERY) {
      sinceAssign.current = 0
      const px = playerPosition.x
      const pz = playerPosition.z
      wanted.current = lit
        .map(({ l, i }) => ({ i, d: Math.hypot(l.x - px, l.z - pz) }))
        .filter(({ i, d }) => d < style(LAMPS[i]).distance + 4 && lineOfSight(px, pz, LAMPS[i].x, LAMPS[i].z, closed))
        .sort((a, b) => a.d - b.d)
        .slice(0, LIGHT_POOL)
        .map(({ i }) => i)
    }

    // Slots fade out a lamp no longer wanted before taking a new one: no popping.
    const taken = new Set(slots.current.map((s) => s.lamp))
    slots.current.forEach((slot, k) => {
      const keep = slot.lamp >= 0 && wanted.current.includes(slot.lamp)
      if (!keep && slot.level < 0.02) {
        const next = wanted.current.find((i) => !taken.has(i))
        if (next !== undefined) {
          taken.delete(slot.lamp)
          taken.add(next)
          slot.lamp = next
        } else slot.lamp = -1
      }
      const on = slot.lamp >= 0 && wanted.current.includes(slot.lamp)
      slot.level += ((on ? 1 : 0) - slot.level) * Math.min(1, delta * 6)
      const light = lights.current[k]
      if (!light) return
      if (slot.lamp < 0) {
        light.intensity = 0
        return
      }
      const l = LAMPS[slot.lamp]
      const s = style(l)
      light.position.set(l.x, l.y - 0.25, l.z)
      light.distance = s.distance
      light.color.copy(l.kind === 'street' ? STREET : WARM)
      // The dance makes every lamp beat (endingFx.lampPulse; 1 otherwise).
      light.intensity = s.intensity * slot.level * (l.flicker ? flicker(t, slot.lamp) : 1) * endingFx.lampPulse
    })

    // Flickering lamps also dim their bulb, beam and pool; the dance's beat brightens them all.
    const pulse = endingFx.lampPulse
    const beating = pulse !== 1 || lastPulse.current !== 1
    lastPulse.current = pulse
    lit.forEach(({ l, i }, k) => {
      if (!l.flicker && !beating) return
      const f = (l.flicker ? flicker(t, i) : 1) * pulse
      bulbs.current?.setColorAt(k, color.setScalar(f))
      pools.current?.setColorAt(k, color.setScalar(f))
      const b = beamLamps.findIndex((e) => e.i === i)
      if (b >= 0) beams.current?.setColorAt(b, color.setScalar(f))
    })
    for (const m of [bulbs.current, pools.current, beams.current]) if (m?.instanceColor) m.instanceColor.needsUpdate = true
    // The defeat's top view: the hanging lamps go with the ceiling.
    for (const m of [cords.current, shades.current, bulbs.current, beams.current]) if (m) m.visible = !endingFx.hideCeiling
  })

  // Instance colours start white so flicker can scale them.
  useLayoutEffect(() => {
    const white = new Color(1, 1, 1)
    for (const [m, n] of [
      [bulbs.current, lit.length],
      [pools.current, lit.length],
      [beams.current, beamLamps.length],
    ] as const) {
      for (let i = 0; i < n; i++) m?.setColorAt(i, white)
    }
  }, [])

  return (
    <>
      <instancedMesh ref={cords} args={[geos.cord, mats.metal, hanging.length]} />
      <instancedMesh ref={shades} args={[geos.shade, mats.metal, hanging.length]} />
      <instancedMesh ref={posts} args={[geos.post, mats.metal, street.length]} />
      <instancedMesh ref={heads} args={[geos.head, mats.metal, street.length]} />
      <instancedMesh ref={bulbs} args={[geos.bulb, mats.bulb, lit.length]} />
      <instancedMesh ref={beams} args={[geos.beam, mats.beam, beamLamps.length]} frustumCulled={false} />
      <instancedMesh ref={pools} args={[geos.pool, mats.pool, lit.length]} frustumCulled={false} />
      {Array.from({ length: LIGHT_POOL }, (_, k) => (
        <pointLight
          key={k}
          ref={(el) => {
            lights.current[k] = el
          }}
          intensity={0}
          decay={1.7}
        />
      ))}
    </>
  )
}
