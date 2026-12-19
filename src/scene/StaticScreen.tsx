import { useFrame } from '@react-three/fiber'
import { useMemo } from 'react'
import { CanvasTexture, Color, MeshBasicMaterial, NearestFilter, SRGBColorSpace, Vector3, type BufferGeometry, type Matrix4 } from 'three'
import { useGame } from '../game/store'

// The open-plan office's old monitor still shows static (tema_oficina, node monitor_pantalla). A tiny canvas of noise,
// redrawn a few times a second, on an unlit material: no light of its own, dim, with an uneven flicker. It only redraws
// while the camera is near and the game is not paused; otherwise it keeps its last frame and costs one distance check.

const W = 48
const H = 36
const FPS = 14
const NEAR = 15 // m: farther than this it stops redrawing
const BASE = 0.42 // brightness (material colour) at rest
const TINT = new Color(0.82, 0.9, 1)

export type Screen = { geometry: BufferGeometry; matrix: Matrix4 }

export default function StaticScreen({ screens }: { screens: Screen[] }) {
  const { texture, material, ctx, image } = useMemo(() => {
    const canvas = document.createElement('canvas')
    canvas.width = W
    canvas.height = H
    const ctx = canvas.getContext('2d')!
    const image = ctx.createImageData(W, H)
    const texture = new CanvasTexture(canvas)
    texture.colorSpace = SRGBColorSpace
    texture.magFilter = NearestFilter
    texture.minFilter = NearestFilter
    texture.generateMipmaps = false
    const material = new MeshBasicMaterial({ map: texture, color: TINT.clone().multiplyScalar(BASE) })
    return { texture, material, ctx, image }
  }, [])
  const centres = useMemo(() => screens.map((s) => new Vector3().setFromMatrixPosition(s.matrix)), [screens])
  const st = useMemo(() => ({ acc: 1, roll: 0, dim: 0 }), [])

  useFrame(({ camera }, delta) => {
    if (useGame.getState().screen === 'paused') return
    if (!centres.some((c) => c.distanceToSquared(camera.position) < NEAR * NEAR)) return
    st.acc += delta
    if (st.acc < 1 / FPS) return
    st.acc = 0
    // Noise with a dark band rolling down and the odd bright line.
    st.roll = (st.roll + 1.7) % H
    const d = image.data
    for (let y = 0; y < H; y++) {
      const band = Math.abs(y - st.roll)
      const shade = band < 4 ? 0.45 : 1
      const line = Math.random() < 0.03 ? 1.6 : 1
      for (let x = 0; x < W; x++) {
        const v = Math.min(255, (40 + Math.random() * 170) * shade * line)
        const i = (y * W + x) * 4
        d[i] = d[i + 1] = d[i + 2] = v
        d[i + 3] = 255
      }
    }
    ctx.putImageData(image, 0, 0)
    texture.needsUpdate = true
    // Flicker: mostly steady, now and then a dip or a blink to almost black.
    if (st.dim > 0) st.dim--
    else if (Math.random() < 0.05) st.dim = 1 + Math.floor(Math.random() * 3)
    const k = st.dim > 0 ? (Math.random() < 0.5 ? 0.08 : 0.2) : BASE * (0.85 + Math.random() * 0.15)
    material.color.copy(TINT).multiplyScalar(k)
  })

  return (
    <>
      {screens.map((s, i) => (
        <mesh key={i} geometry={s.geometry} material={material} matrix={s.matrix} matrixAutoUpdate={false} />
      ))}
    </>
  )
}
