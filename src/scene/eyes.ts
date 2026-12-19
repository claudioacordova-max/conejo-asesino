import { AdditiveBlending, CircleGeometry, Group, Mesh, MeshBasicMaterial, Object3D, PlaneGeometry, Quaternion, Vector3 } from 'three'
import { glowTexture } from './textures'

// Eyes that glow faintly in the dark (GAME.md, rule «Linterna»), shared by the creatures (ember red) and the ally
// (warm amber). Unlit emissive patches on the face (no lights), hung from the `head` bone so they follow its tilt, with
// a very soft additive halo; not fogged, so they read across a dark room without shouting. Positions are in model space
// (glTF: x across, y up, z = front), about 1 cm in front of the face, measured on each GLB.
export type Eye = { x: number; y: number; z: number; w: number; h: number; round: boolean }
export type EyeLook = { color: string; opacity: number; halo: number }

const eyeGeo = { round: new CircleGeometry(0.5, 16), flat: new PlaneGeometry(1, 1) }
const mats = new Map<string, { core: MeshBasicMaterial; halo: MeshBasicMaterial }>()
function eyeMaterials(look: EyeLook) {
  const k = `${look.color}|${look.opacity}|${look.halo}`
  let m = mats.get(k)
  if (!m) {
    m = {
      core: new MeshBasicMaterial({ color: look.color, transparent: true, opacity: look.opacity, fog: false, depthWrite: false }),
      halo: new MeshBasicMaterial({
        map: glowTexture(),
        color: look.color,
        transparent: true,
        opacity: look.halo,
        blending: AdditiveBlending,
        fog: false,
        depthWrite: false,
      }),
    }
    mats.set(k, m)
  }
  return m
}

/** Hangs the glowing eyes on the head bone, once per model (the scene must still be in its rest pose). */
export function addGlowingEyes(scene: Object3D, eyes: Eye[], look: EyeLook) {
  if (scene.userData.eyes) return
  const head = scene.getObjectByName('head')
  if (!head) return
  scene.userData.eyes = true
  scene.updateMatrixWorld(true)
  const m = eyeMaterials(look)
  // Facing the model's front (+z): the bone's world rotation undone, the model's applied.
  const facing = head.getWorldQuaternion(new Quaternion()).invert().multiply(scene.getWorldQuaternion(new Quaternion()))
  for (const e of eyes) {
    const at = head.worldToLocal(scene.localToWorld(new Vector3(e.x, e.y, e.z)))
    const core = new Mesh(e.round ? eyeGeo.round : eyeGeo.flat, m.core)
    core.scale.set(e.w, e.h, 1)
    const halo = new Mesh(eyeGeo.flat, m.halo)
    halo.scale.set(e.w * 3, e.h * 3.5, 1)
    halo.position.z = -0.002
    const eye = new Group()
    eye.add(halo, core)
    eye.position.copy(at)
    eye.quaternion.copy(facing)
    eye.renderOrder = 2
    for (const x of [core, halo]) {
      x.frustumCulled = false
      x.renderOrder = 2
    }
    head.add(eye)
  }
}
