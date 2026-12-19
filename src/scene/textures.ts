import { CanvasTexture, RepeatWrapping, SRGBColorSpace, type Texture } from 'three'
import { mulberry32 } from '../game/level'

// Small procedural canvas textures, created once and shared. Nothing is downloaded.
type Draw = (g: CanvasRenderingContext2D, w: number, h: number, rand: () => number) => void

function canvasTexture(w: number, h: number, seed: number, draw: Draw, color = true): Texture {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const g = canvas.getContext('2d')!
  draw(g, w, h, mulberry32(seed))
  const tex = new CanvasTexture(canvas)
  tex.wrapS = tex.wrapT = RepeatWrapping
  tex.anisotropy = 4
  if (color) tex.colorSpace = SRGBColorSpace
  return tex
}

const rgba = (r: number, g: number, b: number, a: number) => `rgba(${r | 0},${g | 0},${b | 0},${a})`

// Soft blotches (stains, dirt, damp), wrapped so the texture tiles without seams.
function blotches(g: CanvasRenderingContext2D, w: number, h: number, rand: () => number, n: number, color: number[], maxR: number, alpha: number) {
  for (let i = 0; i < n; i++) {
    const x = rand() * w
    const y = rand() * h
    const r = maxR * (0.3 + rand() * 0.7)
    for (const ox of [-w, 0, w]) {
      for (const oy of [-h, 0, h]) {
        const grad = g.createRadialGradient(x + ox, y + oy, 0, x + ox, y + oy, r)
        grad.addColorStop(0, rgba(color[0], color[1], color[2], alpha * (0.4 + rand() * 0.6)))
        grad.addColorStop(1, rgba(color[0], color[1], color[2], 0))
        g.fillStyle = grad
        g.fillRect(x + ox - r, y + oy - r, r * 2, r * 2)
      }
    }
  }
}

function speckle(g: CanvasRenderingContext2D, w: number, h: number, rand: () => number, n: number, dark: number, light: number) {
  for (let i = 0; i < n; i++) {
    const v = rand() < 0.5 ? dark : light
    g.fillStyle = rgba(v, v, v, 0.08 + rand() * 0.12)
    g.fillRect(rand() * w, rand() * h, 1 + rand() * 2, 1 + rand() * 2)
  }
}

/** Interior wall: dark stained wainscot below, worn pale paint above. Covers 6 m × WALL_H; v = 1 is the top. */
export function wallTexture() {
  return canvasTexture(512, 256, 11, (g, w, h, rand) => {
    const rail = h * 0.66 // canvas y of the wainscot top (~1.1 m above the floor)
    g.fillStyle = '#a69d8b'
    g.fillRect(0, 0, w, rail)
    blotches(g, w, rail, rand, 26, [70, 60, 45], 70, 0.35)
    blotches(g, w, rail, rand, 10, [190, 182, 165], 50, 0.25)
    // Water streaks running down from the ceiling.
    for (let i = 0; i < 34; i++) {
      const x = rand() * w
      const len = rail * (0.2 + rand() * 0.8)
      const grad = g.createLinearGradient(0, 0, 0, len)
      grad.addColorStop(0, rgba(60, 50, 38, 0.35 * rand() + 0.1))
      grad.addColorStop(1, rgba(60, 50, 38, 0))
      g.fillStyle = grad
      g.fillRect(x, 0, 1 + rand() * 4, len)
    }
    // Ceiling grime band.
    const top = g.createLinearGradient(0, 0, 0, 40)
    top.addColorStop(0, 'rgba(35,30,24,0.6)')
    top.addColorStop(1, 'rgba(35,30,24,0)')
    g.fillStyle = top
    g.fillRect(0, 0, w, 40)
    // Cracks.
    g.strokeStyle = 'rgba(40,34,28,0.5)'
    g.lineWidth = 1
    for (let i = 0; i < 7; i++) {
      let x = rand() * w
      let y = rand() * rail * 0.8
      g.beginPath()
      g.moveTo(x, y)
      for (let s = 0; s < 8; s++) {
        x += (rand() - 0.5) * 14
        y += rand() * 10
        g.lineTo(x, y)
      }
      g.stroke()
    }
    // Wainscot.
    g.fillStyle = '#3b3a31'
    g.fillRect(0, rail, w, h - rail)
    for (let i = 0; i < 18; i++) {
      const x = rand() * w
      const r = 20 + rand() * 50
      const grad = g.createRadialGradient(x, rail + rand() * (h - rail), 0, x, rail + (h - rail) / 2, r)
      grad.addColorStop(0, 'rgba(20,18,14,0.5)')
      grad.addColorStop(1, 'rgba(20,18,14,0)')
      g.fillStyle = grad
      g.fillRect(x - r, rail, r * 2, h - rail)
    }
    speckle(g, w, h, rand, 2500, 20, 150)
    g.fillStyle = '#26251f'
    g.fillRect(0, rail - 3, w, 5) // rail
    g.fillStyle = '#1b1a16'
    g.fillRect(0, h - 8, w, 8) // skirting
  })
}

/** Floor tiles, 8 × 8 tiles of 50 cm over 4 m, plus a roughness map with wet patches. */
export function floorTextures() {
  const map = canvasTexture(512, 512, 21, (g, w, h, rand) => {
    const n = 8
    const s = w / n
    for (let y = 0; y < n; y++) {
      for (let x = 0; x < n; x++) {
        const v = 78 + rand() * 22
        g.fillStyle = rgba(v, v * 0.98, v * 0.9, 1)
        g.fillRect(x * s, y * s, s, s)
      }
    }
    blotches(g, w, h, rand, 30, [30, 27, 22], 90, 0.4)
    speckle(g, w, h, rand, 5000, 30, 140)
    g.strokeStyle = 'rgba(25,23,20,0.9)'
    g.lineWidth = 3
    for (let i = 0; i <= n; i++) {
      g.beginPath()
      g.moveTo(i * s, 0)
      g.lineTo(i * s, h)
      g.moveTo(0, i * s)
      g.lineTo(w, i * s)
      g.stroke()
    }
    // A few cracked tiles.
    g.lineWidth = 1
    g.strokeStyle = 'rgba(20,18,15,0.8)'
    for (let i = 0; i < 6; i++) {
      const x0 = Math.floor(rand() * n) * s
      const y0 = Math.floor(rand() * n) * s
      g.beginPath()
      g.moveTo(x0 + rand() * s, y0)
      g.lineTo(x0 + rand() * s, y0 + s * 0.5)
      g.lineTo(x0 + rand() * s, y0 + s)
      g.stroke()
    }
  })
  const roughness = canvasTexture(
    256,
    256,
    23,
    (g, w, h, rand) => {
      g.fillStyle = 'rgb(175,175,175)'
      g.fillRect(0, 0, w, h)
      blotches(g, w, h, rand, 14, [40, 40, 40], 70, 0.9) // wet puddles: low roughness
    },
    false,
  )
  return { map, roughness }
}

export function ceilingTexture() {
  return canvasTexture(256, 256, 31, (g, w, h, rand) => {
    g.fillStyle = '#5d5850'
    g.fillRect(0, 0, w, h)
    blotches(g, w, h, rand, 18, [40, 34, 26], 60, 0.5)
    speckle(g, w, h, rand, 1500, 30, 120)
    g.strokeStyle = 'rgba(30,28,24,0.8)'
    g.lineWidth = 2
    for (let i = 0; i <= 4; i++) {
      g.beginPath()
      g.moveTo((i * w) / 4, 0)
      g.lineTo((i * w) / 4, h)
      g.moveTo(0, (i * h) / 4)
      g.lineTo(w, (i * h) / 4)
      g.stroke()
    }
  })
}

/** Concrete sidewalk slabs, 4 m per repeat. */
export function sidewalkTexture() {
  return canvasTexture(256, 256, 41, (g, w, h, rand) => {
    g.fillStyle = '#85827b'
    g.fillRect(0, 0, w, h)
    blotches(g, w, h, rand, 14, [35, 33, 30], 50, 0.5)
    speckle(g, w, h, rand, 3000, 40, 130)
    g.strokeStyle = 'rgba(30,29,27,0.9)'
    g.lineWidth = 2
    for (let i = 0; i <= 4; i++) {
      g.beginPath()
      g.moveTo((i * w) / 4, 0)
      g.lineTo((i * w) / 4, h)
      g.moveTo(0, (i * h) / 4)
      g.lineTo(w, (i * h) / 4)
      g.stroke()
    }
  })
}

export function asphaltTexture() {
  return canvasTexture(256, 256, 51, (g, w, h, rand) => {
    g.fillStyle = '#3a3938'
    g.fillRect(0, 0, w, h)
    speckle(g, w, h, rand, 7000, 10, 90)
    blotches(g, w, h, rand, 10, [15, 15, 16], 60, 0.6)
  })
}

/** Street facade: stained concrete with one window per 4 m × 4 m; a 4 × 4 window block per repeat. */
export function facadeTextures() {
  const lit = new Set<number>()
  const rand0 = mulberry32(61)
  for (let i = 0; i < 16; i++) if (rand0() < 0.18) lit.add(i)
  const cell = 128
  const window = (g: CanvasRenderingContext2D, x: number, y: number) => {
    g.fillRect(x + 30, y + 22, 68, 70)
  }
  const map = canvasTexture(512, 512, 62, (g, w, h, rand) => {
    g.fillStyle = '#8a8378'
    g.fillRect(0, 0, w, h)
    blotches(g, w, h, rand, 40, [45, 40, 34], 80, 0.45)
    speckle(g, w, h, rand, 5000, 25, 120)
    for (let i = 0; i < 16; i++) {
      const x = (i % 4) * cell
      const y = Math.floor(i / 4) * cell
      g.fillStyle = '#2a2723'
      g.fillRect(x + 26, y + 18, 76, 78) // frame
      g.fillStyle = '#0d0f12'
      window(g, x, y)
      g.fillStyle = '#1c1f24'
      g.fillRect(x + 62, y + 22, 4, 70) // mullion
      g.fillStyle = '#3a3630'
      g.fillRect(x + 22, y + 96, 84, 6) // sill
      // Drip stains under the sill.
      const grad = g.createLinearGradient(0, y + 102, 0, y + 128)
      grad.addColorStop(0, 'rgba(20,18,15,0.5)')
      grad.addColorStop(1, 'rgba(20,18,15,0)')
      g.fillStyle = grad
      g.fillRect(x + 26, y + 102, 76, 26)
    }
  })
  const emissive = canvasTexture(512, 512, 63, (g, w, h) => {
    g.fillStyle = '#000'
    g.fillRect(0, 0, w, h)
    for (const i of lit) {
      const x = (i % 4) * cell
      const y = Math.floor(i / 4) * cell
      const grad = g.createLinearGradient(0, y + 22, 0, y + 92)
      grad.addColorStop(0, '#6b4a22')
      grad.addColorStop(1, '#2a1a0c')
      g.fillStyle = grad
      window(g, x, y)
    }
  })
  return { map, emissive }
}

/** A closed, worn door with a small dark window. u covers the door width, v its height. */
export function doorTexture() {
  return canvasTexture(128, 256, 71, (g, w, h, rand) => {
    g.fillStyle = '#4a3b2c'
    g.fillRect(0, 0, w, h)
    blotches(g, w, h, rand, 12, [25, 18, 12], 40, 0.5)
    speckle(g, w, h, rand, 1200, 20, 110)
    g.strokeStyle = '#1e1712'
    g.lineWidth = 6
    g.strokeRect(3, 3, w - 6, h - 6) // frame
    g.lineWidth = 2
    g.strokeRect(18, 120, w - 36, 110) // lower panel
    g.fillStyle = '#0c0d0f'
    g.fillRect(28, 30, w - 56, 60) // window
    g.fillStyle = '#8f8a80'
    g.fillRect(w - 26, 132, 8, 14) // handle
  })
}

export function cardboardTexture() {
  return canvasTexture(128, 128, 81, (g, w, h, rand) => {
    g.fillStyle = '#8a6a43'
    g.fillRect(0, 0, w, h)
    blotches(g, w, h, rand, 10, [60, 44, 26], 30, 0.5)
    speckle(g, w, h, rand, 800, 50, 160)
    g.fillStyle = 'rgba(190,170,130,0.55)'
    g.fillRect(0, h / 2 - 9, w, 18) // tape
    g.strokeStyle = 'rgba(40,28,16,0.6)'
    g.strokeRect(1, 1, w - 2, h - 2)
  })
}

export function paperTexture() {
  return canvasTexture(64, 64, 91, (g, w, h, rand) => {
    g.fillStyle = '#c9c3b4'
    g.fillRect(0, 0, w, h)
    g.fillStyle = 'rgba(60,55,50,0.5)'
    for (let y = 10; y < h - 8; y += 6) g.fillRect(8, y, 20 + rand() * 28, 1.5)
    blotches(g, w, h, rand, 4, [110, 95, 70], 18, 0.5)
  })
}

/** Radial falloff for the fake light pools under the lamps. */
export function glowTexture() {
  return canvasTexture(64, 64, 1, (g, w, h) => {
    const grad = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2)
    grad.addColorStop(0, 'rgba(255,255,255,1)')
    grad.addColorStop(0.4, 'rgba(255,255,255,0.45)')
    grad.addColorStop(1, 'rgba(255,255,255,0)')
    g.fillStyle = grad
    g.fillRect(0, 0, w, h)
  })
}

/** Vertical fade for the light beams under the lamps (bright at the shade, gone at the floor). */
export function beamTexture() {
  return canvasTexture(4, 64, 1, (g, w, h) => {
    const grad = g.createLinearGradient(0, 0, 0, h)
    grad.addColorStop(0, 'rgba(255,255,255,1)')
    grad.addColorStop(1, 'rgba(255,255,255,0)')
    g.fillStyle = grad
    g.fillRect(0, 0, w, h)
  })
}

export function signTexture(text: string) {
  return canvasTexture(512, 96, 1, (g, w, h) => {
    g.fillStyle = '#16120e'
    g.fillRect(0, 0, w, h)
    g.strokeStyle = '#6b5a3e'
    g.lineWidth = 4
    g.strokeRect(4, 4, w - 8, h - 8)
    g.fillStyle = '#f1d9a6'
    g.font = '700 46px Georgia, "Times New Roman", serif'
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillText(text, w / 2, h / 2 + 2, w - 48) // squeezed if the device's font is wider than the board
  })
}
