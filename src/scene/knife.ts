import { useGLTF } from '@react-three/drei'
import { useMemo } from 'react'
import { type Material, type Mesh, MeshStandardMaterial, type Object3D } from 'three'

// The knife modelled in Blender (art-source/cuchillo/build_cuchillo.py), the same one the rabbit holds: steel blade,
// black crossguard and handle. Origin at the grip centre, blade toward +Y, so it hangs from the guard's
// `cuchillo_mano` bone as it is.
export const KNIFE_URL = '/models/cuchillo.glb'

/**
 * The scene has no environment map, so a very metallic blade only shines where a light hits it and reads almost
 * black. Less metal keeps it a light steel grey that still reads as metal.
 */
export function lightenSteel(root: Object3D) {
  root.traverse((o) => {
    const m = o as Mesh
    if (!m.isMesh) return
    const mats = (Array.isArray(m.material) ? m.material : [m.material]) as Material[]
    for (const mat of mats)
      if (mat instanceof MeshStandardMaterial && mat.metalness > 0.5) {
        mat.metalness = 0.55
        mat.roughness = 0.38
      }
  })
}

/** A fresh copy of the knife with its own materials (callers may tint them). */
export function useKnife(): Object3D {
  const { scene } = useGLTF(KNIFE_URL)
  return useMemo(() => {
    const k = scene.clone(true)
    k.traverse((o) => {
      const m = o as Mesh
      if (m.isMesh) m.material = (m.material as Material).clone()
    })
    lightenSteel(k)
    return k
  }, [scene])
}

useGLTF.preload(KNIFE_URL)
