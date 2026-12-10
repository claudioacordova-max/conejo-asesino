import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useRef } from 'react'

// Performance overlay, shown only with ?fps in the URL (see the game-3d-performance skill).
// Values are also published on window.__gfPerf for automated reads. Diagnostics only: no React rerenders.
export const fpsEnabled = new URLSearchParams(location.search).has('fps')

export interface GfPerfSnapshot {
  fps: number
  frameMs: number
  calls: number
  triangles: number
  dpr: number
  canvas: string
  gpu: string
  software: boolean
}

declare global {
  interface Window {
    __gfPerf?: GfPerfSnapshot
  }
}

const SOFTWARE_GPU = /swiftshader|llvmpipe|software|basic render/i

function gpuName(gl: WebGLRenderingContext | WebGL2RenderingContext): string {
  const ext = gl.getExtension('WEBGL_debug_renderer_info')
  return String(gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER))
}

export default function FpsMeter() {
  const gl = useThree((s) => s.gl)
  const panel = useRef<HTMLDivElement | null>(null)
  const times = useRef<number[]>([])
  const lastPanel = useRef(0)
  const gpu = useRef('')

  useEffect(() => {
    gpu.current = gpuName(gl.getContext())
    const el = document.createElement('div')
    el.setAttribute('aria-hidden', 'true')
    el.style.cssText =
      'position:fixed;left:8px;top:8px;z-index:9999;pointer-events:none;white-space:pre;' +
      'font:600 12px/1.35 monospace;color:#9f9;background:#000b;padding:4px 7px;border-radius:4px'
    document.body.appendChild(el)
    panel.current = el
    return () => {
      el.remove()
      delete window.__gfPerf
    }
  }, [gl])

  useFrame(() => {
    const now = performance.now()
    const t = times.current
    t.push(now)
    while (t.length > 1 && now - t[0] > 1000) t.shift()
    const span = t.length > 1 ? now - t[0] : 0
    const fps = span > 0 ? ((t.length - 1) * 1000) / span : 0
    const canvas = gl.domElement
    const snapshot: GfPerfSnapshot = {
      fps,
      frameMs: fps ? 1000 / fps : 0,
      calls: gl.info.render.calls,
      triangles: gl.info.render.triangles,
      dpr: gl.getPixelRatio(),
      canvas: `${canvas.width}×${canvas.height}`,
      gpu: gpu.current,
      software: SOFTWARE_GPU.test(gpu.current),
    }
    window.__gfPerf = snapshot
    if (panel.current && now - lastPanel.current > 250) {
      lastPanel.current = now
      panel.current.textContent =
        `${fps.toFixed(0)} fps · ${snapshot.frameMs.toFixed(1)} ms\n` +
        `${snapshot.calls} draw calls · ${snapshot.triangles} tri\n` +
        `${snapshot.canvas} · dpr ${snapshot.dpr}\n` +
        (snapshot.software ? `⚠ RENDER POR SOFTWARE: ${snapshot.gpu}` : snapshot.gpu)
      panel.current.style.color = snapshot.software ? '#fca5a5' : '#9f9'
    }
  })

  return null
}
